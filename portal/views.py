"""
Views = the Python functions that run when someone opens a page.
Each view receives the request, talks to the database if needed,
and returns an HTML page.
"""

import datetime
import re
import time

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction, connections
from django.contrib import messages
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.db.models import Count
from .permissions import  role_required, system_admin_required
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.http import require_POST

from django.core.exceptions import ValidationError
from .services import (
    submit_application,
    update_application_status,
)


from .models import Interview, Offer, Placement
from .services import (
    submit_application,
    update_application_status,
    respond_to_offer,
    create_placement_for_offer,
    update_placement_status,
)

from .models import (
    Application,
    Company,
    CompanyContact,
    Department,
    Internship,
    InternshipSkill,
    Program,
    Resume,
    Student,
    Skill, 
    StudentSkill,
    ApplicationStatus,
)

from .forms import (
    ApplicationForm,
    CompanyContactForm,
    CompanyForm,
    CompanyInternshipForm,
    DepartmentForm,
    InternshipForm,
    ProgramForm,
    StudentForm,
    StudentSelfProfileForm,
    StudentSkillForm,
    ResumeUploadForm,
    ApplicationStatusTransitionForm,
    InterviewForm,
    OfferForm,
    PlacementForm,
    CompanyRegistrationForm,
    DepartmentAccessRequestForm,
)


def _open_internships():
    """Return open internships whose application deadline has not passed."""
    return Internship.objects.filter(
        status='OPEN',
        deadline__gte=datetime.date.today()
    )


def _registration_redirect_if_authenticated(request):
    if request.user.is_authenticated:
        return redirect('home')
    return None


def company_register(request):
    """Create a company login and a pending company profile."""
    response = _registration_redirect_if_authenticated(request)
    if response:
        return response

    if request.method == 'POST':
        form = CompanyRegistrationForm(request.POST)

        if form.is_valid():
            try:
                with transaction.atomic():
                    User = get_user_model()
                    user = User.objects.create_user(
                        username=form.cleaned_data['username'],
                        email=form.cleaned_data['company_email'],
                        password=form.cleaned_data['password1'],
                    )

                    company = form.save(commit=False)
                    company.user = user
                    company.verification_status = 'PENDING'
                    company.save()

                messages.success(
                    request,
                    'Company registration submitted. Sign in to check your '
                    'verification status. Portal access begins after admin approval.',
                )
                return redirect('login')

            except IntegrityError:
                form.add_error(
                    None,
                    'The company name, email, or username is already registered. '
                    'Please review your details.',
                )
    else:
        form = CompanyRegistrationForm()

    return render(
        request,
        'portal/register_company.html',
        {'form': form},
    )


def department_access_request(request):
    """Request access to an existing department without creating duplicates."""
    response = _registration_redirect_if_authenticated(request)
    if response:
        return response

    if request.method == 'POST':
        form = DepartmentAccessRequestForm(request.POST)

        if form.is_valid():
            try:
                with transaction.atomic():
                    department = (
                        Department.objects.select_for_update()
                        .get(pk=form.cleaned_data['department'].pk)
                    )

                    # Recheck ownership inside the transaction.
                    if department.user_id is not None:
                        form.add_error(
                            'department',
                            'This department already has a representative.',
                        )
                    else:
                        User = get_user_model()
                        user = User.objects.create_user(
                            username=form.cleaned_data['username'],
                            email=form.cleaned_data['email'],
                            password=form.cleaned_data['password1'],
                        )

                        department.user = user
                        department.verification_status = 'PENDING'
                        department.save(
                            update_fields=['user', 'verification_status']
                        )

                if not form.errors:
                    messages.success(
                        request,
                        'Your department access request has been submitted. '
                        'Sign in to check its verification status.',
                    )
                    return redirect('login')

            except Department.DoesNotExist:
                form.add_error(
                    'department',
                    'This department is no longer available for access requests.',
                )
            except IntegrityError:
                form.add_error(
                    None,
                    'The username or email is already registered, or this '
                    'department has just been assigned. Please review your details.',
                )
    else:
        form = DepartmentAccessRequestForm()

    return render(
        request,
        'portal/request_department_access.html',
        {'form': form},
    )


@login_required
def organization_status(request):
    """Show the verification state of the signed-in organization account."""
    company = Company.objects.filter(user=request.user).first()
    department = Department.objects.filter(user=request.user).first()

    # A user must never use this page to bypass role-conflict handling.
    if company and department:
        return render(
            request,
            'portal/organization_status.html',
            {'conflicted': True},
            status=403,
        )

    organization = company or department

    if organization is None:
        return redirect('home')

    organization_type = 'Company' if company else 'Department'
    organization_name = company.name if company else department.department_name

    return render(
        request,
        'portal/organization_status.html',
        {
            'organization': organization,
            'organization_type': organization_type,
            'organization_name': organization_name,
            'verification_status': organization.verification_status,
        },
    )


def home(request):
    """Home page with a few summary numbers."""
    if request.user.is_authenticated:
        company = Company.objects.filter(user=request.user).first()
        department = Department.objects.filter(user=request.user).first()

        if company and company.verification_status != 'APPROVED':
            return redirect('organization_status')

        if department and department.verification_status != 'APPROVED':
            return redirect('organization_status')

    context = {
        'total_students': Student.objects.count(),
        'total_companies': Company.objects.count(),
        'open_internships': _open_internships().count(),
        'total_applications': Application.objects.count(),
    }
    return render(request, 'portal/home.html', context)


def internship_list(request):
    """Show all open internships so students can browse them."""
    internships = (_open_internships()
                   .select_related('company')
                   .order_by('deadline'))
    return render(request, 'portal/internships.html', {'internships': internships})


def internship_detail(request, internship_id):
    """One internship with full details."""
    internship = get_object_or_404(
        Internship.objects.select_related('company')
                          .prefetch_related('internshipskill_set__skill'),
        pk=internship_id)
    is_open = (internship.status == 'OPEN'
               and internship.deadline >= datetime.date.today())
    return render(request, 'portal/internship_detail.html',
                  {'internship': internship, 'is_open': is_open})



