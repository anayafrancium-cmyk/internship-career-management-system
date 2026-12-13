import datetime

from django.db import migrations
from django.utils import timezone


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


def backfill_and_normalize(apps, schema_editor):
    Department = apps.get_model('portal', 'Department')
    Student = apps.get_model('portal', 'Student')
    StudentSkill = apps.get_model('portal', 'StudentSkill')
    Company = apps.get_model('portal', 'Company')
    CompanyContact = apps.get_model('portal', 'CompanyContact')
    Internship = apps.get_model('portal', 'Internship')
    Resume = apps.get_model('portal', 'Resume')
    ApplicationStatus = apps.get_model('portal', 'ApplicationStatus')
    Application = apps.get_model('portal', 'Application')
    ApplicationStatusHistory = apps.get_model('portal', 'ApplicationStatusHistory')
    Interview = apps.get_model('portal', 'Interview')
    Offer = apps.get_model('portal', 'Offer')
    Placement = apps.get_model('portal', 'Placement')

    # 1. Ensure Department.department_name has no duplicates before adding unique constraint
    seen_dept_names = set()
    for dept in Department.objects.order_by('id'):
        key = dept.department_name.strip()
        if key in seen_dept_names:
            dept.department_name = f'{key} ({dept.department_code})'[:100]
            dept.save(update_fields=['department_name'])
        seen_dept_names.add(dept.department_name)

    # 2. Ensure Student first_name / last_name / name / years are consistent
    for st in Student.objects.order_by('id'):
        changed = []
        if not st.first_name and st.name:
            parts = st.name.strip().split(None, 1)
            st.first_name = parts[0][:50]
            st.last_name = (parts[1] if len(parts) > 1 else '-')[:50]
            changed.extend(['first_name', 'last_name'])
        if st.enrollment_year < 2000 or st.enrollment_year > 2100:
            st.enrollment_year = 2026
            changed.append('enrollment_year')
        if st.graduation_year < st.enrollment_year:
            st.graduation_year = st.enrollment_year + 4
            changed.append('graduation_year')
        if changed:
            st.save(update_fields=changed)

    # 3. Normalize StudentSkill.proficiency to UPPERCASE
    for ss in StudentSkill.objects.all():
        upper_val = (ss.proficiency or 'BEGINNER').upper()
        if upper_val not in ('BEGINNER', 'INTERMEDIATE', 'ADVANCED', 'EXPERT'):
            upper_val = 'BEGINNER'
        if ss.proficiency != upper_val:
            ss.proficiency = upper_val
            ss.save(update_fields=['proficiency'])

    # 4. Backfill Company.company_email and Company.location, and deduplicate CompanyContact emails
    used_company_emails = set(
        Company.objects.exclude(company_email__isnull=True)
        .exclude(company_email='')
        .values_list('company_email', flat=True)
    )
    for comp in Company.objects.order_by('id'):
        changed = []
        if not comp.company_email:
            first_contact = CompanyContact.objects.filter(company=comp).order_by('id').first()
            candidate = first_contact.email if first_contact else f'info+{comp.pk}@company.local'
            if candidate in used_company_emails:
                candidate = f'info+{comp.pk}@company.local'
            used_company_emails.add(candidate)
            comp.company_email = candidate[:100]
            changed.append('company_email')
        if not comp.location:
            comp.location = (comp.address or 'Not Specified').strip()[:150] or 'Not Specified'
            changed.append('location')
        if changed:
            comp.save(update_fields=changed)

    for comp in Company.objects.order_by('id'):
        seen_emails = set()
        for cc in CompanyContact.objects.filter(company=comp).order_by('id'):
            em = cc.email.strip().lower()
            if em in seen_emails:
                cc.email = f'{cc.pk}+{em}'[:100]
                cc.save(update_fields=['email'])
            seen_emails.add(cc.email.lower())

    # 5. Backfill Internship fields and normalize status
    now = timezone.now()
    for ip in Internship.objects.order_by('id'):
        changed = []
        if ip.contact_id is None:
            cc = CompanyContact.objects.filter(company_id=ip.company_id).order_by('id').first()
            if cc is None:
                cc = CompanyContact.objects.create(
                    company_id=ip.company_id,
                    person_name='HR Contact',
                    designation='Recruiter',
                    email=ip.company.company_email,
                    phone='',
                )
            ip.contact_id = cc.id
            changed.append('contact')
        if ip.stipend is None:
            ip.stipend = 0
            changed.append('stipend')
        if ip.start_date is None or ip.start_date <= ip.deadline:
            ip.start_date = ip.deadline + datetime.timedelta(days=7)
            changed.append('start_date')
        if ip.posted_at is None:
            ip.posted_at = now
            changed.append('posted_at')
        upper_status = (ip.status or 'OPEN').upper()
        if upper_status not in ('OPEN', 'CLOSED', 'FILLED', 'CANCELLED'):
            upper_status = 'OPEN'
        if ip.status != upper_status:
            ip.status = upper_status
            changed.append('status')
        if changed:
            ip.save(update_fields=changed)

    # 6. Deduplicate Resume (student, title)
    seen_resumes = set()
    for res in Resume.objects.order_by('id'):
        key = (res.student_id, res.title)
        if key in seen_resumes:
            res.title = f'{res.title[:90]} ({res.pk})'
            res.save(update_fields=['title'])
        seen_resumes.add((res.student_id, res.title))

    # 7. Normalize ApplicationStatus names and seed canonical statuses.
    # First group rows by their normalized name. Prefer an already-canonical
    # row; otherwise retain the row with the lowest primary key.
    name_map = {'INTERVIEW': 'INTERVIEWED'}

    status_rows = list(ApplicationStatus.objects.order_by('id'))
    status_groups = {}

    for status in status_rows:
        normalized = (status.name or '').strip().upper()
        target_name = name_map.get(normalized, normalized)

        if not target_name:
            target_name = 'SUBMITTED'

        status_groups.setdefault(target_name, []).append(status)

    canonical_objs = {}

    # Temporarily rename rows to avoid unique-name collisions while merging.
    for status in status_rows:
        temporary_name = f'TMP{status.pk}'
        ApplicationStatus.objects.filter(pk=status.pk).update(
            name=temporary_name
        )

    for target_name, group in status_groups.items():
        # Prefer an existing row whose original name was already canonical.
        exact_matches = [
            status for status in group
            if (status.name or '').strip() == target_name
        ]

        if exact_matches:
            keep = min(exact_matches, key=lambda obj: obj.pk)
        else:
            keep = min(group, key=lambda obj: obj.pk)

        # Redirect all foreign-key references before deleting duplicates.
        for status in group:
            if status.pk == keep.pk:
                continue

            ApplicationStatusHistory.objects.filter(
                status_id=status.pk
            ).update(status_id=keep.pk)

            Application.objects.filter(
                status_id=status.pk
            ).update(status_id=keep.pk)

            ApplicationStatus.objects.filter(pk=status.pk).delete()

        # Give the surviving row its canonical name.
        ApplicationStatus.objects.filter(pk=keep.pk).update(
            name=target_name
        )

        keep.name = target_name
        canonical_objs[target_name] = keep

    # Create any missing canonical statuses.
    for canonical_name in CANONICAL_STATUSES:
        if canonical_name not in canonical_objs:
            obj, _ = ApplicationStatus.objects.get_or_create(
                name=canonical_name
            )
            canonical_objs[canonical_name] = obj

    submitted_status = canonical_objs['SUBMITTED']

    # 8. Backfill Application.status and Application.last_updated
    for app in Application.objects.order_by('id'):
        latest = (
            ApplicationStatusHistory.objects
            .filter(application=app)
            .order_by('-changed_at', '-id')
            .first()
        )
        changed = []
        if app.status_id is None:
            app.status_id = latest.status_id if latest else submitted_status.id
            changed.append('status')
        if app.last_updated is None:
            app.last_updated = latest.changed_at if latest else (app.applied_at or now)
            changed.append('last_updated')
        if changed:
            app.save(update_fields=changed)

    # 9. Normalize Interview rows
    round_counters = {}
    for iv in Interview.objects.order_by('application_id', 'interview_date', 'id'):
        rnd = round_counters.get(iv.application_id, 0) + 1
        round_counters[iv.application_id] = rnd
        changed = []
        if iv.interview_round != rnd:
            iv.interview_round = rnd
            changed.append('interview_round')
        if not iv.interviewer_name:
            iv.interviewer_name = 'Placement Panel'
            changed.append('interviewer_name')
        umode = (iv.mode or 'ONLINE').upper()
        if umode not in ('ONSITE', 'ONLINE', 'PHONE'):
            umode = 'ONLINE'
        if iv.mode != umode:
            iv.mode = umode
            changed.append('mode')
        uresult = (iv.result or 'PENDING').upper()
        if uresult not in ('PENDING', 'PASSED', 'FAILED', 'NO_SHOW'):
            uresult = 'PENDING'
        if iv.result != uresult:
            iv.result = uresult
            changed.append('result')
        if changed:
            iv.save(update_fields=changed)

    # 10. Normalize Offer rows
    for off in Offer.objects.order_by('id'):
        changed = []
        base_date = off.offer_date or datetime.date.today()
        if off.offer_expiry_date is None or off.offer_expiry_date < base_date:
            off.offer_expiry_date = base_date + datetime.timedelta(days=7)
            changed.append('offer_expiry_date')
        if off.joining_date is None or off.joining_date < base_date:
            off.joining_date = base_date + datetime.timedelta(days=14)
            changed.append('joining_date')
        ustatus = (off.status or 'PENDING').upper()
        if ustatus not in ('PENDING', 'ACCEPTED', 'DECLINED', 'EXPIRED', 'WITHDRAWN'):
            ustatus = 'PENDING'
        if off.status != ustatus:
            off.status = ustatus
            changed.append('status')
        if ustatus in ('ACCEPTED', 'DECLINED') and off.responded_at is None:
            off.responded_at = now
            changed.append('responded_at')
        if changed:
            off.save(update_fields=changed)

    # 11. Normalize Placement rows
    for pl in Placement.objects.order_by('id'):
        changed = []
        pstatus = (pl.status or 'UPCOMING').upper()
        if pstatus not in ('UPCOMING', 'ONGOING', 'COMPLETED', 'TERMINATED'):
            pstatus = 'ONGOING'
        if pl.status != pstatus:
            pl.status = pstatus
            changed.append('status')
        if pstatus != 'UPCOMING' and pl.start_date is None:
            pl.start_date = datetime.date.today()
            changed.append('start_date')
        if pstatus == 'COMPLETED' and pl.end_date is None:
            pl.end_date = pl.start_date or datetime.date.today()
            changed.append('end_date')
        if pl.start_date and pl.end_date and pl.end_date < pl.start_date:
            pl.end_date = pl.start_date
            changed.append('end_date')
        if changed:
            pl.save(update_fields=changed)


class Migration(migrations.Migration):

    dependencies = [
        ('portal', '0012_schema_add_nullable_fields'),
    ]

    operations = [
        migrations.RunPython(backfill_and_normalize, migrations.RunPython.noop),
    ]
