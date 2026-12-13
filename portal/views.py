"""
Views = the Python functions that run when someone opens a page.
Each view receives the request, talks to the database if needed,
and returns an HTML page.
"""

import datetime
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.http import require_POST

from django.core.exceptions import ValidationError
from .services import submit_application


from .models import Interview, Offer, Placement
from .services import respond_to_offer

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
)

from .forms import (
    ApplicationForm,
    CompanyContactForm,
    CompanyForm,
    DepartmentForm,
    InternshipForm,
    ProgramForm,
)


def _open_internships():
    """Return open internships whose application deadline has not passed."""
    return Internship.objects.filter(
        status='OPEN',
        deadline__gte=datetime.date.today()
    )

def home(request):
    """Home page with a few summary numbers."""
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



@login_required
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

@staff_member_required
def department_list(request):
    departments = Department.objects.all().order_by('department_name')

    return render(
        request,
        'portal/admin/departments.html',
        {'departments': departments}
    )


@staff_member_required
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


@staff_member_required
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


@staff_member_required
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

@staff_member_required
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


@staff_member_required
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


@staff_member_required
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


@staff_member_required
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




# ---------- COMPANY MANAGEMENT ----------

@staff_member_required
def company_list(request):
    companies = Company.objects.all().order_by('name')

    return render(request, 'portal/admin/companies.html', {
        'companies': companies,
    })


@staff_member_required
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


@staff_member_required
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


@staff_member_required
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

@staff_member_required
def company_contacts(request, company_id):
    company = get_object_or_404(Company, pk=company_id)

    contacts = CompanyContact.objects.filter(
        company=company
    ).order_by('person_name')

    return render(request, 'portal/admin/company_contacts.html', {
        'company': company,
        'contacts': contacts,
    })


@staff_member_required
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


@staff_member_required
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


@staff_member_required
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

@staff_member_required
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



@staff_member_required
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


@staff_member_required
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



def _get_logged_in_student(request):
    """Resolve a student only through the authenticated Django account."""
    student = Student.objects.filter(user=request.user).first()

    if student:
        return student

    # Support legacy accounts linked by roll number or email.
    student = Student.objects.filter(
        roll_no__iexact=request.user.username
    ).first()

    if student:
        return student

    if request.user.email:
        return Student.objects.filter(
            email__iexact=request.user.email
        ).first()

    return None


@login_required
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


@login_required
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