@role_required('student')
def apply(request, internship_id):
    """Allow a logged-in student to apply using their own student profile."""
    internship = get_object_or_404(
        Internship.objects.select_related('company'),
        pk=internship_id
    )

    student = Student.objects.filter(user=request.user).first()

    if student is None:
        messages.error(
            request,
            'Your account is not linked to a student profile. '
            'Please contact the administrator.'
        )
        return redirect('internship_detail', internship_id=internship.id)

    if not _open_internships().filter(pk=internship.pk).exists():
        messages.error(
            request,
            'This internship is closed and no longer accepts applications.'
        )
        return redirect('internship_detail', internship_id=internship.id)

    if request.method == 'POST':
        form = ApplicationForm(
            request.POST,
            request.FILES,
            active_student=student
        )

        if form.is_valid():
            uploaded_file = form.cleaned_data.get('resume_file')
            selected_resume = form.cleaned_data.get('existing_resume')

            try:
                with transaction.atomic():
                    if uploaded_file:
                        resume = Resume.objects.create(
                            student=student,
                            title=uploaded_file.name,
                            file=uploaded_file
                        )
                    else:
                        resume = selected_resume

                    application = submit_application(
                        student=student,
                        internship=internship,
                        resume=resume,
                        cover_letter=form.cleaned_data.get('cover_letter', '')
                    )

            except ValidationError as error:
                messages.error(request, ' '.join(error.messages))
                return render(
                    request,
                    'portal/apply.html',
                    {'form': form, 'internship': internship}
                )

            except IntegrityError:
                messages.error(
                    request,
                    'You may already have applied for this internship, '
                    'or the submitted data conflicts with an existing record.'
                )
                return redirect(
                    'internship_detail',
                    internship_id=internship.id
                )

            request.session['last_application_id'] = application.pk
            return redirect('application_success')

    else:
        form = ApplicationForm(active_student=student)

    return render(
        request,
        'portal/apply.html',
        {'form': form, 'internship': internship}
    )


@login_required
def application_success(request):
    """Show confirmation only to the student who submitted the application."""
    app_id = request.session.get('last_application_id')
    student = Student.objects.filter(user=request.user).first()

    application = None
    if app_id and student:
        application = (
            Application.objects
            .select_related('student', 'internship')
            .filter(pk=app_id, student=student)
            .first()
        )

    if application is None:
        return redirect('internship_list')

    return render(
        request,
        'portal/success.html',
        {'application': application}
    )


# ==========================================================
# ACADEMIC MANAGEMENT
# ==========================================================


# ---------------- DEPARTMENT VIEWS ----------------

@system_admin_required
def department_list(request):
    departments = Department.objects.all().order_by('department_name')

    return render(
        request,
        'portal/admin/departments.html',
        {'departments': departments}
    )


@system_admin_required
def department_create(request):
    if request.method == 'POST':
        form = DepartmentForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, 'Department created successfully.')
            return redirect('department_list')
    else:
        form = DepartmentForm()

    return render(
        request,
        'portal/admin/department_form.html',
        {'form': form, 'title': 'Add Department'}
    )


@system_admin_required
def department_edit(request, department_id):
    department = get_object_or_404(Department, pk=department_id)

    if request.method == 'POST':
        form = DepartmentForm(request.POST, instance=department)

        if form.is_valid():
            form.save()
            messages.success(request, 'Department updated successfully.')
            return redirect('department_list')
    else:
        form = DepartmentForm(instance=department)

    return render(
        request,
        'portal/admin/department_form.html',
        {'form': form, 'title': 'Edit Department'}
    )


@system_admin_required
@require_POST
def department_delete(request, department_id):
    department = get_object_or_404(Department, pk=department_id)

    try:
        department.delete()
        messages.success(request, 'Department deleted successfully.')
    except ProtectedError:
        messages.error(
            request,
            'This department cannot be deleted because it has associated programs.'
        )

    return redirect('department_list')


# ---------------- PROGRAM VIEWS ----------------

@system_admin_required
def program_list(request):
    programs = (
        Program.objects
        .select_related('department')
        .all()
        .order_by('department__department_name', 'program_name')
    )

    return render(
        request,
        'portal/admin/programs.html',
        {'programs': programs}
    )


@system_admin_required
def program_create(request):
    if request.method == 'POST':
        form = ProgramForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, 'Program created successfully.')
            return redirect('program_list')
    else:
        form = ProgramForm()

    return render(
        request,
        'portal/admin/program_form.html',
        {'form': form, 'title': 'Add Program'}
    )


@system_admin_required
def program_edit(request, program_id):
    program = get_object_or_404(Program, pk=program_id)

    if request.method == 'POST':
        form = ProgramForm(request.POST, instance=program)

        if form.is_valid():
            form.save()
            messages.success(request, 'Program updated successfully.')
            return redirect('program_list')
    else:
        form = ProgramForm(instance=program)

    return render(
        request,
        'portal/admin/program_form.html',
        {'form': form, 'title': 'Edit Program'}
    )


@system_admin_required
@require_POST
def program_delete(request, program_id):
    program = get_object_or_404(Program, pk=program_id)

    try:
        program.delete()
        messages.success(request, 'Program deleted successfully.')
    except ProtectedError:
        messages.error(
            request,
            'This program cannot be deleted because students are associated with it.'
        )

    return redirect('program_list')



# ---------- DEPARTMENT PORTAL ----------

def _get_department_for_user(user):
    """Return only the department explicitly linked to this account."""
    return Department.objects.filter(user=user).first()


