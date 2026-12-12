"""
Views = the Python functions that run when someone opens a page.
Each view receives the request, talks to the database if needed,
and returns an HTML page.
"""

import datetime
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.http import require_POST

from .models import (
    Application, ApplicationStatus, ApplicationStatusHistory,
    Company, Department, Internship, InternshipSkill, Program, Resume, Student,
)
from .forms import (
    ApplicationForm,
    DepartmentForm,
    ProgramForm,
    CompanyForm,
    InternshipForm,
)


def _open_internships():
    """Internships that are marked Open AND whose deadline has not passed."""
    return Internship.objects.filter(
        status='Open', deadline__gte=datetime.date.today()) #The deadline must be greater than or equal to today's date.Here, __gte means greater than or equal to.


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
    is_open = (internship.status == 'Open'
               and internship.deadline >= datetime.date.today())
    return render(request, 'portal/internship_detail.html',
                  {'internship': internship, 'is_open': is_open})


def apply(request, internship_id):
    """Handle the apply form. Shows the form (GET) or saves the application (POST)."""
    internship = get_object_or_404(Internship.objects.select_related('company'),
                                   pk=internship_id)

    # closed / expired internships cannot receive applications
    if not _open_internships().filter(pk=internship.pk).exists():
        messages.error(request, 'This internship is closed and no longer accepts applications.')
        return redirect('internship_detail', internship_id=internship.id)

    if request.method == 'POST':
        form = ApplicationForm(request.POST, request.FILES)
        if form.is_valid():
            student = form.cleaned_data['student']

            # duplicate check: proposal says prevent duplicate applications
            if Application.objects.filter(student=student, internship=internship).exists():
                messages.error(request, 'You already applied for this internship.')
                return redirect('internship_detail', internship_id=internship.id)

            try:
                # all-or-nothing: no orphan resume / application if something fails
                with transaction.atomic():
                    uploaded_file = form.cleaned_data.get('resume_file')
                    if uploaded_file:
                        resume = Resume.objects.create(
                            student=student, title=uploaded_file.name, file=uploaded_file)
                    else:
                        # fall back to the student's most recent saved resume (may be None)
                        resume = (Resume.objects.filter(student=student)
                                  .order_by('-uploaded_at').first())

                    application = Application.objects.create(
                        student=student,
                        internship=internship,
                        resume=resume,
                        cover_letter=form.cleaned_data['cover_letter'],
                    )

                    # record the first status in the history table
                    submitted_status, _ = ApplicationStatus.objects.get_or_create(
                        name='Submitted')
                    ApplicationStatusHistory.objects.create(
                        application=application,
                        status=submitted_status,
                        note='Application submitted by student',
                    )
            except IntegrityError:
                # two simultaneous submissions hit the unique (student, internship) rule
                messages.error(request, 'You already applied for this internship.')
                return redirect('internship_detail', internship_id=internship.id)

            # Post/Redirect/Get: refreshing the success page must not re-submit
            request.session['last_application_id'] = application.id
            return redirect('application_success')
    else:
        form = ApplicationForm()

    return render(request, 'portal/apply.html', {'form': form, 'internship': internship})


def application_success(request):
    """Confirmation page shown after a successful application."""
    app_id = request.session.get('last_application_id')
    application = (Application.objects
                   .select_related('student', 'internship')
                   .filter(pk=app_id).first()) if app_id else None
    if application is None:
        return redirect('internship_list')
    return render(request, 'portal/success.html', {'application': application})

def internship_list(request):
    internships = (
        Internship.objects
        .select_related('company')
        .filter(status='Open', deadline__gte=datetime.date.today())
        .order_by('deadline')
    )

    return render(
        request,
        'portal/internships.html',
        {'internships': internships}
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
        'portal/admin/internship_form.html',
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
        'portal/admin/internship_form.html',
        {
            'form': form,
            'page_title': 'Edit Internship',
        }
    )
