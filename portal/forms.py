import datetime

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.validators import FileExtensionValidator

from .models import (
    Application,
    ApplicationStatus,
    Company,
    CompanyContact,
    Department,
    Internship,
    InternshipSkill,
    Interview,
    Offer,
    Placement,
    Program,
    Resume,
    Skill,
    Student,
    StudentSkill,
)

MAX_RESUME_MB = 5


class PortalLoginForm(AuthenticationForm):
    username = forms.CharField(
        label='Username or Roll Number',
        widget=forms.TextInput(
            attrs={'class': 'form-control', 'placeholder': 'e.g. admin or BCSF25M545'}
        ),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(
            attrs={'class': 'form-control', 'placeholder': 'Enter your password'}
        ),
    )


class StudentAccountClaimForm(forms.Form):
    """Links an existing Student record to a Django auth User account."""

    roll_no = forms.CharField(
        max_length=20,
        label='Registration / Roll Number',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. BCSF25M545'}),
    )
    email = forms.EmailField(
        label='University Email',
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'student@university.edu'}),
    )
    password1 = forms.CharField(
        label='Choose Password',
        min_length=8,
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
    )
    password2 = forms.CharField(
        label='Confirm Password',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
    )

    def clean(self):
        cleaned = super().clean()
        roll_no = (cleaned.get('roll_no') or '').strip()
        email = (cleaned.get('email') or '').strip()
        p1 = cleaned.get('password1')
        p2 = cleaned.get('password2')

        if p1 and p2 and p1 != p2:
            self.add_error('password2', 'Passwords do not match.')

        if roll_no and email:
            student = Student.objects.filter(
                roll_no__iexact=roll_no,
                email__iexact=email,
            ).first()
            if not student:
                raise forms.ValidationError(
                    'No student record matched that roll number and university email.'
                )
            if student.user_id is not None:
                raise forms.ValidationError(
                    'An account is already registered for this student. Please sign in.'
                )
            if User.objects.filter(username__iexact=student.roll_no).exists():
                raise forms.ValidationError(
                    'A user with this roll number already exists. Please sign in.'
                )
            cleaned['student'] = student
        return cleaned