@role_required('department')
def department_dashboard(request):
    """Department-scoped academic and recruitment intelligence dashboard."""
    from django.db.models import Count, F
    from django.utils import timezone
    from .models import Interview, Offer

    department = _get_department_for_user(request.user)

    if department is None:
        messages.error(request, 'No department profile is linked to your account.')
        return redirect('home')

    programs = Program.objects.filter(department=department)
    students = Student.objects.filter(program__department=department)

    # Every recruitment metric is scoped through the applicant's program.
    applications = Application.objects.filter(
        student__program__department=department
    ).select_related('student', 'internship', 'status')

    interviews = Interview.objects.filter(
        application__student__program__department=department
    )

    offers = Offer.objects.filter(
        application__student__program__department=department
    )

    placements = Placement.objects.filter(
        offer__application__student__program__department=department
    )

    now = timezone.now()

    program_count = programs.count()
    student_count = students.count()
    application_count = applications.count()
    active_student_count = applications.values('student_id').distinct().count()
    internship_count = applications.values('internship_id').distinct().count()
    interview_count = interviews.count()
    upcoming_interview_count = interviews.filter(
        interview_date__gte=now,
        result='PENDING',
    ).count()
    offer_count = offers.count()
    pending_offer_count = offers.filter(status='PENDING').count()
    accepted_offer_count = offers.filter(status='ACCEPTED').count()
    placement_count = placements.count()
    active_placement_count = placements.filter(
        status__in=['UPCOMING', 'ONGOING']
    ).count()
    completed_placement_count = placements.filter(
        status='COMPLETED'
    ).count()

    # Group application statuses without multiplying application rows.
    status_breakdown = list(
        applications.values('status__name')
        .annotate(total=Count('id'))
        .order_by('-total', 'status__name')
    )
    max_status_count = max(
        (row['total'] for row in status_breakdown),
        default=0,
    )
    for row in status_breakdown:
        row['percentage'] = round(
            row['total'] * 100 / max_status_count, 1
        ) if max_status_count else 0

    offer_status_breakdown = list(
        offers.values('status')
        .annotate(total=Count('id'))
        .order_by('-total', 'status')
    )

    placement_status_breakdown = list(
        placements.values('status')
        .annotate(total=Count('id'))
        .order_by('-total', 'status')
    )

    # These are employers receiving applications from this department's
    # students, not a claim that a formal department-company partnership exists.
    top_employers = list(
        applications.values(
            'internship__company_id',
            company_name=F('internship__company__name'),
        )
        .annotate(
            application_count=Count('id'),
            student_count=Count('student', distinct=True),
            internship_count=Count('internship', distinct=True),
        )
        .order_by('-application_count', 'company_name')[:5]
    )

    employers_engaged_count = (
        applications.values('internship__company_id')
        .distinct()
        .count()
    )

    recent_applications = applications.order_by('-applied_at')[:8]
    recent_interviews = (
        interviews.select_related(
            'application',
            'application__student',
            'application__internship',
        )
        .order_by('-interview_date')[:5]
    )

    recent_students = (
        students.select_related('program').order_by('-id')[:5]
    )
    recent_programs = programs.order_by('program_name')[:5]

    student_engagement_rate = round(
        active_student_count * 100 / student_count, 1
    ) if student_count else 0

    placement_rate = round(
        placement_count * 100 / application_count, 1
    ) if application_count else 0

    context = {
        'department': department,
        'program_count': program_count,
        'student_count': student_count,
        'application_count': application_count,
        'active_student_count': active_student_count,
        'internship_count': internship_count,
        'interview_count': interview_count,
        'upcoming_interview_count': upcoming_interview_count,
        'offer_count': offer_count,
        'pending_offer_count': pending_offer_count,
        'accepted_offer_count': accepted_offer_count,
        'placement_count': placement_count,
        'active_placement_count': active_placement_count,
        'completed_placement_count': completed_placement_count,
        'employers_engaged_count': employers_engaged_count,
        'student_engagement_rate': student_engagement_rate,
        'placement_rate': placement_rate,
        'status_breakdown': status_breakdown,
        'offer_status_breakdown': offer_status_breakdown,
        'placement_status_breakdown': placement_status_breakdown,
        'top_employers': top_employers,
        'recent_applications': recent_applications,
        'recent_interviews': recent_interviews,
        'recent_students': recent_students,
        'recent_programs': recent_programs,
    }

    return render(request, 'portal/department/dashboard.html', context)


@role_required('department')
def department_program_list(request):
    from django.core.paginator import Paginator
    from django.db.models import Count, Q

    department = _get_department_for_user(request.user)
    if department is None:
        messages.error(request, 'No department profile is linked to your account.')
        return redirect('home')

    search_query = request.GET.get('q', '').strip()
    degree_filter = request.GET.get('degree', '').strip()

    programs = Program.objects.filter(
        department=department
    ).annotate(
        student_count=Count('students')
    )

    if search_query:
        programs = programs.filter(
            Q(program_name__icontains=search_query)
            | Q(program_code__icontains=search_query)
        )

    valid_degrees = {
        choice[0] for choice in Program.DEGREE_LEVEL_CHOICES
    }

    if degree_filter in valid_degrees:
        programs = programs.filter(degree_level=degree_filter)
    else:
        degree_filter = ''

    programs = programs.order_by('program_name')
    total_programs = programs.count()
    page_obj = Paginator(programs, 10).get_page(request.GET.get('page'))

    return render(request, 'portal/department/programs.html', {
        'department': department,
        'programs': page_obj,
        'page_obj': page_obj,
        'search_query': search_query,
        'degree_filter': degree_filter,
        'degree_choices': Program.DEGREE_LEVEL_CHOICES,
        'total_programs': total_programs,
    })

@role_required('department')
def department_program_create(request):
    department = _get_department_for_user(request.user)
    if department is None:
        messages.error(request, 'No department profile is linked to your account.')
        return redirect('home')

    allowed_departments = Department.objects.filter(pk=department.pk)

    if request.method == 'POST':
        form = ProgramForm(
            request.POST,
            department_queryset=allowed_departments,
        )
        if form.is_valid():
            program = form.save(commit=False)
            program.department = department
            program.save()
            messages.success(request, 'Program created successfully.')
            return redirect('department_program_list')
    else:
        form = ProgramForm(
            initial={'department': department.pk},
            department_queryset=allowed_departments,
        )

    return render(request, 'portal/department/program_form.html', {
        'department': department,
        'form': form,
        'title': 'Add Program',
    })


@role_required('department')
def department_program_edit(request, program_id):
    department = _get_department_for_user(request.user)
    if department is None:
        messages.error(request, 'No department profile is linked to your account.')
        return redirect('home')

    program = get_object_or_404(
        Program,
        pk=program_id,
        department=department,
    )
    allowed_departments = Department.objects.filter(pk=department.pk)

    if request.method == 'POST':
        form = ProgramForm(
            request.POST,
            instance=program,
            department_queryset=allowed_departments,
        )
        if form.is_valid():
            updated_program = form.save(commit=False)
            updated_program.department = department
            updated_program.save()
            messages.success(request, 'Program updated successfully.')
            return redirect('department_program_list')
    else:
        form = ProgramForm(
            instance=program,
            department_queryset=allowed_departments,
        )

    return render(request, 'portal/department/program_form.html', {
        'department': department,
        'form': form,
        'title': 'Edit Program',
    })


@role_required('department')
@require_POST
def department_program_delete(request, program_id):
    department = _get_department_for_user(request.user)
    if department is None:
        messages.error(request, 'No department profile is linked to your account.')
        return redirect('home')

    program = get_object_or_404(
        Program,
        pk=program_id,
        department=department,
    )

    try:
        program.delete()
        messages.success(request, 'Program deleted successfully.')
    except ProtectedError:
        messages.error(
            request,
            'This program cannot be deleted because students are associated with it.',
        )

    return redirect('department_program_list')


