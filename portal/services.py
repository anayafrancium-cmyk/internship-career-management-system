from contextlib import contextmanager
import datetime

from django.core.exceptions import ValidationError
from django.db import DatabaseError, connection, transaction
from django.utils import timezone

from .models import (
    Application,
    ApplicationStatus,
    ApplicationStatusHistory,
    Internship,
    InternshipSkill,
    Offer,
    Placement,
    Student,
    StudentSkill,
)

CANONICAL_STATUSES = [
    'SUBMITTED',
    'UNDER_REVIEW',
    'SHORTLISTED',
    'INTERVIEWED',
    'OFFERED',
    'ACCEPTED',
    'REJECTED',
    'WITHDRAWN',
]


def get_or_create_status(name):
    """Look up an ApplicationStatus by canonical name (case-insensitive fallback)."""
    upper_name = name.strip().upper()
    existing = ApplicationStatus.objects.filter(name=upper_name).first()
    if existing:
        return existing
    ci_existing = ApplicationStatus.objects.filter(name__iexact=upper_name).first()
    if ci_existing:
        return ci_existing
    obj, _ = ApplicationStatus.objects.get_or_create(name=upper_name)
    return obj


def ensure_canonical_statuses():
    """Ensure all 8 canonical ApplicationStatus lookup rows exist."""
    existing = {s.name.upper() for s in ApplicationStatus.objects.all()}
    for name in CANONICAL_STATUSES:
        if name not in existing:
            ApplicationStatus.objects.get_or_create(name=name)



@contextmanager
def _oracle_history_guard():
    """
    Tell the Oracle trigger that Django is inserting application history.
    Fail visibly if the guard cannot be enabled or reset.
    """
    if connection.vendor != 'oracle':
        yield
        return

    with connection.cursor() as cursor:
        cursor.callproc('icms_pkg.set_app_handles_history', [1])

    try:
        yield
    finally:
        with connection.cursor() as cursor:
            cursor.callproc('icms_pkg.set_app_handles_history', [0])



def submit_application(*, student, internship, resume=None, cover_letter=''):
    """Validate business rules and create an Application + initial SUBMITTED history."""

    if resume is None:
        raise ValidationError('A resume is required to submit an application.')

    if resume.student_id != student.pk:
        raise ValidationError(
            'Attached resume must belong to the applying student.'
        )

    submitted_status = get_or_create_status('SUBMITTED')

    with transaction.atomic():
        # Lock the internship so concurrent submissions/placement operations
        # cannot make decisions using an outdated internship state.
        internship = Internship.objects.select_for_update().get(pk=internship.pk)

        today = datetime.date.today()

        if internship.status != 'OPEN':
            raise ValidationError('This internship is not open for applications.')

        if internship.deadline < today:
            raise ValidationError(
                'The application deadline for this internship has passed.'
            )

        if student.cgpa < internship.minimum_cgpa:
            raise ValidationError(
                f'Minimum required CGPA is {internship.minimum_cgpa:.2f}; '
                f'your CGPA is {student.cgpa:.2f}.'
            )

        if internship.remaining_positions <= 0:
            raise ValidationError(
                'This internship has no remaining positions.'
            )

        if Application.objects.filter(
            student=student,
            internship=internship
        ).exists():
            raise ValidationError(
                'You have already applied for this internship.'
            )

        with _oracle_history_guard():
            application = Application.objects.create(
                student=student,
                internship=internship,
                resume=resume,
                status=submitted_status,
                cover_letter=cover_letter,
            )

            ApplicationStatusHistory.objects.create(
                application=application,
                status=submitted_status,
                note='Application submitted by student',
            )

    return application



def update_application_status(application, new_status, note=''):
    """Update application status and create one history row per real transition."""

    if isinstance(new_status, str):
        status_obj = get_or_create_status(new_status)
    else:
        status_obj = new_status

    with transaction.atomic():
        locked_application = (
            Application.objects.select_for_update()
            .select_related('status')
            .get(pk=application.pk)
        )

        if locked_application.status_id == status_obj.pk:
            return locked_application

        with _oracle_history_guard():
            locked_application.status = status_obj
            locked_application.save(update_fields=['status', 'last_updated'])

            ApplicationStatusHistory.objects.create(
                application=locked_application,
                status=status_obj,
                note=(note or '').strip()[:500],
            )

    return locked_application


def expire_overdue_offers():
    """Mark PENDING offers past offer_expiry_date as EXPIRED."""
    today = datetime.date.today()
    return Offer.objects.filter(
        status='PENDING',
        offer_expiry_date__lt=today,
    ).update(status='EXPIRED')




def respond_to_offer(offer, decision):
    """Accept or decline a pending offer safely."""

    decision = decision.upper()

    if decision not in ('ACCEPTED', 'DECLINED'):
        raise ValidationError('Invalid offer decision.')

    expired = False

    with transaction.atomic():
        locked_offer = (
            Offer.objects.select_for_update()
            .select_related('application__status')
            .get(pk=offer.pk)
        )

        if locked_offer.status != 'PENDING':
            raise ValidationError('Only PENDING offers can be responded to.')

        if locked_offer.offer_expiry_date < datetime.date.today():
            locked_offer.status = 'EXPIRED'
            locked_offer.save(update_fields=['status'])
            expired = True
        else:
            locked_offer.status = decision
            locked_offer.responded_at = timezone.now()
            locked_offer.save(update_fields=['status', 'responded_at'])

            if decision == 'ACCEPTED':
                update_application_status(
                    locked_offer.application,
                    'ACCEPTED',
                    note='Student accepted the internship offer.',
                )

    if expired:
        raise ValidationError('This offer has already expired.')

    return locked_offer




