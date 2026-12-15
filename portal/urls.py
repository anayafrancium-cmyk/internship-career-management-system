
from django.urls import path
from django.contrib.auth.views import LoginView, LogoutView

from . import views
from .forms import PortalLoginForm


urlpatterns = [
    path('', views.home, name='home'),

    # Authentication
    path(
        'login/',
        LoginView.as_view(
            template_name='portal/login.html',
            authentication_form=PortalLoginForm,
            redirect_authenticated_user=True,
        ),
        name='login',
    ),
    path('logout/', LogoutView.as_view(), name='logout'),

    # Student onboarding
    path('register/student/', views.student_account_claim, name='student_account_claim'),

    # Organization onboarding
    path(
        'register/company/',
        views.company_register,
        name='company_register',
    ),
    path(
        'request/department-access/',
        views.department_access_request,
        name='department_access_request',
    ),
    path(
        'organization/status/',
        views.organization_status,
        name='organization_status',
    ),

    # Public internship pages
    path('internships/', views.internship_list, name='internship_list'),
    path('internships/<int:internship_id>/', views.internship_detail, name='internship_detail'),
    path('internships/<int:internship_id>/apply/', views.apply, name='apply'),
    path('applied/', views.application_success, name='application_success'),

    # Superuser SQL console
    path('manage/query-runner/', views.sql_query_runner, name='sql_query_runner'),

    # Department management
    path('manage/departments/', views.department_list, name='department_list'),
    path('manage/departments/add/', views.department_create, name='department_create'),
    path('manage/departments/<int:department_id>/edit/', views.department_edit, name='department_edit'),
    path('manage/departments/<int:department_id>/delete/', views.department_delete, name='department_delete'),

    # Program management
    path('manage/programs/', views.program_list, name='program_list'),
    path('manage/programs/add/', views.program_create, name='program_create'),
    path('manage/programs/<int:program_id>/edit/', views.program_edit, name='program_edit'),
    path('manage/programs/<int:program_id>/delete/', views.program_delete, name='program_delete'),

    path(
        'manage/organizations/<str:organization_type>/<int:organization_id>/verification/',
        views.organization_verification_update,
        name='organization_verification_update',
    ),

    # Company management
    path('manage/companies/', views.company_list, name='company_list'),
    path('manage/companies/add/', views.company_create, name='company_create'),
    path('manage/companies/<int:company_id>/edit/', views.company_edit, name='company_edit'),
    path('manage/companies/<int:company_id>/delete/', views.company_delete, name='company_delete'),
    path('manage/companies/<int:company_id>/contacts/', views.company_contacts, name='company_contacts'),
    path('manage/companies/<int:company_id>/contacts/add/', views.company_contact_create, name='company_contact_create'),
    path('manage/company-contacts/<int:contact_id>/edit/', views.company_contact_edit, name='company_contact_edit'),
    path('manage/company-contacts/<int:contact_id>/delete/', views.company_contact_delete, name='company_contact_delete'),

    # Internship management
    path('manage/internships/', views.internship_management_list, name='internship_management_list'),
    path('manage/internships/add/', views.internship_create, name='internship_create'),
    path('manage/internships/<int:internship_id>/edit/', views.internship_edit, name='internship_edit'),


    # Department representative portal
    path('department/', views.department_dashboard, name='department_dashboard'),
    path(
        'department/programs/',
        views.department_program_list,
        name='department_program_list',
    ),
    path(
        'department/programs/add/',
        views.department_program_create,
        name='department_program_create',
    ),
    path(
        'department/programs/<int:program_id>/edit/',
        views.department_program_edit,
        name='department_program_edit',
    ),
    path(
        'department/programs/<int:program_id>/delete/',
        views.department_program_delete,
        name='department_program_delete',
    ),
    path(
        'department/students/',
        views.department_student_list,
        name='department_student_list',
    ),
    path(
        'department/students/add/',
        views.department_student_create,
        name='department_student_create',
    ),
    path(
        'department/students/<int:student_id>/edit/',
        views.department_student_edit,
        name='department_student_edit',
    ),
    path(
        'department/students/<int:student_id>/delete/',
        views.department_student_delete,
        name='department_student_delete',
    ),
    path(
        'department/applications/',
        views.department_application_list,
        name='department_application_list',
    ),


        # Company portal
    path('company/', views.company_dashboard, name='company_dashboard'),
    path(
        'company/internships/',
        views.company_internship_list,
        name='company_internship_list',
    ),
    path(
        'company/internships/add/',
        views.company_internship_create,
        name='company_internship_create',
    ),
    path(
        'company/internships/<int:internship_id>/edit/',
        views.company_internship_edit,
        name='company_internship_edit',
    ),
    path(
        'company/internships/<int:internship_id>/applicants/',
        views.company_applicants,
        name='company_applicants',
    ),
    path(
        'company/applications/<int:application_id>/resume/',
        views.company_resume_download,
        name='company_resume_download',
    ),
    path(
        'company/contacts/',
        views.company_contact_list,
        name='company_contact_list',
    ),
    path(
        'company/contacts/add/',
        views.company_portal_contact_create,
        name='company_portal_contact_create',
    ),
    path(
        'company/contacts/<int:contact_id>/edit/',
        views.company_portal_contact_edit,
        name='company_portal_contact_edit',
    ),
    path(
        'company/contacts/<int:contact_id>/delete/',
        views.company_portal_contact_delete,
        name='company_portal_contact_delete',
        ),
    
    path(
        'company/applications/<int:application_id>/status/',
        views.company_application_status_update,
        name='company_application_status_update',
        ),
    
    path(
        'company/applications/<int:application_id>/interview/',
        views.company_interview_create,
        name='company_interview_create',
    ),
    path(
        'company/applications/<int:application_id>/offer/',
        views.company_offer_create,
        name='company_offer_create',
    ),
    path(
        'company/placements/',
        views.company_placement_list,
        name='company_placement_list',
    ),
    path(
        'company/placements/add/',
        views.company_placement_create,
        name='company_placement_create',
    ),
    path(
        'company/placements/<int:placement_id>/status/',
        views.company_placement_status_update,
        name='company_placement_status_update',
    ),

    # Student portal
    path('dashboard/', views.student_dashboard, name='student_dashboard'),
    path('offers/<int:offer_id>/respond/', views.student_offer_response, name='student_offer_response'),

        path('student/profile/', views.student_profile, name='student_profile'),

    path('student/skills/', views.student_skill_list, name='student_skill_list'),
    path('student/skills/add/', views.student_skill_create, name='student_skill_create'),
    path(
        'student/skills/<int:skill_id>/edit/',
        views.student_skill_edit,
        name='student_skill_edit',
    ),
    path(
        'student/skills/<int:skill_id>/delete/',
        views.student_skill_delete,
        name='student_skill_delete',
    ),

    path('student/resumes/', views.student_resume_list, name='student_resume_list'),
    path(
        'student/resumes/<int:resume_id>/download/',
        views.student_resume_download,
        name='student_resume_download',
    ),
    path(
        'student/resumes/<int:resume_id>/delete/',
        views.student_resume_delete,
        name='student_resume_delete',
    ),
]