@role_required('department')
def department_student_list(request):
    from django.core.paginator import Paginator
    from django.db.models import Q

    department = _get_department_for_user(request.user)
    if department is None:
        messages.error(request, 'No department profile is linked to your account.')
        return redirect('home')

    search_query = request.GET.get('q', '').strip()
    program_filter = request.GET.get('program', '').strip()
    semester_filter = request.GET.get('semester', '').strip()

    students = Student.objects.filter(
        program__department=department
    ).select_related('program')

    if search_query:
        students = students.filter(
            Q(name__icontains=search_query)
            | Q(roll_no__icontains=search_query)
            | Q(email__icontains=search_query)
        )

    allowed_program_ids = set(
        Program.objects.filter(
            department=department
        ).values_list('pk', flat=True)
    )

    if program_filter.isdigit() and int(program_filter) in allowed_program_ids:
        students = students.filter(program_id=int(program_filter))
    else:
        program_filter = ''

    if semester_filter.isdigit() and 1 <= int(semester_filter) <= 12:
        students = students.filter(current_semester=int(semester_filter))
    else:
        semester_filter = ''

    students = students.order_by('roll_no')
    total_students = students.count()
    page_obj = Paginator(students, 15).get_page(request.GET.get('page'))

    return render(request, 'portal/department/students.html', {
        'department': department,
        'students': page_obj,
        'page_obj': page_obj,
        'search_query': search_query,
        'program_filter': program_filter,
        'semester_filter': semester_filter,
        'program_choices': Program.objects.filter(
            department=department
        ).order_by('program_name'),
        'semester_choices': range(1, 13),
        'total_students': total_students,
    })

@role_required('department')
def department_student_create(request):
    department = _get_department_for_user(request.user)
    if department is None:
        messages.error(request, 'No department profile is linked to your account.')
        return redirect('home')

    allowed_programs = Program.objects.filter(department=department)

    if request.method == 'POST':
        form = StudentForm(
            request.POST,
            program_queryset=allowed_programs,
        )
        if form.is_valid():
            student = form.save(commit=False)
            student.user = None
            student.save()
            messages.success(request, 'Student record created successfully.')
            return redirect('department_student_list')
    else:
        form = StudentForm(program_queryset=allowed_programs)

    return render(request, 'portal/department/student_form.html', {
        'department': department,
        'form': form,
        'title': 'Add Student',
    })


@role_required('department')
def department_student_edit(request, student_id):
    department = _get_department_for_user(request.user)
    if department is None:
        messages.error(request, 'No department profile is linked to your account.')
        return redirect('home')

    student = get_object_or_404(
        Student,
        pk=student_id,
        program__department=department,
    )
    allowed_programs = Program.objects.filter(department=department)

    if request.method == 'POST':
        form = StudentForm(
            request.POST,
            instance=student,
            program_queryset=allowed_programs,
        )
        if form.is_valid():
            updated_student = form.save(commit=False)
            # Never change or claim an existing student's login account here.
            updated_student.user = student.user
            updated_student.save()
            messages.success(request, 'Student record updated successfully.')
            return redirect('department_student_list')
    else:
        form = StudentForm(
            instance=student,
            program_queryset=allowed_programs,
        )

    return render(request, 'portal/department/student_form.html', {
        'department': department,
        'form': form,
        'title': 'Edit Student',
    })


@role_required('department')
@require_POST
def department_student_delete(request, student_id):
    department = _get_department_for_user(request.user)
    if department is None:
        messages.error(request, 'No department profile is linked to your account.')
        return redirect('home')

    student = get_object_or_404(
        Student,
        pk=student_id,
        program__department=department,
    )

    try:
        student.delete()
        messages.success(request, 'Student record deleted successfully.')
    except ProtectedError:
        messages.error(
            request,
            'This student cannot be deleted because recruitment records are linked to the profile.',
        )

    return redirect('department_student_list')




@role_required('department')
def department_application_list(request):
    """Read-only recruitment monitoring for the authenticated department."""
    from django.core.paginator import Paginator
    from django.db.models import Prefetch, Q

    department = _get_department_for_user(request.user)
    if department is None:
        messages.error(request, 'No department profile is linked to your account.')
        return redirect('home')

    search_query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    program_filter = request.GET.get('program', '').strip()

    applications = Application.objects.filter(
        student__program__department=department
    ).select_related(
        'student',
        'student__program',
        'internship',
        'internship__company',
        'status',
        'offer',
    ).prefetch_related(
        Prefetch(
            'interviews',
            queryset=Interview.objects.order_by('-interview_date'),
            to_attr='department_interviews',
        )
    )

    if search_query:
        applications = applications.filter(
            Q(student__name__icontains=search_query)
            | Q(student__roll_no__icontains=search_query)
            | Q(student__email__icontains=search_query)
            | Q(internship__title__icontains=search_query)
            | Q(internship__company__name__icontains=search_query)
        )

    valid_status_ids = set(
        ApplicationStatus.objects.values_list('pk', flat=True)
    )
    if status_filter.isdigit() and int(status_filter) in valid_status_ids:
        applications = applications.filter(status_id=int(status_filter))
    else:
        status_filter = ''

    department_programs = Program.objects.filter(
        department=department
    ).order_by('program_name')

    valid_program_ids = set(
        department_programs.values_list('pk', flat=True)
    )
    if program_filter.isdigit() and int(program_filter) in valid_program_ids:
        applications = applications.filter(
            student__program_id=int(program_filter)
        )
    else:
        program_filter = ''

    applications = applications.order_by('-applied_at', '-pk')

    total_applications = applications.count()
    page_obj = Paginator(applications, 15).get_page(
        request.GET.get('page')
    )

    return render(request, 'portal/department/applications.html', {
        'department': department,
        'applications': page_obj,
        'page_obj': page_obj,
        'search_query': search_query,
        'status_filter': status_filter,
        'program_filter': program_filter,
        'status_choices': ApplicationStatus.objects.order_by('name'),
        'program_choices': department_programs,
        'total_applications': total_applications,
    })


# ---------- COMPANY MANAGEMENT ----------

@system_admin_required
def company_list(request):
    companies = Company.objects.all().order_by('name')

    return render(request, 'portal/admin/companies.html', {
        'companies': companies,
    })


@system_admin_required
@require_POST
def organization_verification_update(request, organization_type, organization_id):
    """Approve or reject a company or department organization account."""

    organizations = {
        'company': (Company, 'company_list', 'Company'),
        'department': (Department, 'department_list', 'Department'),
    }

    configuration = organizations.get(organization_type)
    if configuration is None:
        from django.http import Http404
        raise Http404("Unknown organization type.")

    model, list_url, label = configuration
    organization = get_object_or_404(model, pk=organization_id)

    decision = request.POST.get('decision')
    if decision not in ('APPROVED', 'REJECTED'):
        messages.error(request, 'Invalid verification decision.')
        return redirect(list_url)

    organization.verification_status = decision
    organization.save(update_fields=['verification_status'])

    if decision == 'APPROVED':
        messages.success(request, f'{label} approved successfully.')
    else:
        messages.warning(request, f'{label} rejected.')

    return redirect(list_url)


@system_admin_required
def company_create(request):
    if request.method == 'POST':
        form = CompanyForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, 'Company registered successfully.')
            return redirect('company_list')
    else:
        form = CompanyForm()

    return render(request, 'portal/admin/company_form.html', {
        'form': form,
        'title': 'Register Company',
    })