class ApplicationForm(forms.Form):
    """The form a student fills to apply for an internship."""

    student = forms.ModelChoiceField(
        queryset=Student.objects.all().order_by('roll_no'),
        empty_label='Select your roll number',
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    existing_resume = forms.ModelChoiceField(
        queryset=Resume.objects.none(),
        required=False,
        empty_label='Use latest saved resume (or upload a new PDF below)',
        label='Saved resume (optional)',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    resume_file = forms.FileField(
        required=False,
        validators=[FileExtensionValidator(['pdf'])],
        label='Upload new resume as PDF (optional, max 5 MB)',
        widget=forms.ClearableFileInput(
            attrs={'class': 'form-control', 'accept': '.pdf,application/pdf'}
        ),
    )
    cover_letter = forms.CharField(
        widget=forms.Textarea(
            attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Briefly explain your relevant skills and interest...',
            }
        ),
        required=False,
        label='Short cover letter (optional)',
    )

    def __init__(self, *args, active_student=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.active_student = active_student
        if active_student is not None:
            self.fields['student'].initial = active_student.pk
            self.fields['student'].widget = forms.HiddenInput()
            self.fields['existing_resume'].queryset = Resume.objects.filter(
                student=active_student
            ).order_by('-uploaded_at')
        else:
            self.fields['student'].required = True
            self.fields['existing_resume'].widget = forms.HiddenInput()

    def clean_resume_file(self):
        f = self.cleaned_data.get('resume_file')
        if f and f.size > MAX_RESUME_MB * 1024 * 1024:
            raise forms.ValidationError(f'Resume must be under {MAX_RESUME_MB} MB.')
        return f

    def clean(self):
        cleaned = super().clean()
        student = self.active_student or cleaned.get('student')
        if not student:
            self.add_error('student', 'Please select your student roll number.')
        cleaned['student'] = student
        existing_resume = cleaned.get('existing_resume')
        if existing_resume and student and existing_resume.student_id != student.id:
            raise forms.ValidationError('Selected resume does not belong to this student.')
        if not existing_resume and not cleaned.get('resume_file'):
            self.add_error(
                'resume_file',
                'Please select a saved resume or upload a new PDF.'
            )
        return cleaned



# ---------- ACADEMIC MANAGEMENT FORMS ----------


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ['department_name', 'department_code']
        widgets = {
            'department_name': forms.TextInput(attrs={'class': 'form-control'}),
            'department_code': forms.TextInput(attrs={'class': 'form-control'}),
        }



class ProgramForm(forms.ModelForm):
    department = forms.ModelChoiceField(
        queryset=Department.objects.all().order_by('department_code'),
        empty_label='Select department code',
        label='Department Code',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        model = Program
        fields = [
            'department',
            'program_name',
            'program_code',
            'degree_level',
            'duration_years',
        ]
        widgets = {
            'program_name': forms.TextInput(attrs={'class': 'form-control'}),
            'program_code': forms.TextInput(attrs={'class': 'form-control'}),
            'degree_level': forms.Select(attrs={'class': 'form-select'}),
            'duration_years': forms.NumberInput(
                attrs={'class': 'form-control', 'step': '0.5', 'min': '1', 'max': '7'}
            ),
        }

    def __init__(self, *args, **kwargs):
        department_queryset = kwargs.pop('department_queryset', None)
        super().__init__(*args, **kwargs)

        if department_queryset is not None:
            self.fields['department'].queryset = department_queryset

        self.fields['department'].label_from_instance = (
            lambda obj: f'{obj.department_code} - {obj.department_name}'
        )


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = [
            'roll_no',
            'first_name',
            'last_name',
            'email',
            'phone',
            'program',
            'current_semester',
            'cgpa',
            'enrollment_year',
            'graduation_year',
        ]
        labels = {
            'roll_no': 'Registration / Roll Number',
            'cgpa': 'CGPA (0.00 - 4.00)',
        }
        widgets = {
            'roll_no': forms.TextInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'program': forms.Select(attrs={'class': 'form-select'}),
            'current_semester': forms.NumberInput(
                attrs={'class': 'form-control', 'min': '1', 'max': '12'}
            ),
            'cgpa': forms.NumberInput(
                attrs={'class': 'form-control', 'step': '0.01', 'min': '0', 'max': '4'}
            ),
            'enrollment_year': forms.NumberInput(
                attrs={'class': 'form-control', 'min': '2000', 'max': '2100'}
            ),
            'graduation_year': forms.NumberInput(
                attrs={'class': 'form-control', 'min': '2000', 'max': '2110'}
            ),
        }

    def __init__(self, *args, **kwargs):
        program_queryset = kwargs.pop('program_queryset', None)
        super().__init__(*args, **kwargs)

        if program_queryset is None:
            program_queryset = Program.objects.all()

        self.fields['program'].queryset = (
            program_queryset.select_related('department').order_by('program_name')
        )



class StudentSelfProfileForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = ['phone']
        widgets = {
            'phone': forms.TextInput(
                attrs={'class': 'form-control', 'placeholder': 'e.g. 03001234567'}
            ),
        }


# ---------- SKILL & RESUME FORMS ----------


class SkillForm(forms.ModelForm):
    class Meta:
        model = Skill
        fields = ['name', 'skill_category']
        labels = {'name': 'Skill Name', 'skill_category': 'Category'}
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'skill_category': forms.Select(attrs={'class': 'form-select'}),
        }

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        qs = Skill.objects.filter(name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('A skill with this name already exists.')
        return name


class StudentSkillForm(forms.ModelForm):
    class Meta:
        model = StudentSkill
        fields = ['skill', 'proficiency', 'years_experience']
        widgets = {
            'skill': forms.Select(attrs={'class': 'form-select'}),
            'proficiency': forms.Select(attrs={'class': 'form-select'}),
            'years_experience': forms.NumberInput(
                attrs={'class': 'form-control', 'step': '0.5', 'min': '0', 'max': '40'}
            ),
        }

    def __init__(self, *args, student=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.student = student
        self.fields['skill'].queryset = Skill.objects.all().order_by('name')
        if self.instance.pk:
            self.fields['skill'].disabled = True

    def clean(self):
        cleaned = super().clean()
        skill = cleaned.get('skill')
        if not self.instance.pk and self.student and skill:
            if StudentSkill.objects.filter(student=self.student, skill=skill).exists():
                raise forms.ValidationError('This skill is already listed on the profile.')
        return cleaned


class ResumeUploadForm(forms.ModelForm):
    class Meta:
        model = Resume
        fields = ['title', 'file']
        labels = {'title': 'Resume Title', 'file': 'PDF File (max 5 MB)'}
        widgets = {
            'title': forms.TextInput(
                attrs={'class': 'form-control', 'placeholder': 'e.g. Backend Resume v2'}
            ),
            'file': forms.ClearableFileInput(
                attrs={'class': 'form-control', 'accept': '.pdf,application/pdf'}
            ),
        }

    def __init__(self, *args, student=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.student = student
        self.fields['file'].validators.append(FileExtensionValidator(['pdf']))

    def clean_file(self):
        f = self.cleaned_data.get('file')

        if not f:
            return f

        if f.size > MAX_RESUME_MB * 1024 * 1024:
            raise forms.ValidationError(
                f'Resume must be under {MAX_RESUME_MB} MB.'
            )

        # Check the actual file signature, not just its extension.
        try:
            f.seek(0)
            signature = f.read(5)
            f.seek(0)
        except (AttributeError, OSError):
            raise forms.ValidationError('Unable to read the uploaded file.')

        if signature != b'%PDF-':
            raise forms.ValidationError(
                'Invalid PDF file. Please upload a genuine PDF document.'
            )

        return f

    def clean_title(self):
        title = self.cleaned_data['title'].strip()
        if self.student:
            qs = Resume.objects.filter(student=self.student, title__iexact=title)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError('A resume with this title already exists for this student.')
        return title


# ---------- COMPANY MANAGEMENT FORMS ----------


class CompanyForm(forms.ModelForm):
    class Meta:
        model = Company
        fields = [
            'name',
            'industry',
            'company_email',
            'website',
            'location',
            'company_size',
            'address',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'industry': forms.TextInput(attrs={'class': 'form-control'}),
            'company_email': forms.EmailInput(attrs={'class': 'form-control'}),
            'website': forms.URLInput(attrs={'class': 'form-control'}),
            'location': forms.TextInput(
                attrs={'class': 'form-control', 'placeholder': 'City / Main Office'}
            ),
            'company_size': forms.Select(attrs={'class': 'form-select'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }


class CompanyContactForm(forms.ModelForm):
    class Meta:
        model = CompanyContact
        fields = ['person_name', 'designation', 'email', 'phone']
        widgets = {
            'person_name': forms.TextInput(attrs={'class': 'form-control'}),
            'designation': forms.TextInput(
                attrs={'class': 'form-control', 'placeholder': 'e.g. HR Manager'}
            ),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, company=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company or (self.instance.company if self.instance.pk else None)

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        if self.company:
            qs = CompanyContact.objects.filter(company=self.company, email__iexact=email)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError('This email is already registered for this company.')
        return email


# ---------- INTERNSHIP MANAGEMENT FORMS ----------


class InternshipForm(forms.ModelForm):
    class Meta:
        model = Internship
        fields = [
            'company',
            'contact',
            'title',
            'description',
            'internship_type',
            'work_mode',
            'location',
            'stipend',
            'duration_months',
            'available_positions',
            'minimum_cgpa',
            'deadline',
            'start_date',
            'status',
        ]
        widgets = {
            'company': forms.Select(attrs={'class': 'form-select', 'data-company-select': '1'}),
            'contact': forms.Select(attrs={'class': 'form-select', 'data-contact-select': '1'}),
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'internship_type': forms.Select(attrs={'class': 'form-select'}),
            'work_mode': forms.Select(attrs={'class': 'form-select'}),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
            'stipend': forms.NumberInput(
                attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}
            ),
            'duration_months': forms.NumberInput(
                attrs={'class': 'form-control', 'min': '1', 'max': '12'}
            ),
            'available_positions': forms.NumberInput(
                attrs={'class': 'form-control', 'min': '1'}
            ),
            'minimum_cgpa': forms.NumberInput(
                attrs={'class': 'form-control', 'step': '0.01', 'min': '0', 'max': '4'}
            ),
            'deadline': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'start_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['company'].queryset = Company.objects.all().order_by('name')
        self.fields['company'].empty_label = 'Select a company'

        selected_company_id = None
        if self.is_bound:
            selected_company_id = self.data.get('company')
        elif self.instance.pk:
            selected_company_id = self.instance.company_id
        elif self.initial.get('company'):
            selected_company_id = self.initial.get('company')

        if selected_company_id:
            self.fields['contact'].queryset = CompanyContact.objects.filter(
                company_id=selected_company_id
            ).order_by('person_name')
        else:
            self.fields['contact'].queryset = CompanyContact.objects.select_related('company').order_by(
                'company__name', 'person_name'
            )
        self.fields['contact'].empty_label = 'Select company contact'

        self.skill_options = Skill.objects.all().order_by('name')
        existing_assignments = {}
        if self.instance.pk:
            existing_assignments = {
                assignment.skill_id: assignment
                for assignment in InternshipSkill.objects.filter(internship=self.instance)
            }

        self.skill_rows = []
        for skill in self.skill_options:
            assignment = existing_assignments.get(skill.pk)
            skill_field = f'skill_{skill.pk}'
            importance_field = f'importance_{skill.pk}'
            mandatory_field = f'mandatory_{skill.pk}'

            self.fields[skill_field] = forms.BooleanField(
                required=False,
                label=skill.name,
                initial=assignment is not None,
                widget=forms.CheckboxInput(
                    attrs={
                        'class': 'form-check-input',
                        'data-skill-toggle': f'skill-config-{skill.pk}',
                    }
                ),
            )
            self.fields[importance_field] = forms.ChoiceField(
                choices=InternshipSkill.IMPORTANCE_CHOICES,
                initial=assignment.importance_level if assignment else 'MEDIUM',
                widget=forms.Select(attrs={'class': 'form-select form-select-sm'}),
            )
            self.fields[mandatory_field] = forms.ChoiceField(
                choices=InternshipSkill.MANDATORY_CHOICES,
                initial=assignment.is_mandatory if assignment else 'N',
                widget=forms.Select(attrs={'class': 'form-select form-select-sm'}),
            )
            self.skill_rows.append({
                'skill': skill,
                'checkbox': self[skill_field],
                'importance': self[importance_field],
                'mandatory': self[mandatory_field],
            })

        ordered_fields = list(self.Meta.fields)
        for skill in self.skill_options:
            ordered_fields.extend([
                f'skill_{skill.pk}',
                f'importance_{skill.pk}',
                f'mandatory_{skill.pk}',
            ])
        self.order_fields(ordered_fields)

    def clean(self):
        cleaned = super().clean()

        company = cleaned.get('company')
        contact = cleaned.get('contact')
        available_positions = cleaned.get('available_positions')
        status = cleaned.get('status')

        # The selected contact must belong to the selected company.
        if company and contact and contact.company_id != company.pk:
            self.add_error(
                'contact',
                'The selected contact does not belong to this company.'
            )

        # Never reduce advertised capacity below existing active placements.
        if self.instance.pk and available_positions is not None:
            occupied = self.instance.filled_positions
            if available_positions < occupied:
                self.add_error(
                    'available_positions',
                    f'There are already {occupied} active placements. '
                    'Available positions cannot be set below this number.'
                )

        # An internship with no remaining capacity cannot be reopened.
        if self.instance.pk and status == 'OPEN' and available_positions is not None:
            occupied = self.instance.filled_positions

            if available_positions <= occupied:
                self.add_error(
                    'status',
                    'Available positions must exceed the number of active '
                    'placements before this internship can be OPEN.'
                )

        return cleaned

class CompanyInternshipForm(InternshipForm):
    """
    Internship form for company accounts.

    The company is assigned by the view from the authenticated user's
    company profile. It is never accepted from submitted form data.
    """

    def __init__(self, *args, company, **kwargs):
        self.company = company
        super().__init__(*args, **kwargs)

        # Company ownership is assigned server-side.
        self.fields.pop('company')

        # A company can only select its own contacts.
        self.fields['contact'].queryset = (
            CompanyContact.objects
            .filter(company=company)
            .order_by('person_name')
        )
        self.fields['contact'].empty_label = 'Select your company contact'

        # FILLED is determined by placement capacity, not manually selected.
        self.fields['status'].choices = [
            choice for choice in self.fields['status'].choices
            if choice[0] != 'FILLED'
        ]

    def clean(self):
        cleaned = super().clean()

        contact = cleaned.get('contact')
        if contact and contact.company_id != self.company.pk:
            self.add_error(
                'contact',
                'You can only select a contact belonging to your company.'
            )

        return cleaned


# ---------- RECRUITMENT & PLACEMENT FORMS ----------


class ApplicationStatusTransitionForm(forms.Form):
    status = forms.ModelChoiceField(
        queryset=ApplicationStatus.objects.all().order_by('name'),
        widget=forms.Select(attrs={'class': 'form-select'}),
        label='New Status',
    )
    note = forms.CharField(
        required=False,
        max_length=500,
        widget=forms.Textarea(
            attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Optional review remarks...'}
        ),
        label='Remarks / Note',
    )


class InterviewForm(forms.ModelForm):
    log_status = forms.BooleanField(
        required=False,
        initial=True,
        label='Also set Application status to INTERVIEWED',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    class Meta:
        model = Interview
        fields = [
            'application',
            'interview_round',
            'interview_date',
            'mode',
            'interview_location',
            'interviewer_name',
            'interviewer_email',
            'result',
            'feedback',
        ]
        widgets = {
            'application': forms.Select(attrs={'class': 'form-select'}),
            'interview_round': forms.NumberInput(attrs={'class': 'form-control', 'min': '1'}),
            'interview_date': forms.DateTimeInput(
                attrs={'class': 'form-control', 'type': 'datetime-local'},
                format='%Y-%m-%dT%H:%M',
            ),
            'mode': forms.Select(attrs={'class': 'form-select'}),
            'interview_location': forms.TextInput(
                attrs={'class': 'form-control', 'placeholder': 'Room / meeting link (optional for phone)'}
            ),
            'interviewer_name': forms.TextInput(attrs={'class': 'form-control'}),
            'interviewer_email': forms.EmailInput(attrs={'class': 'form-control'}),
            'result': forms.Select(attrs={'class': 'form-select'}),
            'feedback': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def __init__(self, *args, fixed_application=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fixed_application = fixed_application
        self.fields['interview_date'].input_formats = [
            '%Y-%m-%dT%H:%M',
            '%Y-%m-%d %H:%M:%S',
            '%Y-%m-%d %H:%M',
        ]
        self.fields['application'].queryset = (
            Application.objects.select_related('student', 'internship__company', 'status')
            .order_by('-applied_at')
        )
        if fixed_application is not None:
            self.fields['application'].initial = fixed_application
            self.fields['application'].disabled = True
            if not self.instance.pk and not self.initial.get('interview_round'):
                next_round = (
                    Interview.objects.filter(application=fixed_application).count() + 1
                )
                self.fields['interview_round'].initial = next_round
        elif self.instance.pk:
            self.fields['application'].disabled = True
            self.fields['log_status'].initial = False

    def clean(self):
        cleaned = super().clean()
        app = self.fixed_application or (
            self.instance.application if self.instance.pk else cleaned.get('application')
        )
        cleaned['application'] = app
        rnd = cleaned.get('interview_round')
        if app and not self.instance.pk:
            if app.current_status in ('REJECTED', 'WITHDRAWN'):
                raise forms.ValidationError(
                    'Cannot schedule an interview for a REJECTED or WITHDRAWN application.'
                )
        if app and rnd is not None:
            qs = Interview.objects.filter(application=app, interview_round=rnd)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                self.add_error('interview_round', f'Round {rnd} is already scheduled for this application.')
        return cleaned


class OfferForm(forms.ModelForm):
    class Meta:
        model = Offer
        fields = [
            'application',
            'stipend',
            'offered_duration',
            'joining_date',
            'offer_expiry_date',
        ]
        widgets = {
            'application': forms.Select(attrs={'class': 'form-select'}),
            'stipend': forms.NumberInput(
                attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}
            ),
            'offered_duration': forms.NumberInput(
                attrs={'class': 'form-control', 'min': '1', 'max': '12'}
            ),
            'joining_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'offer_expiry_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),

        }

    def __init__(self, *args, fixed_application=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fixed_application = fixed_application
        qs = Application.objects.select_related('student', 'internship__company', 'status').order_by('-applied_at')
        if not self.instance.pk:
            qs = qs.filter(offer__isnull=True).exclude(status__name__in=['REJECTED', 'WITHDRAWN'])
        self.fields['application'].queryset = qs

        if fixed_application is not None:
            self.fields['application'].initial = fixed_application
            self.fields['application'].disabled = True
            if not self.instance.pk:
                self.fields['stipend'].initial = fixed_application.internship.stipend
                self.fields['offered_duration'].initial = fixed_application.internship.duration_months
                self.fields['joining_date'].initial = fixed_application.internship.start_date
        elif self.instance.pk:
            self.fields['application'].disabled = True

    def clean(self):
        cleaned = super().clean()
        app = self.fixed_application or (
            self.instance.application if self.instance.pk else cleaned.get('application')
        )
        cleaned['application'] = app

        if app and not self.instance.pk:
            if Offer.objects.filter(application=app).exists():
                raise forms.ValidationError('An offer already exists for this application.')
            if app.current_status in ('REJECTED', 'WITHDRAWN'):
                raise forms.ValidationError(
                    'Cannot issue an offer for a REJECTED or WITHDRAWN application.'
                )

        base_date = self.instance.offer_date if self.instance.pk else datetime.date.today()
        expiry = cleaned.get('offer_expiry_date')
        joining = cleaned.get('joining_date')
        if expiry and expiry < base_date:
            self.add_error('offer_expiry_date', 'Offer expiry date cannot be before offer date.')
        if joining and joining < base_date:
            self.add_error('joining_date', 'Joining date cannot be before offer date.')
        return cleaned



class PlacementForm(forms.ModelForm):
    class Meta:
        model = Placement
        fields = ['offer', 'start_date', 'end_date', 'status']
        widgets = {
            'offer': forms.Select(attrs={'class': 'form-select'}),
            'start_date': forms.DateInput(
                attrs={'class': 'form-control', 'type': 'date'}
            ),
            'end_date': forms.DateInput(
                attrs={'class': 'form-control', 'type': 'date'}
            ),
            'status': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, company=None, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance.pk:
            self.fields['offer'].queryset = Offer.objects.filter(
                pk=self.instance.offer_id
            )
            self.fields['offer'].disabled = True
        else:
            offers = (
                Offer.objects.select_related(
                    'application__student',
                    'application__internship__company',
                )
                .filter(
                    status='ACCEPTED',
                    placement__isnull=True,
                )
            )

            if company is not None:
                offers = offers.filter(
                    application__internship__company=company
                )

            self.fields['offer'].queryset = offers.order_by('-offer_date')
            self.fields['offer'].empty_label = 'Select an accepted offer'

    def clean(self):
        cleaned = super().clean()

        offer = (
            self.instance.offer
            if self.instance.pk
            else cleaned.get('offer')
        )
        cleaned['offer'] = offer

        start_date = cleaned.get('start_date')
        end_date = cleaned.get('end_date')
        status = cleaned.get('status')

        if offer:
            if offer.status != 'ACCEPTED':
                self.add_error(
                    'offer',
                    'A placement requires an accepted offer.',
                )

            if not self.instance.pk:
                if Placement.objects.filter(offer=offer).exists():
                    self.add_error(
                        'offer',
                        'A placement already exists for this offer.',
                    )
                elif offer.application.internship.remaining_positions <= 0:
                    self.add_error(
                        'offer',
                        'This internship has no remaining positions.',
                    )

        if start_date and end_date and end_date < start_date:
            self.add_error(
                'end_date',
                'End date cannot be before start date.',
            )

        if status and status != 'UPCOMING' and not start_date:
            self.add_error(
                'start_date',
                'A start date is required for this placement status.',
            )

        if status == 'COMPLETED' and not end_date:
            self.add_error(
                'end_date',
                'An end date is required for completed placements.',
            )

        return cleaned

# ==========================================================
# PUBLIC ORGANIZATION ONBOARDING
# ==========================================================

class CompanyRegistrationForm(forms.ModelForm):
    username = forms.CharField(
        max_length=150,
        label='Login username',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Choose a username',
        }),
    )
    password1 = forms.CharField(
        min_length=8,
        label='Password',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
    )
    password2 = forms.CharField(
        min_length=8,
        label='Confirm password',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
    )

    class Meta:
        model = Company
        fields = [
            'name',
            'industry',
            'company_email',
            'website',
            'location',
            'address',
            'company_size',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'industry': forms.TextInput(attrs={'class': 'form-control'}),
            'company_email': forms.EmailInput(attrs={'class': 'form-control'}),
            'website': forms.URLInput(attrs={'class': 'form-control'}),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
            'address': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
            }),
            'company_size': forms.Select(attrs={'class': 'form-select'}),
        }

    def clean_password1(self):
        password = self.cleaned_data['password1']
        try:
            validate_password(password)
        except forms.ValidationError as error:
            self.add_error('password1', error)
        return password

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('This username is unavailable.')
        return username

    def clean_company_email(self):
        email = self.cleaned_data['company_email'].strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                'An account already uses this email address.'
            )
        return email

    def clean(self):
        cleaned = super().clean()
        if (
            cleaned.get('password1')
            and cleaned.get('password2')
            and cleaned['password1'] != cleaned['password2']
        ):
            self.add_error('password2', 'Passwords do not match.')
        return cleaned


class DepartmentAccessRequestForm(forms.Form):
    department = forms.ModelChoiceField(
        queryset=Department.objects.filter(
            user__isnull=True
        ).order_by('department_name'),
        empty_label='Select your department',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    username = forms.CharField(
        max_length=150,
        label='Login username',
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )

    email = forms.EmailField(
        label='Institutional email',
        widget=forms.EmailInput(attrs={'class': 'form-control'}),
    )

    password1 = forms.CharField(
        min_length=8,
        label='Password',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
    )

    password2 = forms.CharField(
        min_length=8,
        label='Confirm password',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
    )

    def clean_password1(self):
        password = self.cleaned_data['password1']
        try:
            validate_password(password)
        except forms.ValidationError as error:
            self.add_error('password1', error)
        return password

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('This username is unavailable.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                'An account already uses this email address.'
            )
        return email

    def clean(self):
        cleaned = super().clean()

        if (
            cleaned.get('password1')
            and cleaned.get('password2')
            and cleaned['password1'] != cleaned['password2']
        ):
            self.add_error('password2', 'Passwords do not match.')

        department = cleaned.get('department')
        if department and department.user_id is not None:
            self.add_error(
                'department',
                'This department already has a representative account.',
            )

        return cleaned
