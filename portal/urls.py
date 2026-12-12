from django.urls import path
from . import views

urlpatterns = [
    # Existing routes
    path('', views.home, name='home'),
    path('internships/', views.internship_list, name='internship_list'),
    path('internships/<int:internship_id>/', views.internship_detail, name='internship_detail'),
    path('internships/<int:internship_id>/apply/', views.apply, name='apply'),
    path('applied/', views.application_success, name='application_success'),

    # Department management
    path('admin/departments/', views.department_list, name='department_list'),
    path('admin/departments/add/', views.department_create, name='department_create'),
    path('admin/departments/<int:department_id>/edit/', views.department_edit, name='department_edit'),
    path('admin/departments/<int:department_id>/delete/', views.department_delete, name='department_delete'),

    # Program management
    path('admin/programs/', views.program_list, name='program_list'),
    path('admin/programs/add/', views.program_create, name='program_create'),
    path('admin/programs/<int:program_id>/edit/', views.program_edit, name='program_edit'),
    path('admin/programs/<int:program_id>/delete/', views.program_delete, name='program_delete'),

    # Company Management
    path('admin/companies/', views.company_list, name='company_list'),
    path('admin/companies/add/', views.company_create, name='company_create'),
    path('admin/companies/<int:company_id>/edit/', views.company_edit, name='company_edit'),


    # Internship management
    path(
        'admin/internships/',
        views.internship_management_list,
        name='internship_management_list'
    ),
    path(
        'admin/internships/add/',
        views.internship_create,
        name='internship_create'
    ),

    path(
        'admin/internships/<int:internship_id>/edit/',
        views.internship_edit,
        name='internship_edit'
    ),
    path('internships/', views.internship_list, name='internship_list'),
    
]