@system_admin_required
def company_edit(request, company_id):
    company = get_object_or_404(Company, pk=company_id)

    if request.method == 'POST':
        form = CompanyForm(request.POST, instance=company)

        if form.is_valid():
            form.save()
            messages.success(request, 'Company updated successfully.')
            return redirect('company_list')
    else:
        form = CompanyForm(instance=company)

    return render(request, 'portal/admin/company_form.html', {
        'form': form,
        'title': 'Edit Company',
    })


@system_admin_required
@require_POST
def company_delete(request, company_id):
    company = get_object_or_404(Company, pk=company_id)

    has_internships = company.internships.exists()
    has_contacts = CompanyContact.objects.filter(company=company).exists()

    if has_internships or has_contacts:
        messages.error(
            request,
            'This company cannot be deleted because it has associated '
            'internships or contacts.'
        )
        return redirect('company_list')

    try:
        company.delete()
        messages.success(request, 'Company deleted successfully.')
    except ProtectedError:
        messages.error(
            request,
            'This company cannot be deleted because related records exist.'
        )

    return redirect('company_list')

# ---------- COMPANY CONTACT MANAGEMENT ----------

@system_admin_required
def company_contacts(request, company_id):
    company = get_object_or_404(Company, pk=company_id)

    contacts = CompanyContact.objects.filter(
        company=company
    ).order_by('person_name')

    return render(request, 'portal/admin/company_contacts.html', {
        'company': company,
        'contacts': contacts,
    })


@system_admin_required
def company_contact_create(request, company_id):
    company = get_object_or_404(Company, pk=company_id)

    if request.method == 'POST':
        form = CompanyContactForm(request.POST or None, company=company)

        if form.is_valid():
            contact = form.save(commit=False)
            contact.company = company
            contact.save()

            messages.success(
                request,
                'Company contact added successfully.'
            )
            return redirect('company_contacts', company_id=company.pk)
    else:
        form = CompanyContactForm(company=company)

    return render(request, 'portal/admin/company_contact_form.html', {
        'form': form,
        'company': company,
        'title': 'Add Company Contact',
    })


@system_admin_required
def company_contact_edit(request, contact_id):
    contact = get_object_or_404(
        CompanyContact.objects.select_related('company'),
        pk=contact_id
    )

    if request.method == 'POST':
        form = CompanyContactForm(request.POST, instance=contact)

        if form.is_valid():
            form.save()
            messages.success(
                request,
                'Company contact updated successfully.'
            )
            return redirect(
                'company_contacts',
                company_id=contact.company_id
            )
    else:
        form = CompanyContactForm(instance=contact)

    return render(request, 'portal/admin/company_contact_form.html', {
        'form': form,
        'company': contact.company,
        'title': 'Edit Company Contact',
    })


@system_admin_required
@require_POST
def company_contact_delete(request, contact_id):
    contact = get_object_or_404(CompanyContact, pk=contact_id)
    company_id = contact.company_id

    try:
        contact.delete()
        messages.success(
            request,
            'Company contact deleted successfully.'
        )
    except ProtectedError:
        messages.error(
            request,
            'This contact cannot be deleted because it is associated '
            'with one or more internships.'
        )

    return redirect('company_contacts', company_id=company_id)



# ---------- INTERNSHIP MANAGEMENT ----------

@system_admin_required
def internship_management_list(request):
    internships = (
        Internship.objects
        .select_related('company')
        .all()
        .order_by('-deadline')
    )

    return render(
        request,
        'portal/admin/internships.html',
        {'internships': internships}
    )



# ---------- INTERNSHIP MANAGEMENT ----------

def save_internship_skills(form, internship):
    selected_skill_ids = []

    for skill in form.skill_options:
        if form.cleaned_data.get(f'skill_{skill.pk}'):
            selected_skill_ids.append(skill.pk)

            InternshipSkill.objects.update_or_create(
                internship=internship,
                skill=skill,
                defaults={
                    'importance_level': form.cleaned_data[
                        f'importance_{skill.pk}'
                    ],
                    'is_mandatory': form.cleaned_data[
                        f'mandatory_{skill.pk}'
                    ],
                }
            )

    InternshipSkill.objects.filter(
        internship=internship
    ).exclude(
        skill_id__in=selected_skill_ids
    ).delete()



@system_admin_required
def internship_create(request):
    if request.method == 'POST':
        form = InternshipForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                internship = form.save()
                save_internship_skills(form, internship)

            messages.success(
                request,
                'Internship registered successfully.'
            )
            return redirect('internship_management_list')

    else:
        form = InternshipForm()

    return render(
        request,
        'portal/internship_form.html',
        {
            'form': form,
            'page_title': 'Add Internship',
        }
    )


@system_admin_required
def internship_edit(request, internship_id):
    internship = get_object_or_404(Internship, id=internship_id)

    if request.method == 'POST':
        form = InternshipForm(request.POST, instance=internship)

        if form.is_valid():
            with transaction.atomic():
                internship = form.save()
                save_internship_skills(form, internship)

            messages.success(
                request,
                'Internship updated successfully.'
            )
            return redirect('internship_management_list')

    else:
        form = InternshipForm(instance=internship)

    return render(
        request,
        'portal/internship_form.html',
        {
            'form': form,
            'page_title': 'Edit Internship',
        }
    )


# ---------- COMPANY PORTAL ----------

def _get_company_for_user(user):
    """Return the company explicitly linked to this authenticated account."""
    return Company.objects.filter(user=user).first()


@role_required('company')
def company_dashboard(request):
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    internships = Internship.objects.filter(company=company)

    context = {
        'company': company,
        'internship_count': internships.count(),
        'open_internship_count': internships.filter(status='OPEN').count(),
        'application_count': Application.objects.filter(
            internship__company=company
        ).count(),
        'contact_count': CompanyContact.objects.filter(company=company).count(),
        'recent_internships': internships.order_by('-posted_at')[:5],
    }

    return render(request, 'portal/company/dashboard.html', context)


@role_required('company')
def company_internship_list(request):
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    internships = (
        Internship.objects
        .filter(company=company)
        .select_related('contact')
        .order_by('-posted_at')
    )

    return render(request, 'portal/company/internships.html', {
        'company': company,
        'internships': internships,
    })