def create_placement_for_offer(
    *, offer, start_date=None, end_date=None, status='UPCOMING'
):
    """Create a placement from an accepted offer with capacity protection."""

    with transaction.atomic():
        locked_offer = (
            Offer.objects.select_for_update()
            .select_related('application__internship')
            .get(pk=offer.pk)
        )

        if locked_offer.status != 'ACCEPTED':
            raise ValidationError(
                'Placement can only be created from an ACCEPTED offer.'
            )

        if Placement.objects.filter(offer=locked_offer).exists():
            raise ValidationError('A placement already exists for this offer.')

        internship = Internship.objects.select_for_update().get(
            pk=locked_offer.application.internship_id
        )

        if internship.remaining_positions <= 0:
            raise ValidationError(
                'No remaining positions available for this internship.'
            )

        placement = Placement(
            offer=locked_offer,
            start_date=start_date,
            end_date=end_date,
            status=status,
        )
        placement.full_clean()
        placement.save()

        # Refresh capacity after inserting the placement.
        if (
            internship.remaining_positions <= 0
            and internship.status == 'OPEN'
        ):
            internship.status = 'FILLED'
            internship.save(update_fields=['status'])

    return placement

def update_placement_status(
    *,
    placement,
    new_status,
    start_date=None,
    end_date=None,
):
    """Apply a valid placement lifecycle transition safely."""

    allowed_transitions = {
        'UPCOMING': {'ONGOING'},
        'ONGOING': {'COMPLETED', 'TERMINATED'},
        'COMPLETED': set(),
        'TERMINATED': set(),
    }

    with transaction.atomic():
        locked_placement = (
            Placement.objects.select_for_update()
            .select_related('offer__application')
            .get(pk=placement.pk)
        )

        current_status = locked_placement.status

        if new_status not in allowed_transitions.get(current_status, set()):
            raise ValidationError(
                f'Invalid placement transition: {current_status} to {new_status}.'
            )

        internship = Internship.objects.select_for_update().get(
            pk=locked_placement.offer.application.internship_id
        )

        if start_date:
            locked_placement.start_date = start_date
        elif new_status == 'ONGOING' and not locked_placement.start_date:
            locked_placement.start_date = datetime.date.today()

        if end_date:
            locked_placement.end_date = end_date
        elif new_status == 'COMPLETED':
            locked_placement.end_date = datetime.date.today()

        locked_placement.status = new_status
        locked_placement.full_clean()
        locked_placement.save(
            update_fields=['status', 'start_date', 'end_date']
        )

        # Release capacity without reopening expired or cancelled internships.
        if (
            new_status == 'TERMINATED'
            and internship.status == 'FILLED'
            and internship.remaining_positions > 0
        ):
            internship.status = (
                'OPEN'
                if internship.deadline >= datetime.date.today()
                else 'CLOSED'
            )
            internship.save(update_fields=['status'])


    return locked_placement


def compute_skill_match(student, internship):
    """Compare a student's skills against an internship's required skills."""
    required = list(
        InternshipSkill.objects.filter(internship=internship).select_related('skill')
    )
    if not required:
        return {
            'required_count': 0,
            'matched': [],
            'missing_mandatory': [],
            'missing_optional': [],
            'score': 100,
        }

    student_skills = {
        ss.skill_id: ss
        for ss in StudentSkill.objects.filter(student=student).select_related('skill')
    }
    weights = {'HIGH': 3, 'MEDIUM': 2, 'LOW': 1}
    total_weight = 0
    matched_weight = 0
    matched = []
    missing_mandatory = []
    missing_optional = []

    for req in required:
        w = weights.get(req.importance_level, 1)
        total_weight += w
        if req.skill_id in student_skills:
            matched_weight += w
            matched.append({
                'requirement': req,
                'student_skill': student_skills[req.skill_id],
            })
        elif req.is_mandatory == 'Y':
            missing_mandatory.append(req)
        else:
            missing_optional.append(req)

    score = round((matched_weight / total_weight) * 100) if total_weight else 100
    return {
        'required_count': len(required),
        'matched': matched,
        'missing_mandatory': missing_mandatory,
        'missing_optional': missing_optional,
        'score': score,
    }


def resolve_active_student(request):
    """Resolve the active Student from authenticated Django User or session."""
    if request.user.is_authenticated:
        if hasattr(request.user, 'student_profile'):
            try:
                return request.user.student_profile
            except Student.DoesNotExist:
                pass
        student = (
            Student.objects.select_related('program__department')
            .filter(roll_no__iexact=request.user.username)
            .first()
        )
        if student:
            return student
        if request.user.email:
            student = (
                Student.objects.select_related('program__department')
                .filter(email__iexact=request.user.email)
                .first()
            )
            if student:
                return student

    student_id = request.session.get('student_id')
    if student_id:
        return (
            Student.objects.select_related('program__department')
            .filter(pk=student_id)
            .first()
        )
    return None
