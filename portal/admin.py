"""Django Admin configuration for ICMS models."""
from django.contrib import admin
from .models import (
    Application,
    ApplicationStatus,
    ApplicationStatusHistory,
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


class StatusHistoryInline(admin.TabularInline):
    model = ApplicationStatusHistory
    extra = 1


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('roll_no', 'full_name', 'email', 'current_semester', 'cgpa', 'program', 'user')
    list_filter = ('program', 'current_semester')
    search_fields = ('roll_no', 'first_name', 'last_name', 'name', 'email')


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ('name', 'industry', 'company_email', 'location', 'company_size', 'user')
    list_filter = ('industry', 'company_size')
    search_fields = ('name', 'company_email', 'location')

@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('department_code', 'department_name', 'user')
    search_fields = ('department_code', 'department_name')

@admin.register(CompanyContact)
class CompanyContactAdmin(admin.ModelAdmin):
    list_display = ('person_name', 'designation', 'company', 'email', 'phone')
    list_filter = ('company',)
    search_fields = ('person_name', 'email', 'company__name')


@admin.register(Internship)
class InternshipAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'company',
        'work_mode',
        'internship_type',
        'stipend',
        'available_positions',
        'minimum_cgpa',
        'deadline',
        'status',
    )
    list_filter = ('status', 'work_mode', 'internship_type', 'company')
    search_fields = ('title', 'company__name', 'location')


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ('student', 'internship', 'status', 'applied_at', 'last_updated')
    list_filter = ('status', 'internship__company')
    search_fields = ('student__roll_no', 'student__name', 'internship__title')
    inlines = [StatusHistoryInline]


@admin.register(Interview)
class InterviewAdmin(admin.ModelAdmin):
    list_display = ('application', 'interview_round', 'interview_date', 'mode', 'interviewer_name', 'result')
    list_filter = ('mode', 'result')


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = ('application', 'stipend', 'offered_duration', 'offer_date', 'offer_expiry_date', 'status')
    list_filter = ('status',)


@admin.register(Placement)
class PlacementAdmin(admin.ModelAdmin):
    list_display = ('offer', 'start_date', 'end_date', 'status')
    list_filter = ('status',)


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ('program_code', 'program_name', 'department', 'degree_level', 'duration_years')
    list_filter = ('degree_level', 'department')

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'department':
            kwargs['queryset'] = Department.objects.all().order_by('department_code')
            field = super().formfield_for_foreignkey(db_field, request, **kwargs)
            field.label_from_instance = lambda obj: obj.department_code
            return field
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


for model in (
    Skill,
    StudentSkill,
    InternshipSkill,
    Resume,
    ApplicationStatus,
    ApplicationStatusHistory,
):
    admin.site.register(model)