@role_required('company')
def company_internship_create(request):
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    internship = Internship(company=company)

    if request.method == 'POST':
        form = CompanyInternshipForm(
            request.POST,
            instance=internship,
            company=company,
        )

        if form.is_valid():
            with transaction.atomic():
                internship = form.save(commit=False)
                internship.company = company
                internship.full_clean()
                internship.save()
                form.save_m2m()
                save_internship_skills(form, internship)

            messages.success(request, 'Internship created successfully.')
            return redirect('company_internship_list')
    else:
        form = CompanyInternshipForm(
            instance=internship,
            company=company,
        )

    return render(request, 'portal/company/internship_form.html', {
        'form': form,
        'company': company,
        'page_title': 'Create Internship',
    })


@role_required('company')
def company_internship_edit(request, internship_id):
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    internship = get_object_or_404(
        Internship,
        pk=internship_id,
        company=company,
    )

    if request.method == 'POST':
        form = CompanyInternshipForm(
            request.POST,
            instance=internship,
            company=company,
        )

        if form.is_valid():
            with transaction.atomic():
                internship = form.save(commit=False)
                internship.company = company
                internship.full_clean()
                internship.save()
                form.save_m2m()
                save_internship_skills(form, internship)

            messages.success(request, 'Internship updated successfully.')
            return redirect('company_internship_list')
    else:
        form = CompanyInternshipForm(
            instance=internship,
            company=company,
        )

    return render(request, 'portal/company/internship_form.html', {
        'form': form,
        'company': company,
        'page_title': 'Edit Internship',
    })


@role_required('company')
def company_contact_list(request):
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    contacts = CompanyContact.objects.filter(
        company=company
    ).order_by('person_name')

    return render(request, 'portal/company/contacts.html', {
        'company': company,
        'contacts': contacts,
    })


@role_required('company')
def company_portal_contact_create(request):
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    if request.method == 'POST':
        form = CompanyContactForm(request.POST, company=company)

        if form.is_valid():
            contact = form.save(commit=False)
            contact.company = company
            contact.save()

            messages.success(request, 'Contact added successfully.')
            return redirect('company_contact_list')
    else:
        form = CompanyContactForm(company=company)

    return render(request, 'portal/company/contact_form.html', {
        'form': form,
        'company': company,
        'page_title': 'Add Contact',
    })


@role_required('company')
def company_portal_contact_edit(request, contact_id):
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    contact = get_object_or_404(
        CompanyContact,
        pk=contact_id,
        company=company,
    )

    if request.method == 'POST':
        form = CompanyContactForm(request.POST, instance=contact)

        if form.is_valid():
            form.save()
            messages.success(request, 'Contact updated successfully.')
            return redirect('company_contact_list')
    else:
        form = CompanyContactForm(instance=contact)

    return render(request, 'portal/company/contact_form.html', {
        'form': form,
        'company': company,
        'page_title': 'Edit Contact',
    })


@role_required('company')
@require_POST
def company_portal_contact_delete(request, contact_id):
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    contact = get_object_or_404(
        CompanyContact,
        pk=contact_id,
        company=company,
    )

    try:
        contact.delete()
        messages.success(request, 'Contact deleted successfully.')
    except ProtectedError:
        messages.error(
            request,
            'This contact cannot be deleted because it is used by an internship.'
        )

    return redirect('company_contact_list')


@role_required('company')
def company_applicants(request, internship_id):
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    internship = get_object_or_404(
        Internship,
        pk=internship_id,
        company=company,
    )

    applications = (
        Application.objects
        .filter(internship=internship)
        .select_related('student', 'status', 'resume', 'offer')
        .prefetch_related('interviews', 'status_history__status')
        .order_by('-applied_at')
    )

    status_options = ApplicationStatus.objects.filter(
        name__in=[
            'UNDER_REVIEW',
            'SHORTLISTED',
            'INTERVIEWED',
            'REJECTED',
        ]
    ).order_by('name')

    status_summary = [
        {'name': item['status__name'], 'count': item['total']}
        for item in (
            applications.values('status__name')
            .annotate(total=Count('pk'))
            .order_by('status__name')
        )
    ]

    return render(request, 'portal/company/applicants.html', {
        'company': company,
        'internship': internship,
        'applications': applications,
        'status_options': status_options,
        'status_summary': status_summary,
    })


@role_required('company')
def company_resume_download(request, application_id):
    """Download only the resume attached to this company's application."""
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    application = get_object_or_404(
        Application.objects.select_related('student', 'resume'),
        pk=application_id,
        internship__company=company,
    )

    resume = application.resume

    if not resume.file:
        raise Http404('No resume file is available for this application.')

    try:
        file_handle = resume.file.open('rb')
    except (OSError, ValueError):
        raise Http404('The resume file could not be found.')

    filename = f"{application.student.roll_no}_resume.pdf"

    return FileResponse(
        file_handle,
        as_attachment=True,
        filename=filename,
        content_type='application/pdf',
    )


@role_required('company')
@require_POST
def company_application_status_update(request, application_id):
    """Allow a company to update an application belonging to its internship."""
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    application = get_object_or_404(
        Application.objects.select_related(
            'internship',
            'status',
            'student',
        ),
        pk=application_id,
        internship__company=company,
    )

    form = ApplicationStatusTransitionForm(request.POST)

    # Companies can review, shortlist, interview, or reject.
    # OFFERED and ACCEPTED are handled by the offer workflow.
    form.fields['status'].queryset = ApplicationStatus.objects.filter(
        name__in=[
            'UNDER_REVIEW',
            'SHORTLISTED',
            'INTERVIEWED',
            'REJECTED',
        ]
    ).order_by('name')

    if form.is_valid():
        new_status = form.cleaned_data['status'].name
        note = form.cleaned_data['note']

        try:
            update_application_status(
                application,
                new_status,
                note=note,
            )
            messages.success(
                request,
                f"Application status updated to {new_status}."
            )
        except ValidationError as exc:
            messages.error(request, ' '.join(exc.messages))
        except (IntegrityError, ValueError) as exc:
            messages.error(request, f'Unable to update application: {exc}')
    else:
        messages.error(request, 'Please select a valid application status.')

    return redirect(
        'company_applicants',
        internship_id=application.internship_id,
    )


def _get_logged_in_student(request):
    """Return only the student explicitly linked to this authenticated account."""
    if not request.user.is_authenticated:
        return None

    return Student.objects.filter(user=request.user).first()


@role_required('company')
def company_interview_create(request, application_id):
    """Schedule an interview for an application owned by this company."""
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    application = get_object_or_404(
        Application.objects.select_related('internship', 'student', 'status'),
        pk=application_id,
        internship__company=company,
    )

    form = InterviewForm(
        request.POST or None,
        fixed_application=application,
    )

    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                interview = form.save(commit=False)
                interview.application = application
                interview.full_clean()
                interview.save()

                if form.cleaned_data.get('log_status'):
                    update_application_status(
                        application,
                        'INTERVIEWED',
                        note='Application moved to INTERVIEWED when an interview was scheduled.',
                    )

            messages.success(request, 'Interview scheduled successfully.')
            return redirect(
                'company_applicants',
                internship_id=application.internship_id,
            )

        except ValidationError as exc:
            messages.error(request, ' '.join(exc.messages))
        except IntegrityError:
            messages.error(
                request,
                'This interview round already exists or conflicts with a database constraint.',
            )

    return render(
        request,
        'portal/company/interview_form.html',
        {
            'form': form,
            'application': application,
        },
    )


