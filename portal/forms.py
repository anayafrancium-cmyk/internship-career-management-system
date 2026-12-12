from django import forms
from django.core.validators import FileExtensionValidator

from .models import (
    Department,
    Program,
    Student,
    Company,
    CompanyContact,
    Internship,
)

MAX_RESUME_MB = 5


class ApplicationForm(forms.Form):
    """The form a student fills to apply for an internship."""
    student = forms.ModelChoiceField(
        queryset=Student.objects.all().order_by('roll_no'),
        empty_label='Select your roll number',
    )
    resume_file = forms.FileField(
        required=False,
        validators=[FileExtensionValidator(['pdf'])],
        label='Upload your resume as PDF (optional - your latest saved resume is used if you skip this)',
    )
    cover_letter = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 4}),
        required=False,
        label='Short cover letter (optional)',
    )

    def clean_resume_file(self):
        f = self.cleaned_data.get('resume_file')
        if f and f.size > MAX_RESUME_MB * 1024 * 1024:
            raise forms.ValidationError(f'Resume must be under {MAX_RESUME_MB} MB.')
        return f




# ---------- ACADEMIC MANAGEMENT FORMS ----------


class DepartmentForm(forms.ModelForm):

    class Meta:
        model = Department
        fields = [
            'department_name',
            'department_code'
        ]

        widgets = {
            'department_name': forms.TextInput(
                attrs={'class': 'form-control'}
            ),
            'department_code': forms.TextInput(
                attrs={'class': 'form-control'}
            ),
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
            'duration_years'
        ]

        widgets = {
            'program_name': forms.TextInput(
                attrs={'class': 'form-control'}
            ),
            'program_code': forms.TextInput(
                attrs={'class': 'form-control'}
            ),
            'degree_level': forms.Select(
                attrs={'class': 'form-select'}
            ),
            'duration_years': forms.NumberInput(
                attrs={
                    'class': 'form-control',
                    'step': '0.5',
                    'min': '1',
                    'max': '7'
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['department'].label_from_instance = (
            lambda obj: obj.department_code
        )


# ---------- COMPANY MANAGEMENT FORMS ----------

class CompanyForm(forms.ModelForm):

    class Meta:
        model = Company
        fields = [
            'name',
            'industry',
            'website',
            'address',
        ]

        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'industry': forms.TextInput(attrs={'class': 'form-control'}),
            'website': forms.URLInput(attrs={'class': 'form-control'}),
            'address': forms.Textarea(
                attrs={'class': 'form-control', 'rows': 3}
            ),
        }


class CompanyContactForm(forms.ModelForm):

    class Meta:
        model = CompanyContact
        fields = [
            'person_name',
            'email',
            'phone',
        ]

        widgets = {
            'person_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
        }



# ---------- INTERNSHIP MANAGEMENT FORMS ----------

class InternshipForm(forms.ModelForm):

    class Meta:
        model = Internship
        fields = [
            'company',
            'title',
            'description',
            'location',
            'stipend',
            'deadline',
            'status',
        ]

        widgets = {
            'company': forms.Select(
                attrs={'class': 'form-select'}
            ),
            'title': forms.TextInput(
                attrs={'class': 'form-control'}
            ),
            'description': forms.Textarea(
                attrs={'class': 'form-control', 'rows': 4}
            ),
            'location': forms.TextInput(
                attrs={'class': 'form-control'}
            ),
            'stipend': forms.NumberInput(
                attrs={
                    'class': 'form-control',
                    'step': '0.01',
                    'min': '0',
                }
            ),
            'deadline': forms.DateInput(
                attrs={
                    'class': 'form-control',
                    'type': 'date',
                }
            ),
            'status': forms.Select(
                attrs={'class': 'form-select'}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['company'].queryset = (
            Company.objects.all().order_by('name')
        )
        self.fields['company'].empty_label = 'Select a company'