@role_required('company')
def company_offer_create(request, application_id):
    """Issue an offer for an application owned by this company."""
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    application = get_object_or_404(
        Application.objects.select_related('internship', 'student', 'status'),
        pk=application_id,
        internship__company=company,
    )

    form = OfferForm(
        request.POST or None,
        fixed_application=application,
    )

    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                offer = form.save(commit=False)
                offer.application = application
                offer.full_clean()
                offer.save()

                update_application_status(
                    application,
                    'OFFERED',
                    note='An internship offer was issued to the student.',
                )

            messages.success(
                request,
                'Offer issued successfully. The student can now respond to it.',
            )
            return redirect(
                'company_applicants',
                internship_id=application.internship_id,
            )

        except ValidationError as exc:
            messages.error(request, ' '.join(exc.messages))
        except IntegrityError:
            messages.error(
                request,
                'An offer already exists or conflicts with a database constraint.',
            )

    return render(
        request,
        'portal/company/offer_form.html',
        {
            'form': form,
            'application': application,
        },
    )


@role_required('company')
def company_placement_list(request):
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    placements = (
        Placement.objects
        .filter(offer__application__internship__company=company)
        .select_related(
            'offer__application__student',
            'offer__application__internship',
        )
        .order_by('-start_date', '-pk')
    )

    return render(
        request,
        'portal/company/placements.html',
        {
            'company': company,
            'placements': placements,
        },
    )


@role_required('company')
def company_placement_create(request):
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    form = PlacementForm(
        request.POST or None,
        company=company,
    )

    if request.method == 'POST' and form.is_valid():
        offer = form.cleaned_data['offer']

        # Defense in depth: never trust a submitted offer outside this company.
        if offer.application.internship.company_id != company.pk:
            messages.error(request, 'You cannot manage another company’s offer.')
            return redirect('company_placement_list')

        try:
            placement = create_placement_for_offer(
                offer=offer,
                start_date=form.cleaned_data['start_date'],
                end_date=form.cleaned_data['end_date'],
                status=form.cleaned_data['status'],
            )

            messages.success(request, 'Placement created successfully.')
            return redirect('company_placement_list')

        except ValidationError as exc:
            form.add_error(None, ' '.join(exc.messages))
        except IntegrityError:
            form.add_error(
                None,
                'A placement already exists or a database constraint was violated.',
            )

    return render(
        request,
        'portal/company/placement_form.html',
        {
            'form': form,
            'company': company,
        },
    )


@role_required('company')
@require_POST
def company_placement_status_update(request, placement_id):
    company = _get_company_for_user(request.user)

    if company is None:
        messages.error(request, 'No company profile is linked to your account.')
        return redirect('home')

    placement = get_object_or_404(
        Placement.objects.select_related('offer__application__internship'),
        pk=placement_id,
        offer__application__internship__company=company,
    )

    new_status = request.POST.get('status', '').upper()
    start_date_raw = request.POST.get('start_date', '').strip()
    end_date_raw = request.POST.get('end_date', '').strip()

    try:
        start_date = (
            datetime.date.fromisoformat(start_date_raw)
            if start_date_raw else None
        )
        end_date = (
            datetime.date.fromisoformat(end_date_raw)
            if end_date_raw else None
        )

        update_placement_status(
            placement=placement,
            new_status=new_status,
            start_date=start_date,
            end_date=end_date,
        )

        messages.success(request, 'Placement status updated successfully.')

    except (ValidationError, ValueError) as exc:
        if isinstance(exc, ValidationError):
            error_message = ' '.join(exc.messages)
        else:
            error_message = 'Enter valid dates in YYYY-MM-DD format.'

        messages.error(request, error_message)

    except IntegrityError:
        messages.error(
            request,
            'The placement update conflicts with a database constraint.',
        )

    return redirect('company_placement_list')



@role_required('student')
def student_dashboard(request):
    """Show the authenticated student's internship activity."""
    student = _get_logged_in_student(request)

    if student is None:
        messages.error(
            request,
            'No student profile is linked to your account.'
        )
        return redirect('home')

    applications = (
        Application.objects
        .filter(student=student)
        .select_related('internship', 'status', 'internship__company')
        .order_by('-applied_at')
    )

    offers = (
        Offer.objects
        .filter(application__student=student)
        .select_related('application__internship')
        .order_by('-offer_date')
    )

    interviews = (
        Interview.objects
        .filter(application__student=student)
        .select_related('application__internship')
        .order_by('-interview_date')
    )

    placements = (
        Placement.objects
        .filter(offer__application__student=student)
        .select_related('offer__application__internship')
        .order_by('-start_date')
    )

    return render(
        request,
        'portal/student_dashboard.html',
        {
            'student': student,
            'applications': applications,
            'offers': offers,
            'interviews': interviews,
            'placements': placements,
        }
    )


@role_required('student')
@require_POST
def student_offer_response(request, offer_id):
    """Allow a student to respond only to their own pending offer."""
    student = _get_logged_in_student(request)

    if student is None:
        messages.error(request, 'Student profile not found.')
        return redirect('home')

    offer = get_object_or_404(
        Offer.objects.select_related('application'),
        pk=offer_id,
        application__student=student,
    )

    decision = request.POST.get('decision', '').upper()

    try:
        respond_to_offer(offer, decision)
        messages.success(
            request,
            f'Your offer response was recorded: {decision}.'
        )
    except ValidationError as error:
        messages.error(request, ' '.join(error.messages))

    return redirect('student_dashboard')


# ==========================================================
# STUDENT SELF-SERVICE PORTAL
# ==========================================================

@role_required('student')
def student_profile(request):
    student = _get_logged_in_student(request)

    if student is None:
        messages.error(request, 'No student profile is linked to your account.')
        return redirect('home')

    form = StudentSelfProfileForm(
        request.POST or None,
        instance=student,
    )

    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Your contact information was updated.')
        return redirect('student_profile')

    return render(request, 'portal/student/profile.html', {
        'student': student,
        'form': form,
    })


@role_required('student')
def student_skill_list(request):
    student = _get_logged_in_student(request)

    if student is None:
        return redirect('home')

    skills = (
        StudentSkill.objects
        .filter(student=student)
        .select_related('skill')
        .order_by('skill__name')
    )

    return render(request, 'portal/student/skills.html', {
        'skills': skills,
    })


@role_required('student')
def student_skill_create(request):
    student = _get_logged_in_student(request)

    if student is None:
        return redirect('home')

    form = StudentSkillForm(
        request.POST or None,
        student=student,
    )

    if request.method == 'POST' and form.is_valid():
        student_skill = form.save(commit=False)
        student_skill.student = student
        student_skill.save()
        messages.success(request, 'Skill added to your profile.')
        return redirect('student_skill_list')

    return render(request, 'portal/student/skill_form.html', {
        'form': form,
        'page_title': 'Add Skill',
    })


@role_required('student')
def student_skill_edit(request, skill_id):
    student = _get_logged_in_student(request)

    if student is None:
        return redirect('home')

    student_skill = get_object_or_404(
        StudentSkill,
        pk=skill_id,
        student=student,
    )

    form = StudentSkillForm(
        request.POST or None,
        instance=student_skill,
        student=student,
    )

    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Skill updated.')
        return redirect('student_skill_list')

    return render(request, 'portal/student/skill_form.html', {
        'form': form,
        'page_title': 'Edit Skill',
    })


@role_required('student')
@require_POST
def student_skill_delete(request, skill_id):
    student = _get_logged_in_student(request)

    if student is None:
        return redirect('home')

    student_skill = get_object_or_404(
        StudentSkill,
        pk=skill_id,
        student=student,
    )
    student_skill.delete()

    messages.success(request, 'Skill removed from your profile.')
    return redirect('student_skill_list')


@role_required('student')
def student_resume_list(request):
    student = _get_logged_in_student(request)

    if student is None:
        return redirect('home')

    form = ResumeUploadForm(
        request.POST or None,
        request.FILES or None,
        student=student,
    )

    if request.method == 'POST' and form.is_valid():
        resume = form.save(commit=False)
        resume.student = student
        resume.save()
        messages.success(request, 'Resume uploaded successfully.')
        return redirect('student_resume_list')

    resumes = Resume.objects.filter(student=student).order_by('-uploaded_at')

    return render(request, 'portal/student/resumes.html', {
        'form': form,
        'resumes': resumes,
    })


@role_required('student')
def student_resume_download(request, resume_id):
    student = _get_logged_in_student(request)

    if student is None:
        return redirect('home')

    resume = get_object_or_404(
        Resume,
        pk=resume_id,
        student=student,
    )

    if not resume.file:
        messages.error(request, 'This resume has no attached file.')
        return redirect('student_resume_list')

    return FileResponse(
        resume.file.open('rb'),
        as_attachment=True,
        filename=os.path.basename(resume.file.name),
        content_type='application/pdf',
    )


@role_required('student')
@require_POST
def student_resume_delete(request, resume_id):
    student = _get_logged_in_student(request)

    if student is None:
        return redirect('home')

    resume = get_object_or_404(
        Resume,
        pk=resume_id,
        student=student,
    )

    file_name = resume.file.name if resume.file else None
    storage = resume.file.storage if resume.file else None

    resume.delete()

    if file_name and storage:
        transaction.on_commit(lambda: storage.delete(file_name))

    messages.success(request, 'Resume deleted.')
    return redirect('student_resume_list')

# Secure student account activation flow.
from .student_onboarding import student_account_claim


@login_required
@system_admin_required
def sql_query_runner(request):
    """Superuser-only, guarded read-only SQL console for Oracle."""
    if not request.user.is_superuser:
        return HttpResponseForbidden("Superuser access required.")

    sql = ""
    columns = []
    rows = []
    error = None
    row_count = 0
    elapsed_ms = None
    truncated = False

    if request.method == "POST":
        sql = request.POST.get("sql", "").strip()

        if not sql:
            error = "Enter a SQL query."
        elif len(sql) > 10000:
            error = "Query exceeds the 10,000-character limit."
        else:
            query = sql.rstrip()

            # Permit one optional trailing semicolon only.
            if query.endswith(";"):
                query = query[:-1].rstrip()

            if not query:
                error = "Enter a SQL query."
            elif ";" in query:
                error = "Multiple SQL statements are not allowed."
            elif re.search(r"--|/\*|\*/", query):
                error = "SQL comments are not allowed."
            elif not re.match(r"^(SELECT|WITH)\b", query, re.IGNORECASE):
                error = "Only SELECT and WITH queries are allowed."
            elif re.search(
                r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|"
                r"TRUNCATE|GRANT|REVOKE|COMMIT|ROLLBACK|SAVEPOINT|"
                r"BEGIN|DECLARE|EXECUTE|CALL|LOCK|FLASHBACK|PURGE|"
                r"AUDIT|NOAUDIT|RENAME|ANALYZE|ASSOCIATE|DISASSOCIATE|"
                r"FUNCTION|PROCEDURE|PACKAGE|JAVA)\b",
                query,
                re.IGNORECASE,
            ):
                error = "The query contains a prohibited SQL operation or keyword."
            elif re.search(r"\bFOR\s+UPDATE\b|\bNEXTVAL\b|\bCURRVAL\b", query, re.IGNORECASE):
                error = "Locking clauses and sequence state access are not allowed."
            elif re.search(r"\b(DBMS_|UTL_|HTTPURITYPE|EXTPROC|ORDSYS\.)", query, re.IGNORECASE):
                error = "Access to potentially dangerous Oracle packages is blocked."
            elif "@" in query or ":" in query:
                error = "Database links and bind-variable syntax are not supported."
            else:
                started = time.perf_counter()
                try:
                    with connections["default"].cursor() as cursor:
                        cursor.arraysize = 201
                        cursor.execute(query)

                        if cursor.description is None:
                            raise ValueError("The statement did not return a result set.")

                        columns = [description[0] for description in cursor.description]
                        fetched = cursor.fetchmany(201)
                        truncated = len(fetched) > 200
                        fetched = fetched[:200]

                        def display_value(value):
                            if value is None:
                                return "NULL"
                            if hasattr(value, "read"):
                                value = value.read()
                            if isinstance(value, bytes):
                                return value.decode("utf-8", errors="replace")
                            return str(value)

                        rows = [
                            [display_value(value) for value in record]
                            for record in fetched
                        ]
                        row_count = len(rows)

                except Exception as exc:
                    columns = []
                    rows = []
                    row_count = 0
                    error = str(exc)

                elapsed_ms = round((time.perf_counter() - started) * 1000, 2)

    return render(
        request,
        "portal/sql_query_runner.html",
        {
            "sql": sql,
            "columns": columns,
            "rows": rows,
            "row_count": row_count,
            "elapsed_ms": elapsed_ms,
            "error": error,
            "truncated": truncated,
        },
    )
