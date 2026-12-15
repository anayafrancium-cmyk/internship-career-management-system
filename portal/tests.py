
import datetime
import shutil
import tempfile
from decimal import Decimal
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from portal.permissions import get_user_role

from django.utils import timezone

from .models import Placement
from .services import (
    create_placement_for_offer,
    update_placement_status,
)

from .models import (
    Application,
    ApplicationStatusHistory,
    Company,
    CompanyContact,
    Department,
    Internship,
    InternshipSkill,
    Program,
    Resume,
    Skill,
    Student,
    StudentSkill,
    ApplicationStatus,
    Interview,
    Offer,
)
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError


User = get_user_model()
TODAY = datetime.date.today()


# ==========================================================
# TEST FACTORIES
# ==========================================================

def make_company(name='Acme'):
    unique_suffix = uuid4().hex[:10]

    return Company.objects.create(
        name=f'{name} {unique_suffix}',
        industry='IT',
        company_email=f'hr-{unique_suffix}@example.com',
        location='Lahore',
        verification_status='APPROVED',
    )


def make_contact(company):
    contact, _ = CompanyContact.objects.get_or_create(
        company=company,
        email=f'hr{company.pk}@example.com',
        defaults={
            'person_name': 'Sara Malik',
            'designation': 'HR Manager',
            'phone': '03001234567',
        },
    )
    return contact


def make_internship(
    days=10,
    status='OPEN',
    title='Dev Intern',
    company=None,
):
    if company is None:
        company = make_company()

    contact = make_contact(company)
    deadline = TODAY + datetime.timedelta(days=days)

    return Internship.objects.create(
        company=company,
        contact=contact,
        title=title,
        description='Hands-on engineering work',
        internship_type='FULL_TIME',
        location='Lahore',
        work_mode='ONSITE',
        stipend=Decimal('1000'),
        duration_months=3,
        available_positions=2,
        minimum_cgpa=Decimal('2.00'),
        deadline=deadline,
        start_date=deadline + datetime.timedelta(days=7),
        status=status,
    )


def make_student(roll_no='R1', email='student@example.com'):
    department = Department.objects.create(
        department_name=f'Computer Science {roll_no}',
        department_code=f'CS{roll_no}',
    )

    program = Program.objects.create(
        department=department,
        program_name=f'BS Computer Science {roll_no}',
        program_code=f'BSCS{roll_no}',
        degree_level='BACHELORS',
        duration_years=Decimal('4.0'),
    )

    user = User.objects.create_user(
        username=roll_no,
        password='password123',
    )

    student = Student.objects.create(
        user=user,
        name='Ali Khan',
        first_name='Ali',
        last_name='Khan',
        roll_no=roll_no,
        email=email,
        cgpa=Decimal('3.50'),
        program=program,
    )

    return student, user


def make_resume(student, title='CV'):
    return Resume.objects.create(
        student=student,
        title=title,
        file='resumes/test_cv.pdf',
    )


def first_valid_choice(model, field_name):
    """
    Return the first non-empty choice for a model field.
    Useful for required choice fields whose available values
    may change as the project evolves.
    """
    field = model._meta.get_field(field_name)

    for value, label in field.flatchoices:
        if value not in ('', None):
            return value

    return ''


def internship_form_data(
    company,
    contact,
    title,
    deadline,
    start_date,
    stipend='25000.00',
):
    """
    Build the common valid POST data for InternshipForm.
    """
    return {
        'company': company.pk,
        'contact': contact.pk,
        'title': title,
        'description': 'Django APIs and backend development',
        'internship_type': 'FULL_TIME',
        'location': 'Lahore',
        'work_mode': 'ONSITE',
        'stipend': stipend,
        'duration_months': '3',
        'available_positions': '2',
        'minimum_cgpa': '2.00',
        'deadline': deadline.isoformat(),
        'start_date': start_date.isoformat(),
        'status': 'OPEN',
    }


# ==========================================================
# APPLICATION TESTS
# ==========================================================

class ApplyTests(TestCase):

    def setUp(self):
        self.student, self.user = make_student()
        self.internship = make_internship()
        self.resume = make_resume(self.student)

        self.url = reverse('apply', args=[self.internship.pk])

        self.client.force_login(self.user)

    def post(self, **extra):
        data = {
            'existing_resume': self.resume.pk,
            'cover_letter': 'I am interested in this internship.',
        }
        data.update(extra)

        return self.client.post(self.url, data)

    def test_successful_application_creates_history(self):
        response = self.post()

        self.assertRedirects(
            response,
            reverse('application_success'),
        )

        application = Application.objects.get()

        self.assertEqual(application.student, self.student)
        self.assertEqual(application.internship, self.internship)
        self.assertEqual(application.resume, self.resume)
        self.assertEqual(application.status.name, 'SUBMITTED')

        history = ApplicationStatusHistory.objects.get(
            application=application
        )

        self.assertEqual(history.status.name, 'SUBMITTED')

    def test_anonymous_user_cannot_apply(self):
        self.client.logout()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Application.objects.count(), 0)

    def test_student_must_have_linked_profile(self):
        unlinked_user = User.objects.create_user(
            username='unlinked',
            password='password123',
        )

        self.client.force_login(unlinked_user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

        self.assertEqual(Application.objects.count(), 0)

    def test_duplicate_application_is_rejected(self):
        first_response = self.post()

        self.assertRedirects(
            first_response,
            reverse('application_success'),
        )

        second_response = self.post()

        # The apply view catches ValidationError and renders
        # the application form instead of redirecting.
        self.assertEqual(second_response.status_code, 200)

        # A duplicate must never create a second application.
        self.assertEqual(Application.objects.count(), 1)

    def test_closed_internship_rejects_application(self):
        self.internship.status = 'CLOSED'
        self.internship.save()

        response = self.post()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Application.objects.count(), 0)

    def test_expired_internship_rejects_application(self):
        self.internship.deadline = TODAY - datetime.timedelta(days=1)
        self.internship.save()

        response = self.post()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Application.objects.count(), 0)

    def test_non_pdf_resume_is_rejected(self):
        uploaded_file = SimpleUploadedFile(
            'malicious.html',
            b'<script></script>',
            content_type='text/html',
        )

        response = self.client.post(
            self.url,
            {
                'resume_file': uploaded_file,
                'cover_letter': 'Test application',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Application.objects.count(), 0)

    def test_valid_pdf_resume_is_saved_and_attached(self):
        temp_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp_media, True)

        with override_settings(MEDIA_ROOT=temp_media):
            uploaded_file = SimpleUploadedFile(
                'cv.pdf',
                b'%PDF-1.4\n%test\n',
                content_type='application/pdf',
            )

            response = self.client.post(
                self.url,
                {
                    'resume_file': uploaded_file,
                    'cover_letter': 'Test application',
                },
            )

            self.assertRedirects(
                response,
                reverse('application_success'),
            )

            application = Application.objects.get()

            self.assertIsNotNone(application.resume)
            self.assertTrue(
                application.resume.file.name.endswith('cv.pdf')
            )

    def test_success_page_without_session_redirects(self):
        response = self.client.get(reverse('application_success'))

        self.assertRedirects(
            response,
            reverse('internship_list'),
        )


# ==========================================================
# PUBLIC INTERNSHIP LISTING TESTS
# ==========================================================

class ListTests(TestCase):

    def test_expired_and_closed_internships_are_hidden(self):
        make_internship(title='Visible')
        make_internship(days=-1, title='Expired')
        make_internship(status='CLOSED', title='Closed')

        response = self.client.get(reverse('internship_list'))

        self.assertEqual(response.status_code, 200)

        titles = [
            internship.title
            for internship in response.context['internships']
        ]

        self.assertEqual(titles, ['Visible'])

    def test_home_and_internship_detail_render(self):
        internship = make_internship()

        skill = Skill.objects.create(
            name='Python',
            skill_category='TECHNICAL',
        )

        InternshipSkill.objects.create(
            internship=internship,
            skill=skill,
            importance_level='HIGH',
            is_mandatory='Y',
        )

        home_response = self.client.get(reverse('home'))

        self.assertEqual(home_response.status_code, 200)

        detail_response = self.client.get(
            reverse('internship_detail', args=[internship.pk])
        )

        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, 'Python')
        self.assertContains(detail_response, 'Mandatory')


# ==========================================================
# STAFF MANAGEMENT TESTS
# ==========================================================

class StaffManagementTests(TestCase):

    def setUp(self):
        self.staff = User.objects.create_user(
            username='staff1',
            password='password123',
            is_staff=True,
        )

        self.client.force_login(self.staff)

        self.department = Department.objects.create(
            department_name='Software Engineering',
            department_code='SE',
        )

        self.company = make_company('TechNest')
        self.contact = make_contact(self.company)

        self.skill = Skill.objects.create(
            name='Django',
            skill_category='TECHNICAL',
        )

    def test_staff_views_require_staff_login(self):
        protected_urls = [
            reverse('department_list'),
            reverse('program_list'),
            reverse('company_list'),
            reverse('company_contacts', args=[self.company.pk]),
            reverse('internship_management_list'),
        ]

        self.client.logout()

        for url in protected_urls:
            response = self.client.get(url)

            self.assertEqual(
                response.status_code,
                302,
                f'Anonymous user should be redirected from {url}',
            )

        non_staff = User.objects.create_user(
            username='student1',
            password='password123',
            is_staff=False,
        )

        self.client.force_login(non_staff)

        for url in protected_urls:
            response = self.client.get(url)

            self.assertEqual(
                response.status_code,
                403,
                f'Non-staff user should be forbidden from {url}',
            )

    def test_program_form_has_no_debug_output(self):
        response = self.client.get(reverse('program_create'))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'DEBUG:')

    def test_company_contact_crud(self):
        list_url = reverse(
            'company_contacts',
            args=[self.company.pk],
        )

        create_url = reverse(
            'company_contact_create',
            args=[self.company.pk],
        )

        response = self.client.get(create_url)

        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            create_url,
            {
                'person_name': 'Sara Malik',
                'designation': 'HR Manager',
                'email': 'sara@technest.com',
                'phone': '03001234567',
            },
        )

        self.assertRedirects(response, list_url)

        contact = CompanyContact.objects.get(
            company=self.company,
            email='sara@technest.com',
        )

        edit_url = reverse(
            'company_contact_edit',
            args=[contact.pk],
        )

        self.assertEqual(
            self.client.get(edit_url).status_code,
            200,
        )

        response = self.client.post(
            edit_url,
            {
                'person_name': 'Sara Khan',
                'designation': 'HR Manager',
                'email': 'sara@technest.com',
                'phone': '03007654321',
            },
        )

        self.assertRedirects(response, list_url)

        contact.refresh_from_db()

        self.assertEqual(contact.person_name, 'Sara Khan')

        self.assertContains(
            self.client.get(list_url),
            'Sara Khan',
        )

        delete_url = reverse(
            'company_contact_delete',
            args=[contact.pk],
        )

        response = self.client.post(delete_url)

        self.assertRedirects(response, list_url)

        self.assertFalse(
            CompanyContact.objects.filter(pk=contact.pk).exists()
        )

    def test_company_contact_cannot_be_deleted_when_used_by_internship(self):
        internship = make_internship(company=self.company)

        response = self.client.post(
            reverse(
                'company_contact_delete',
                args=[internship.contact_id],
            )
        )

        self.assertRedirects(
            response,
            reverse('company_contacts', args=[self.company.pk]),
        )

        self.assertTrue(
            CompanyContact.objects.filter(
                pk=internship.contact_id
            ).exists()
        )

    def test_department_program_and_company_crud(self):
        response = self.client.get(reverse('department_list'))

        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            reverse('department_create'),
            {
                'department_name': 'Data Science',
                'department_code': 'DS',
            },
        )

        self.assertRedirects(
            response,
            reverse('department_list'),
        )

        data_science = Department.objects.get(
            department_code='DS'
        )

        response = self.client.post(
            reverse('program_create'),
            {
                'department': data_science.pk,
                'program_name': 'BS Data Science',
                'program_code': 'BSDS',
                'degree_level': 'BACHELORS',
                'duration_years': '4.0',
            },
        )

        self.assertRedirects(
            response,
            reverse('program_list'),
        )

        self.client.post(
            reverse('department_delete', args=[data_science.pk])
        )

        self.assertTrue(
            Department.objects.filter(pk=data_science.pk).exists()
        )

        company_data = {
            'name': 'FinEdge',
            'industry': 'Fintech',
            'company_email': 'contact@finedge.example.com',
            'website': 'https://finedge.example.com',
            'location': 'Lahore',
            'address': 'Lahore',
        }

        # Supply a valid company-size choice if the model requires it.
        company_size = first_valid_choice(Company, 'company_size')

        if company_size:
            company_data['company_size'] = company_size

        response = self.client.post(
            reverse('company_create'),
            company_data,
        )

        self.assertEqual(
            response.status_code,
            302,
            f'Company form errors: '
            f'{response.context["form"].errors if response.context and "form" in response.context else "No form context"}',
        )

        self.assertRedirects(
            response,
            reverse('company_list'),
        )

        finedge = Company.objects.get(name='FinEdge')

        make_internship(
            company=finedge,
            title='Fintech Intern',
        )

        self.client.post(
            reverse('company_delete', args=[finedge.pk])
        )

        self.assertTrue(
            Company.objects.filter(pk=finedge.pk).exists()
        )

        empty_company = make_company('EmptyCo')

        self.client.post(
            reverse('company_delete', args=[empty_company.pk])
        )

        self.assertFalse(
            Company.objects.filter(pk=empty_company.pk).exists()
        )

    def test_internship_create_and_edit_with_skills(self):
        create_url = reverse('internship_create')

        self.assertEqual(
            self.client.get(create_url).status_code,
            200,
        )

        deadline = TODAY + datetime.timedelta(days=15)
        start_date = deadline + datetime.timedelta(days=7)

        create_data = internship_form_data(
            company=self.company,
            contact=self.contact,
            title='Backend Intern',
            deadline=deadline,
            start_date=start_date,
        )

        create_data.update({
            f'skill_{self.skill.pk}': 'on',
            f'importance_{self.skill.pk}': 'HIGH',
            f'mandatory_{self.skill.pk}': 'Y',
        })

        response = self.client.post(
            create_url,
            create_data,
        )

        self.assertEqual(
            response.status_code,
            302,
            f'Internship creation form errors: '
            f'{response.context["form"].errors if response.context and "form" in response.context else "No form context"}',
        )

        self.assertRedirects(
            response,
            reverse('internship_management_list'),
        )

        internship = Internship.objects.get(
            title='Backend Intern'
        )

        skill_link = InternshipSkill.objects.get(
            internship=internship,
            skill=self.skill,
        )

        self.assertEqual(skill_link.importance_level, 'HIGH')
        self.assertEqual(skill_link.is_mandatory, 'Y')

        edit_url = reverse(
            'internship_edit',
            args=[internship.pk],
        )

        self.assertEqual(
            self.client.get(edit_url).status_code,
            200,
        )

        updated_deadline = TODAY + datetime.timedelta(days=20)
        updated_start_date = updated_deadline + datetime.timedelta(days=7)

        edit_data = internship_form_data(
            company=self.company,
            contact=self.contact,
            title='Backend Intern Updated',
            deadline=updated_deadline,
            start_date=updated_start_date,
            stipend='30000.00',
        )

        # The skill checkbox is intentionally omitted to remove the skill.
        # Its accompanying choice fields are still required by the form.
        edit_data.update({
            f'importance_{self.skill.pk}': 'MEDIUM',
            f'mandatory_{self.skill.pk}': 'N',
        })

        response = self.client.post(
            edit_url,
            edit_data,
        )

        self.assertEqual(
            response.status_code,
            302,
            f'Internship edit form errors: '
            f'{response.context["form"].errors if response.context and "form" in response.context else "No form context"}',
        )

        self.assertRedirects(
            response,
            reverse('internship_management_list'),
        )

        internship.refresh_from_db()

        self.assertEqual(
            internship.title,
            'Backend Intern Updated',
        )

        self.assertFalse(
            InternshipSkill.objects.filter(
                internship=internship
            ).exists()
        )




class AuthenticationAndStudentSecurityTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username='authstudent',
            password='StrongTestPassword123',
        )

    def test_login_with_valid_credentials(self):
        response = self.client.post(
            reverse('login'),
            {
                'username': 'authstudent',
                'password': 'StrongTestPassword123',
            },
        )

        self.assertRedirects(response, reverse('home'))
        self.assertTrue(
            self.client.session.get('_auth_user_id')
        )

    def test_login_rejects_invalid_password(self):
        response = self.client.post(
            reverse('login'),
            {
                'username': 'authstudent',
                'password': 'wrong-password',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            self.client.session.get('_auth_user_id')
        )

    def test_logout_requires_post(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse('logout'))

        self.assertRedirects(response, reverse('home'))
        self.assertFalse(
            self.client.session.get('_auth_user_id')
        )

    def test_student_dashboard_requires_login(self):
        response = self.client.get(reverse('student_dashboard'))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('student_dashboard')}",
        )

    def test_linked_student_can_access_dashboard(self):
        student, user = make_student(
            roll_no='AUTH001',
            email='auth001@example.com',
        )

        self.client.force_login(user)

        response = self.client.get(reverse('student_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['student'].pk, student.pk)

    def test_username_match_does_not_grant_student_access(self):
        student, user = make_student(
            roll_no='AUTH002',
            email='auth002@example.com',
        )

        # Simulate an existing account whose profile link is absent.
        student.user = None
        student.save(update_fields=['user'])

        self.client.force_login(user)

        response = self.client.get(reverse('student_dashboard'))

        self.assertEqual(response.status_code, 403)


# TEST CASE
class UserRoleResolutionTests(TestCase):

    def test_unlinked_staff_user_is_system_admin(self):
        user = User.objects.create_user(
            username='admin_role_test',
            password='password123',
            is_staff=True,
        )
        self.assertEqual(get_user_role(user), 'system_admin')

    def test_superuser_is_system_admin(self):
        user = User.objects.create_superuser(
            username='superadmin_role_test',
            password='password123',
            email='superadmin@example.com',
        )
        self.assertEqual(get_user_role(user), 'system_admin')

    def test_unlinked_regular_user_is_unassigned(self):
        user = User.objects.create_user(
            username='unassigned_role_test',
            password='password123',
        )
        self.assertEqual(get_user_role(user), 'unassigned')

    def test_anonymous_user_has_anonymous_role(self):
        self.assertEqual(get_user_role(AnonymousUser()), 'anonymous')

    def test_company_user_resolves_to_company_role(self):
        user = User.objects.create_user(
            username='company_role_test',
            password='password123',
        )

        Company.objects.create(
            name='Role Test Company',
            industry='Technology',
            company_email='roles@company.com',
            location='Lahore',
            user=user,
            verification_status='APPROVED',
        )

        self.assertEqual(get_user_role(user), 'company')

    def test_department_user_resolves_to_department_role(self):
        user = User.objects.create_user(
            username='department_role_test',
            password='password123',
        )

        Department.objects.create(
            department_name='Role Test Department',
            department_code='RTD',
            user=user,
            verification_status='APPROVED',
        )

        self.assertEqual(get_user_role(user), 'department')

    def test_user_with_multiple_profiles_is_conflicted(self):
        user = User.objects.create_user(
            username='conflicted_role_test',
            password='password123',
        )

        Company.objects.create(
            name='Conflicted Test Company',
            industry='Technology',
            company_email='conflict@company.com',
            location='Lahore',
            user=user,
            verification_status='APPROVED',
        )

        Department.objects.create(
            department_name='Conflicted Test Department',
            department_code='CTD',
            user=user,
            verification_status='APPROVED',
        )

        self.assertEqual(get_user_role(user), 'conflicted')

    def test_staff_user_with_company_profile_is_conflicted(self):
        user = User.objects.create_user(
            username='staff_company_test',
            password='password123',
            is_staff=True,
        )

        Company.objects.create(
            name='Staff Company',
            industry='Technology',
            company_email='staff@company.com',
            location='Lahore',
            user=user,
            verification_status='APPROVED',
        )

        self.assertEqual(get_user_role(user), 'conflicted')


# ==========================================================
# COMPANY PORTAL SECURITY TESTS
# ==========================================================

class CompanyPortalTests(TestCase):

    def setUp(self):
        self.company_user = User.objects.create_user(
            username='company_user',
            password='password123',
        )

        self.company = make_company('Company A')
        self.company.user = self.company_user
        self.company.save(update_fields=['user'])

        self.own_contact = make_contact(self.company)
        self.own_internship = make_internship(
            company=self.company,
            title='Company A Internship',
        )

        self.other_company = make_company('Company B')
        self.other_contact = make_contact(self.other_company)
        self.other_internship = make_internship(
            company=self.other_company,
            title='Company B Internship',
        )

        self.client.force_login(self.company_user)

    def test_company_can_access_own_portal_pages(self):
        urls = [
            reverse('company_dashboard'),
            reverse('company_internship_list'),
            reverse('company_internship_create'),
            reverse('company_internship_edit', args=[self.own_internship.pk]),
            reverse('company_contact_list'),
            reverse('company_portal_contact_create'),
            reverse(
                'company_portal_contact_edit',
                args=[self.own_contact.pk],
            ),
            reverse(
                'company_applicants',
                args=[self.own_internship.pk],
            ),
        ]

        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)

    def test_company_cannot_access_another_company_internship(self):
        urls = [
            reverse(
                'company_internship_edit',
                args=[self.other_internship.pk],
            ),
            reverse(
                'company_applicants',
                args=[self.other_internship.pk],
            ),
        ]

        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 404)

    def test_company_cannot_access_another_company_contact(self):
        response = self.client.get(
            reverse(
                'company_portal_contact_edit',
                args=[self.other_contact.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_company_cannot_delete_another_company_contact(self):
        response = self.client.post(
            reverse(
                'company_portal_contact_delete',
                args=[self.other_contact.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

        self.assertTrue(
            CompanyContact.objects.filter(
                pk=self.other_contact.pk
            ).exists()
        )

    def test_unassigned_user_cannot_access_company_portal(self):
        self.client.logout()

        unassigned_user = User.objects.create_user(
            username='unassigned_company_test',
            password='password123',
        )

        self.client.force_login(unassigned_user)

        response = self.client.get(reverse('company_dashboard'))

        self.assertEqual(response.status_code, 403)

    def test_staff_user_cannot_access_company_portal(self):
        self.client.logout()

        staff_user = User.objects.create_user(
            username='staff_company_portal_test',
            password='password123',
            is_staff=True,
        )

        self.client.force_login(staff_user)

        response = self.client.get(reverse('company_dashboard'))

        self.assertEqual(response.status_code, 403)

    def test_anonymous_user_is_redirected_from_company_portal(self):
        self.client.logout()

        response = self.client.get(reverse('company_dashboard'))

        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response.url)

    def test_company_cannot_create_internship_with_foreign_contact(self):
        data = {
            'contact': self.other_contact.pk,
            'title': 'Unauthorized Internship',
            'description': 'Attempt to use another company contact.',
            'internship_type': 'FULL_TIME',
            'work_mode': 'ONSITE',
            'location': 'Lahore',
            'stipend': '1000',
            'duration_months': 3,
            'available_positions': 2,
            'minimum_cgpa': '2.00',
            'deadline': (TODAY + datetime.timedelta(days=20)).isoformat(),
            'start_date': (TODAY + datetime.timedelta(days=30)).isoformat(),
            'status': 'OPEN',
        }

        response = self.client.post(
            reverse('company_internship_create'),
            data,
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            Internship.objects.filter(
                title='Unauthorized Internship',
                company=self.company,
            ).exists()
        )

    def make_application(self, company=None, roll_no='RECRUITMENT_TEST'):
        """Create an application for recruitment workflow tests."""
        student, user = make_student(
            roll_no=roll_no,
            email=f'{roll_no.lower()}@example.com',
        )
        resume = make_resume(student)

        if company is None:
            internship = self.own_internship
        else:
            internship = make_internship(
                company=company,
                title=f'{roll_no} Internship',
            )

        submitted, _ = ApplicationStatus.objects.get_or_create(
            name='SUBMITTED'
        )

        application = Application.objects.create(
            student=student,
            internship=internship,
            resume=resume,
            status=submitted,
            cover_letter='Recruitment workflow test.',
        )

        return application, student, user
    def make_accepted_offer(self, application):
        return Offer.objects.create(
            application=application,
            stipend=Decimal('25000.00'),
            offered_duration=3,
            joining_date=TODAY + datetime.timedelta(days=30),
            offer_expiry_date=TODAY + datetime.timedelta(days=14),
            status='ACCEPTED',
            responded_at=timezone.now(),
        )


    def test_company_can_create_placement_from_accepted_offer(self):
        application, student, user = self.make_application(
            roll_no='PLACEMENT_CREATE'
        )
        offer = self.make_accepted_offer(application)

        placement = create_placement_for_offer(offer=offer)

        self.assertEqual(placement.offer_id, offer.id)
        self.assertEqual(placement.status, 'UPCOMING')
        self.assertIsNone(placement.start_date)
        self.assertTrue(
            Placement.objects.filter(offer=offer).exists()
        )

    def test_placement_lifecycle_allows_valid_transitions(self):
        application, student, user = self.make_application(
            roll_no='PLACEMENT_LIFECYCLE'
        )
        offer = self.make_accepted_offer(application)
        placement = create_placement_for_offer(offer=offer)

        placement = update_placement_status(
            placement=placement,
            new_status='ONGOING',
            start_date=TODAY,
        )

        self.assertEqual(placement.status, 'ONGOING')
        self.assertEqual(placement.start_date, TODAY)

        placement = update_placement_status(
            placement=placement,
            new_status='COMPLETED',
            end_date=TODAY + datetime.timedelta(days=30),
        )

        self.assertEqual(placement.status, 'COMPLETED')
        self.assertEqual(
            placement.end_date,
            TODAY + datetime.timedelta(days=30),
        )

    def test_terminated_placement_cannot_be_reactivated(self):
        application, student, user = self.make_application(
            roll_no='PLACEMENT_TERMINATED'
        )
        offer = self.make_accepted_offer(application)
        placement = create_placement_for_offer(offer=offer)

        placement = update_placement_status(
            placement=placement,
            new_status='ONGOING',
            start_date=TODAY,
        )
        placement = update_placement_status(
            placement=placement,
            new_status='TERMINATED',
        )

        with self.assertRaises(ValidationError):
            update_placement_status(
                placement=placement,
                new_status='ONGOING',
            )

    def test_terminating_placement_releases_capacity(self):
        application1, student1, user1 = self.make_application(
            roll_no='PLACEMENT_CAPACITY_1'
        )
        application2, student2, user2 = self.make_application(
            roll_no='PLACEMENT_CAPACITY_2'
        )

        offer1 = self.make_accepted_offer(application1)
        offer2 = self.make_accepted_offer(application2)

        placement1 = create_placement_for_offer(offer=offer1)
        create_placement_for_offer(offer=offer2)

        internship = placement1.offer.application.internship
        internship.refresh_from_db()
        self.assertEqual(internship.status, 'FILLED')

        update_placement_status(
            placement=placement1,
            new_status='ONGOING',
            start_date=TODAY,
        )
        update_placement_status(
            placement=placement1,
            new_status='TERMINATED',
        )

        internship.refresh_from_db()
        self.assertEqual(internship.status, 'OPEN')
        self.assertEqual(internship.remaining_positions, 1)

    def test_company_placement_list_excludes_other_companies(self):
        own_application, student1, user1 = self.make_application(
            roll_no='PLACEMENT_OWN'
        )
        own_offer = self.make_accepted_offer(own_application)
        own_placement = create_placement_for_offer(offer=own_offer)

        foreign_application, student2, user2 = self.make_application(
            company=self.other_company,
            roll_no='PLACEMENT_FOREIGN',
        )
        foreign_offer = self.make_accepted_offer(foreign_application)
        foreign_placement = create_placement_for_offer(
            offer=foreign_offer
        )

        response = self.client.get(
            reverse('company_placement_list')
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            own_placement.offer.application.internship.title,
        )
        self.assertNotContains(
            response,
            foreign_placement.offer.application.internship.title,
        )


    def test_company_can_download_own_applicant_resume(self):
        from django.core.files.base import ContentFile

        application, student, student_user = self.make_application(
            roll_no='RESUME_DOWNLOAD_TEST',
        )
        application.resume.file.save(
            'candidate.pdf',
            ContentFile(b'%PDF-1.4 test resume content'),
            save=True,
        )
        self.addCleanup(application.resume.file.delete, save=False)

        response = self.client.get(
            reverse('company_resume_download', args=[application.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('attachment;', response['Content-Disposition'])
        self.assertEqual(
            b''.join(response.streaming_content),
            b'%PDF-1.4 test resume content',
        )

    def test_company_cannot_download_foreign_applicant_resume(self):
        application, student, student_user = self.make_application(
            company=self.other_company,
            roll_no='FOREIGN_RESUME_TEST',
        )

        response = self.client.get(
            reverse('company_resume_download', args=[application.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_company_can_update_own_application_status(self):
        application, student, student_user = self.make_application()

        under_review, _ = ApplicationStatus.objects.get_or_create(
            name='UNDER_REVIEW'
        )

        response = self.client.post(
            reverse(
                'company_application_status_update',
                args=[application.pk],
            ),
            {
                'status': under_review.pk,
                'note': 'Profile reviewed.',
            },
        )

        self.assertRedirects(
            response,
            reverse('company_applicants', args=[self.own_internship.pk]),
        )

        application.refresh_from_db()
        self.assertEqual(application.status.name, 'UNDER_REVIEW')

        self.assertTrue(
            ApplicationStatusHistory.objects.filter(
                application=application,
                status=under_review,
                note='Profile reviewed.',
            ).exists()
        )

    def test_company_cannot_update_foreign_application(self):
        application, student, student_user = self.make_application(
            company=self.other_company,
            roll_no='FOREIGN_APPLICATION',
        )

        under_review, _ = ApplicationStatus.objects.get_or_create(
            name='UNDER_REVIEW'
        )

        response = self.client.post(
            reverse(
                'company_application_status_update',
                args=[application.pk],
            ),
            {
                'status': under_review.pk,
                'note': 'Unauthorized update.',
            },
        )

        self.assertEqual(response.status_code, 404)

        application.refresh_from_db()
        self.assertEqual(application.status.name, 'SUBMITTED')

    def test_company_can_schedule_interview_for_own_application(self):
        application, student, student_user = self.make_application(
            roll_no='INTERVIEW_TEST',
        )

        interview_date = (
            TODAY + datetime.timedelta(days=5)
        ).strftime('%Y-%m-%d') + 'T10:00'

        response = self.client.post(
            reverse(
                'company_interview_create',
                args=[application.pk],
            ),
            {
                'interview_round': '1',
                'interview_date': interview_date,
                'mode': 'ONLINE',
                'interview_location': 'Online meeting',
                'interviewer_name': 'HR Manager',
                'interviewer_email': 'hr@example.com',
                'result': 'PENDING',
                'feedback': '',
                'log_status': 'on',
            },
        )

        self.assertRedirects(
            response,
            reverse('company_applicants', args=[self.own_internship.pk]),
        )

        self.assertTrue(
            Interview.objects.filter(
                application=application,
                interview_round=1,
                mode='ONLINE',
            ).exists()
        )

        application.refresh_from_db()
        self.assertEqual(application.status.name, 'INTERVIEWED')

    def test_company_can_issue_offer_for_own_application(self):
        application, student, student_user = self.make_application(
            roll_no='OFFER_TEST',
        )

        response = self.client.post(
            reverse(
                'company_offer_create',
                args=[application.pk],
            ),
            {
                'stipend': '25000.00',
                'offered_duration': '3',
                'joining_date': (
                    TODAY + datetime.timedelta(days=30)
                ).isoformat(),
                'offer_expiry_date': (
                    TODAY + datetime.timedelta(days=14)
                ).isoformat(),
            },
        )

        self.assertRedirects(
            response,
            reverse('company_applicants', args=[self.own_internship.pk]),
        )

        offer = Offer.objects.get(application=application)
        self.assertEqual(offer.status, 'PENDING')
        self.assertEqual(offer.stipend, Decimal('25000.00'))

        application.refresh_from_db()
        self.assertEqual(application.status.name, 'OFFERED')

    def test_student_can_accept_own_offer(self):
        application, student, student_user = self.make_application(
            roll_no='STUDENT_ACCEPT_TEST',
        )

        offer = Offer.objects.create(
            application=application,
            stipend=Decimal('25000.00'),
            offered_duration=3,
            joining_date=TODAY + datetime.timedelta(days=30),
            offer_expiry_date=TODAY + datetime.timedelta(days=14),
        )

        self.client.logout()
        self.client.force_login(student_user)

        response = self.client.post(
            reverse('student_offer_response', args=[offer.pk]),
            {'decision': 'ACCEPTED'},
        )

        self.assertEqual(response.status_code, 302)

        offer.refresh_from_db()
        application.refresh_from_db()

        self.assertEqual(offer.status, 'ACCEPTED')
        self.assertEqual(application.status.name, 'ACCEPTED')

    def test_complete_recruitment_lifecycle_from_application_to_placement(self):
        # 1. Student submits an application using their own saved resume.
        student, student_user = make_student(
            roll_no='FULL_LIFECYCLE_2026',
            email='full_lifecycle_2026@example.com',
        )
        resume = make_resume(student, title='Lifecycle CV')

        self.client.logout()
        self.client.force_login(student_user)

        response = self.client.post(
            reverse('apply', args=[self.own_internship.pk]),
            {
                'existing_resume': resume.pk,
                'cover_letter': 'I am interested in this engineering internship.',
            },
        )

        self.assertRedirects(response, reverse('application_success'))

        application = Application.objects.get(
            student=student,
            internship=self.own_internship,
        )
        self.assertEqual(application.status.name, 'SUBMITTED')

        # 2. Company reviews the application.
        self.client.logout()
        self.client.force_login(self.company_user)

        under_review, _ = ApplicationStatus.objects.get_or_create(
            name='UNDER_REVIEW'
        )

        response = self.client.post(
            reverse(
                'company_application_status_update',
                args=[application.pk],
            ),
            {
                'status': under_review.pk,
                'note': 'Application reviewed by the recruitment team.',
            },
        )

        self.assertRedirects(
            response,
            reverse('company_applicants', args=[self.own_internship.pk]),
        )

        application.refresh_from_db()
        self.assertEqual(application.status.name, 'UNDER_REVIEW')

        # 3. Company schedules an interview.
        interview_date = (
            TODAY + datetime.timedelta(days=5)
        ).strftime('%Y-%m-%d') + 'T10:00'

        response = self.client.post(
            reverse('company_interview_create', args=[application.pk]),
            {
                'interview_round': '1',
                'interview_date': interview_date,
                'mode': 'ONLINE',
                'interview_location': 'Online meeting',
                'interviewer_name': 'HR Manager',
                'interviewer_email': 'hr@example.com',
                'result': 'PENDING',
                'feedback': '',
                'log_status': 'on',
            },
        )

        self.assertRedirects(
            response,
            reverse('company_applicants', args=[self.own_internship.pk]),
        )
        self.assertTrue(
            Interview.objects.filter(
                application=application,
                interview_round=1,
            ).exists()
        )

        application.refresh_from_db()
        self.assertEqual(application.status.name, 'INTERVIEWED')

        # 4. Company issues an offer.
        response = self.client.post(
            reverse('company_offer_create', args=[application.pk]),
            {
                'stipend': '25000.00',
                'offered_duration': '3',
                'joining_date': (
                    TODAY + datetime.timedelta(days=30)
                ).isoformat(),
                'offer_expiry_date': (
                    TODAY + datetime.timedelta(days=14)
                ).isoformat(),
            },
        )

        self.assertRedirects(
            response,
            reverse('company_applicants', args=[self.own_internship.pk]),
        )

        offer = Offer.objects.get(application=application)
        self.assertEqual(offer.status, 'PENDING')

        application.refresh_from_db()
        self.assertEqual(application.status.name, 'OFFERED')

        # 5. Student accepts their own offer.
        self.client.logout()
        self.client.force_login(student_user)

        response = self.client.post(
            reverse('student_offer_response', args=[offer.pk]),
            {'decision': 'ACCEPTED'},
        )

        self.assertEqual(response.status_code, 302)

        offer.refresh_from_db()
        application.refresh_from_db()

        self.assertEqual(offer.status, 'ACCEPTED')
        self.assertEqual(application.status.name, 'ACCEPTED')

        # 6. Company creates the placement from the accepted offer.
        self.client.logout()
        self.client.force_login(self.company_user)

        response = self.client.post(
            reverse('company_placement_create'),
            {
                'offer': offer.pk,
                'start_date': '',
                'end_date': '',
                'status': 'UPCOMING',
            },
        )

        self.assertRedirects(
            response,
            reverse('company_placement_list'),
        )

        placement = Placement.objects.get(offer=offer)
        self.assertEqual(placement.status, 'UPCOMING')
        self.assertIsNone(placement.start_date)
        self.assertIsNone(placement.end_date)

        # 7. Confirm the complete workflow produced a history trail.
        history = list(
            ApplicationStatusHistory.objects.filter(
                application=application
            ).values_list('status__name', flat=True)
        )

        self.assertEqual(
            history,
            ['SUBMITTED', 'UNDER_REVIEW', 'INTERVIEWED', 'OFFERED', 'ACCEPTED'],
        )
    def test_company_cannot_access_foreign_recruitment_actions(self):
        application, student, student_user = self.make_application(
            company=self.other_company,
            roll_no='FOREIGN_RECRUITMENT',
        )

        urls = [
            reverse('company_interview_create', args=[application.pk]),
            reverse('company_offer_create', args=[application.pk]),
        ]

        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 404)



# ==========================================================
# DEPARTMENT PORTAL SECURITY AND WORKFLOW TESTS
# ==========================================================

class DepartmentPortalTests(TestCase):

    def setUp(self):
        # Department representative
        self.department_user = User.objects.create_user(
            username='cs_department',
            password='password123',
        )

        self.department = Department.objects.create(
            user=self.department_user,
            department_name='Computer Science',
            department_code='CS',
            verification_status='APPROVED',
        )

        # Another department, used to test isolation
        self.other_department_user = User.objects.create_user(
            username='se_department',
            password='password123',
        )

        self.other_department = Department.objects.create(
            user=self.other_department_user,
            department_name='Software Engineering',
            department_code='SE',
            verification_status='APPROVED',
        )

        self.program = Program.objects.create(
            department=self.department,
            program_name='BS Computer Science',
            program_code='BSCS',
            degree_level='BACHELORS',
            duration_years=Decimal('4.0'),
        )

        self.other_program = Program.objects.create(
            department=self.other_department,
            program_name='BS Software Engineering',
            program_code='BSSE',
            degree_level='BACHELORS',
            duration_years=Decimal('4.0'),
        )

        self.student_user = User.objects.create_user(
            username='cs_student',
            password='password123',
        )

        self.student = Student.objects.create(
            user=self.student_user,
            name='Ali Khan',
            first_name='Ali',
            last_name='Khan',
            roll_no='CS2026001',
            email='ali.cs@example.com',
            program=self.program,
            current_semester=3,
            cgpa=Decimal('3.50'),
            enrollment_year=2025,
            graduation_year=2029,
        )

        self.other_student = Student.objects.create(
            name='Sara Ahmed',
            first_name='Sara',
            last_name='Ahmed',
            roll_no='SE2026001',
            email='sara.se@example.com',
            program=self.other_program,
            current_semester=2,
            cgpa=Decimal('3.70'),
            enrollment_year=2025,
            graduation_year=2029,
        )

        self.client.force_login(self.department_user)

    def test_department_dashboard_shows_own_department(self):
        response = self.client.get(
            reverse('department_dashboard')
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context['department'],
            self.department,
        )
        self.assertEqual(response.context['program_count'], 1)
        self.assertEqual(response.context['student_count'], 1)
        self.assertEqual(response.context['application_count'], 0)
        self.assertEqual(response.context['placement_count'], 0)
        self.assertEqual(response.context['active_student_count'], 0)
        self.assertEqual(response.context['internship_count'], 0)
        self.assertEqual(response.context['interview_count'], 0)
        self.assertEqual(response.context['offer_count'], 0)
        self.assertEqual(response.context['employers_engaged_count'], 0)
        self.assertEqual(response.context['student_engagement_rate'], 0)
        self.assertEqual(response.context['placement_rate'], 0)
        self.assertEqual(response.context['status_breakdown'], [])
        self.assertEqual(response.context['top_employers'], [])

    def test_program_list_only_shows_own_programs(self):
        response = self.client.get(
            reverse('department_program_list')
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'BSCS')
        self.assertNotContains(response, 'BSSE')

    def test_student_list_only_shows_own_students(self):
        response = self.client.get(
            reverse('department_student_list')
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'CS2026001')
        self.assertNotContains(response, 'SE2026001')

    def test_department_cannot_edit_another_departments_program(self):
        response = self.client.get(
            reverse(
                'department_program_edit',
                args=[self.other_program.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_department_cannot_delete_another_departments_program(self):
        response = self.client.post(
            reverse(
                'department_program_delete',
                args=[self.other_program.pk],
            )
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            Program.objects.filter(pk=self.other_program.pk).exists()
        )

    def test_department_cannot_edit_another_departments_student(self):
        response = self.client.get(
            reverse(
                'department_student_edit',
                args=[self.other_student.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_department_cannot_delete_another_departments_student(self):
        response = self.client.post(
            reverse(
                'department_student_delete',
                args=[self.other_student.pk],
            )
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            Student.objects.filter(pk=self.other_student.pk).exists()
        )

    def test_program_creation_rejects_forged_department_id(self):
        response = self.client.post(
            reverse('department_program_create'),
            {
                'department': self.other_department.pk,
                'program_name': 'Forged Program',
                'program_code': 'FORGED',
                'degree_level': 'BACHELORS',
                'duration_years': '4.0',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            Program.objects.filter(program_code='FORGED').exists()
        )

    def test_student_creation_rejects_foreign_program_id(self):
        response = self.client.post(
            reverse('department_student_create'),
            {
                'roll_no': 'FORGED001',
                'first_name': 'Forged',
                'last_name': 'Student',
                'email': 'forged@example.com',
                'phone': '03001234567',
                'program': self.other_program.pk,
                'current_semester': 1,
                'cgpa': '3.00',
                'enrollment_year': 2026,
                'graduation_year': 2030,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            Student.objects.filter(roll_no='FORGED001').exists()
        )

    def test_student_edit_preserves_existing_login_account(self):
        original_user_id = self.student.user_id

        response = self.client.post(
            reverse(
                'department_student_edit',
                args=[self.student.pk],
            ),
            {
                'roll_no': self.student.roll_no,
                'first_name': 'Ali Updated',
                'last_name': 'Khan',
                'email': self.student.email,
                'phone': '03001234567',
                'program': self.program.pk,
                'current_semester': 4,
                'cgpa': '3.60',
                'enrollment_year': 2025,
                'graduation_year': 2029,
            },
        )

        self.assertRedirects(
            response,
            reverse('department_student_list'),
        )

        self.student.refresh_from_db()

        self.assertEqual(self.student.user_id, original_user_id)
        self.assertEqual(self.student.first_name, 'Ali Updated')

    def test_student_form_does_not_expose_user_field(self):
        response = self.client.get(
            reverse(
                'department_student_edit',
                args=[self.student.pk],
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('user', response.context['form'].fields)

    def test_program_delete_requires_post(self):
        response = self.client.get(
            reverse(
                'department_program_delete',
                args=[self.program.pk],
            )
        )

        self.assertEqual(response.status_code, 405)
        self.assertTrue(
            Program.objects.filter(pk=self.program.pk).exists()
        )

    def test_student_delete_requires_post(self):
        response = self.client.get(
            reverse(
                'department_student_delete',
                args=[self.student.pk],
            )
        )

        self.assertEqual(response.status_code, 405)
        self.assertTrue(
            Student.objects.filter(pk=self.student.pk).exists()
        )

    def test_student_role_cannot_access_department_portal(self):
        self.client.force_login(self.student_user)

        response = self.client.get(
            reverse('department_dashboard')
        )

        self.assertEqual(response.status_code, 403)

    def test_anonymous_user_is_redirected_from_department_portal(self):
        self.client.logout()

        response = self.client.get(
            reverse('department_dashboard')
        )

        self.assertEqual(response.status_code, 302)

    def test_internship_discovery_remains_platform_wide(self):
        first_internship = make_internship(
            title='Computer Science Opportunity'
        )
        second_internship = make_internship(
            title='Software Engineering Opportunity'
        )

        response = self.client.get(
            reverse('internship_list')
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, first_internship.title)
        self.assertContains(response, second_internship.title)




# ==========================================================
# STUDENT SELF-SERVICE PORTAL TESTS
# ==========================================================

class StudentSelfServiceTests(TestCase):

    def setUp(self):
        self.student, self.user = make_student(
            roll_no='SELF001',
            email='self001@example.com',
        )

        self.other_student, self.other_user = make_student(
            roll_no='SELF002',
            email='self002@example.com',
        )

        self.client.force_login(self.user)

        self.skill = Skill.objects.create(
            name='Python',
            skill_category=first_valid_choice(Skill, 'skill_category'),
        )

    def test_student_can_view_own_profile(self):
        response = self.client.get(reverse('student_profile'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['student'].pk, self.student.pk)

    def test_student_can_update_phone_only(self):
        response = self.client.post(
            reverse('student_profile'),
            {'phone': '03001234567'},
        )

        self.assertRedirects(response, reverse('student_profile'))

        self.student.refresh_from_db()
        self.assertEqual(self.student.phone, '03001234567')

    def test_profile_form_does_not_allow_academic_identity_changes(self):
        response = self.client.post(
            reverse('student_profile'),
            {
                'phone': '03001234567',
                'name': 'Changed Name',
                'roll_no': 'HACKED001',
                'email': 'changed@example.com',
                'cgpa': '4.00',
            },
        )

        self.student.refresh_from_db()

        self.assertEqual(self.student.name, 'Ali Khan')
        self.assertEqual(self.student.roll_no, 'SELF001')
        self.assertEqual(self.student.email, 'self001@example.com')

    def test_student_can_view_own_skills(self):
        StudentSkill.objects.create(
            student=self.student,
            skill=self.skill,
            proficiency=first_valid_choice(
                StudentSkill, 'proficiency'
            ),
            years_experience=Decimal('1.0'),
        )

        response = self.client.get(reverse('student_skill_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Python')

    def test_student_can_add_skill(self):
        new_skill = Skill.objects.create(
            name='Django',
            skill_category=first_valid_choice(
                Skill, 'skill_category'
            ),
        )

        response = self.client.post(
            reverse('student_skill_create'),
            {
                'skill': new_skill.pk,
                'proficiency': first_valid_choice(
                    StudentSkill, 'proficiency'
                ),
                'years_experience': '1.5',
            },
        )

        self.assertRedirects(response, reverse('student_skill_list'))
        self.assertTrue(
            StudentSkill.objects.filter(
                student=self.student,
                skill=new_skill,
            ).exists()
        )

    def test_student_cannot_add_duplicate_skill(self):
        StudentSkill.objects.create(
            student=self.student,
            skill=self.skill,
            proficiency=first_valid_choice(
                StudentSkill, 'proficiency'
            ),
            years_experience=Decimal('1.0'),
        )

        response = self.client.post(
            reverse('student_skill_create'),
            {
                'skill': self.skill.pk,
                'proficiency': first_valid_choice(
                    StudentSkill, 'proficiency'
                ),
                'years_experience': '2.0',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            StudentSkill.objects.filter(
                student=self.student,
                skill=self.skill,
            ).count(),
            1,
        )

    def test_student_can_edit_own_skill(self):
        student_skill = StudentSkill.objects.create(
            student=self.student,
            skill=self.skill,
            proficiency=first_valid_choice(
                StudentSkill, 'proficiency'
            ),
            years_experience=Decimal('1.0'),
        )

        response = self.client.post(
            reverse(
                'student_skill_edit',
                args=[student_skill.pk],
            ),
            {
                'skill': self.skill.pk,
                'proficiency': first_valid_choice(
                    StudentSkill, 'proficiency'
                ),
                'years_experience': '3.0',
            },
        )

        self.assertRedirects(response, reverse('student_skill_list'))

        student_skill.refresh_from_db()
        self.assertEqual(
            student_skill.years_experience,
            Decimal('3.0'),
        )

    def test_student_cannot_edit_another_students_skill(self):
        other_skill = Skill.objects.create(
            name='Java',
            skill_category=first_valid_choice(
                Skill, 'skill_category'
            ),
        )

        other_student_skill = StudentSkill.objects.create(
            student=self.other_student,
            skill=other_skill,
            proficiency=first_valid_choice(
                StudentSkill, 'proficiency'
            ),
            years_experience=Decimal('1.0'),
        )

        response = self.client.get(
            reverse(
                'student_skill_edit',
                args=[other_student_skill.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_student_can_delete_own_skill(self):
        student_skill = StudentSkill.objects.create(
            student=self.student,
            skill=self.skill,
            proficiency=first_valid_choice(
                StudentSkill, 'proficiency'
            ),
            years_experience=Decimal('1.0'),
        )

        response = self.client.post(
            reverse(
                'student_skill_delete',
                args=[student_skill.pk],
            )
        )

        self.assertRedirects(response, reverse('student_skill_list'))
        self.assertFalse(
            StudentSkill.objects.filter(pk=student_skill.pk).exists()
        )

    def test_skill_delete_rejects_get(self):
        student_skill = StudentSkill.objects.create(
            student=self.student,
            skill=self.skill,
            proficiency=first_valid_choice(
                StudentSkill, 'proficiency'
            ),
            years_experience=Decimal('1.0'),
        )

        response = self.client.get(
            reverse(
                'student_skill_delete',
                args=[student_skill.pk],
            )
        )

        self.assertEqual(response.status_code, 405)
        self.assertTrue(
            StudentSkill.objects.filter(pk=student_skill.pk).exists()
        )

    def test_student_can_view_own_resumes(self):
        resume = make_resume(self.student)

        response = self.client.get(reverse('student_resume_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, resume.title)

    def test_student_can_upload_valid_pdf(self):
        pdf = SimpleUploadedFile(
            'anaya_cv.pdf',
            b'%PDF-1.4\nTest PDF content',
            content_type='application/pdf',
        )

        response = self.client.post(
            reverse('student_resume_list'),
            {
                'title': 'Backend CV',
                'file': pdf,
            },
        )

        self.assertRedirects(response, reverse('student_resume_list'))

        self.assertTrue(
            Resume.objects.filter(
                student=self.student,
                title='Backend CV',
            ).exists()
        )

    def test_student_cannot_upload_fake_pdf(self):
        fake_pdf = SimpleUploadedFile(
            'fake.pdf',
            b'This is not a PDF',
            content_type='application/pdf',
        )

        response = self.client.post(
            reverse('student_resume_list'),
            {
                'title': 'Fake CV',
                'file': fake_pdf,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            Resume.objects.filter(
                student=self.student,
                title='Fake CV',
            ).exists()
        )

    def test_student_cannot_upload_duplicate_resume_title(self):
        make_resume(self.student, title='Backend CV')

        pdf = SimpleUploadedFile(
            'backend.pdf',
            b'%PDF-1.4\nTest PDF content',
            content_type='application/pdf',
        )

        response = self.client.post(
            reverse('student_resume_list'),
            {
                'title': 'Backend CV',
                'file': pdf,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            Resume.objects.filter(
                student=self.student,
                title__iexact='Backend CV',
            ).count(),
            1,
        )

    def test_student_cannot_download_another_students_resume(self):
        other_resume = make_resume(
            self.other_student,
            title='Private CV',
        )

        response = self.client.get(
            reverse(
                'student_resume_download',
                args=[other_resume.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_student_cannot_delete_another_students_resume(self):
        other_resume = make_resume(
            self.other_student,
            title='Private CV',
        )

        response = self.client.post(
            reverse(
                'student_resume_delete',
                args=[other_resume.pk],
            )
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            Resume.objects.filter(pk=other_resume.pk).exists()
        )

    def test_student_resume_delete_rejects_get(self):
        resume = make_resume(self.student)

        response = self.client.get(
            reverse(
                'student_resume_delete',
                args=[resume.pk],
            )
        )

        self.assertEqual(response.status_code, 405)
        self.assertTrue(
            Resume.objects.filter(pk=resume.pk).exists()
        )

    def test_unlinked_user_cannot_access_student_self_service(self):
        self.student.user = None
        self.student.save(update_fields=['user'])

        urls = [
            reverse('student_profile'),
            reverse('student_skill_list'),
            reverse('student_skill_create'),
            reverse('student_resume_list'),
        ]

        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 403)

# ==========================================================
# ORGANIZATION VERIFICATION TESTS
# ==========================================================

class OrganizationVerificationTests(TestCase):

    def setUp(self):
        self.admin = User.objects.create_user(
            username='verification_admin',
            password='password123',
            is_staff=True,
        )
        self.client.force_login(self.admin)

        self.company = make_company('Verification Company')
        self.company.verification_status = 'PENDING'
        self.company.save(update_fields=['verification_status'])

        self.department = Department.objects.create(
            department_name='Verification Department',
            department_code='VD',
            verification_status='PENDING',
        )

    def test_admin_can_approve_company(self):
        response = self.client.post(
            reverse(
                'organization_verification_update',
                args=['company', self.company.pk],
            ),
            {'decision': 'APPROVED'},
        )

        self.assertRedirects(response, reverse('company_list'))
        self.company.refresh_from_db()
        self.assertEqual(self.company.verification_status, 'APPROVED')

    def test_admin_can_reject_company(self):
        response = self.client.post(
            reverse(
                'organization_verification_update',
                args=['company', self.company.pk],
            ),
            {'decision': 'REJECTED'},
        )

        self.assertRedirects(response, reverse('company_list'))
        self.company.refresh_from_db()
        self.assertEqual(self.company.verification_status, 'REJECTED')

    def test_admin_can_approve_department(self):
        response = self.client.post(
            reverse(
                'organization_verification_update',
                args=['department', self.department.pk],
            ),
            {'decision': 'APPROVED'},
        )

        self.assertRedirects(response, reverse('department_list'))
        self.department.refresh_from_db()
        self.assertEqual(self.department.verification_status, 'APPROVED')

    def test_admin_can_reject_department(self):
        response = self.client.post(
            reverse(
                'organization_verification_update',
                args=['department', self.department.pk],
            ),
            {'decision': 'REJECTED'},
        )

        self.assertRedirects(response, reverse('department_list'))
        self.department.refresh_from_db()
        self.assertEqual(self.department.verification_status, 'REJECTED')

    def test_invalid_decision_does_not_change_status(self):
        response = self.client.post(
            reverse(
                'organization_verification_update',
                args=['company', self.company.pk],
            ),
            {'decision': 'SOMETHING_ELSE'},
        )

        self.assertRedirects(response, reverse('company_list'))
        self.company.refresh_from_db()
        self.assertEqual(self.company.verification_status, 'PENDING')

    def test_regular_user_cannot_approve_organization(self):
        self.client.logout()
        user = User.objects.create_user(
            username='ordinary_verification_user',
            password='password123',
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse(
                'organization_verification_update',
                args=['company', self.company.pk],
            ),
            {'decision': 'APPROVED'},
        )

        self.assertEqual(response.status_code, 403)
        self.company.refresh_from_db()
        self.assertEqual(self.company.verification_status, 'PENDING')

    def test_get_request_cannot_change_verification(self):
        response = self.client.get(
            reverse(
                'organization_verification_update',
                args=['company', self.company.pk],
            )
        )

        self.assertEqual(response.status_code, 405)
        self.company.refresh_from_db()
        self.assertEqual(self.company.verification_status, 'PENDING')

    def test_admin_lists_display_verification_status(self):
        company_response = self.client.get(reverse('company_list'))
        department_response = self.client.get(reverse('department_list'))

        self.assertEqual(company_response.status_code, 200)
        self.assertEqual(department_response.status_code, 200)

        self.assertContains(company_response, 'Pending')
        self.assertContains(department_response, 'Pending')

# ==========================================================
# ORGANIZATION ONBOARDING
# ==========================================================

class OrganizationOnboardingTests(TestCase):

    def company_payload(self, **overrides):
        payload = {
            'name': 'New Technology Company',
            'industry': 'Software',
            'company_email': 'onboarding-company@example.com',
            'website': 'https://example.com',
            'location': 'Lahore',
            'address': 'Main Boulevard, Lahore',
            'company_size': first_valid_choice(Company, 'company_size'),
            'username': 'new_company_user',
            'password1': 'Strong-Company-Password-2026!',
            'password2': 'Strong-Company-Password-2026!',
        }
        payload.update(overrides)
        return payload

    def department_payload(self, department, **overrides):
        payload = {
            'department': str(department.pk),
            'username': 'new_department_user',
            'email': 'department-rep@example.edu',
            'password1': 'Strong-Department-Password-2026!',
            'password2': 'Strong-Department-Password-2026!',
        }
        payload.update(overrides)
        return payload

    def make_unassigned_department(self):
        return Department.objects.create(
            department_name='Computer Science Onboarding',
            department_code='CS-ONB',
            verification_status='APPROVED',
        )

    def test_company_registration_creates_pending_company_and_user(self):
        response = self.client.post(
            reverse('company_register'),
            self.company_payload(),
        )

        self.assertRedirects(response, reverse('login'))

        user = User.objects.get(username='new_company_user')
        company = Company.objects.get(
            company_email='onboarding-company@example.com'
        )

        self.assertEqual(company.user, user)
        self.assertEqual(user.email, company.company_email)
        self.assertEqual(company.verification_status, 'PENDING')
        self.assertTrue(user.check_password(
            'Strong-Company-Password-2026!'
        ))

    def test_company_registration_rejects_duplicate_username(self):
        User.objects.create_user(
            username='new_company_user',
            password='Existing-Password-2026!',
        )

        response = self.client.post(
            reverse('company_register'),
            self.company_payload(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            Company.objects.filter(
                company_email='onboarding-company@example.com'
            ).exists()
        )

    def test_company_registration_rejects_duplicate_account_email(self):
        User.objects.create_user(
            username='existing_email_user',
            email='onboarding-company@example.com',
            password='Existing-Password-2026!',
        )

        response = self.client.post(
            reverse('company_register'),
            self.company_payload(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            Company.objects.filter(
                name='New Technology Company'
            ).exists()
        )

    def test_company_registration_rejects_password_mismatch(self):
        response = self.client.post(
            reverse('company_register'),
            self.company_payload(password2='Different-Password-2026!'),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            User.objects.filter(username='new_company_user').exists()
        )

    def test_department_request_links_user_to_existing_department(self):
        department = self.make_unassigned_department()

        response = self.client.post(
            reverse('department_access_request'),
            self.department_payload(department),
        )

        self.assertRedirects(response, reverse('login'))

        department.refresh_from_db()
        user = User.objects.get(username='new_department_user')

        self.assertEqual(department.user, user)
        self.assertEqual(
            department.verification_status,
            'PENDING',
        )
        self.assertEqual(user.email, 'department-rep@example.edu')

    def test_assigned_department_cannot_be_claimed(self):
        existing_user = User.objects.create_user(
            username='existing_department_rep',
            password='Existing-Password-2026!',
        )
        department = Department.objects.create(
            user=existing_user,
            department_name='Already Assigned Department',
            department_code='ASG-01',
            verification_status='APPROVED',
        )

        response = self.client.post(
            reverse('department_access_request'),
            self.department_payload(department),
        )

        self.assertEqual(response.status_code, 200)
        department.refresh_from_db()

        self.assertEqual(department.user, existing_user)
        self.assertFalse(
            User.objects.filter(username='new_department_user').exists()
        )

    def test_department_request_rejects_duplicate_username(self):
        department = self.make_unassigned_department()
        User.objects.create_user(
            username='new_department_user',
            password='Existing-Password-2026!',
        )

        response = self.client.post(
            reverse('department_access_request'),
            self.department_payload(department),
        )

        self.assertEqual(response.status_code, 200)
        department.refresh_from_db()
        self.assertIsNone(department.user_id)

    def test_department_request_rejects_duplicate_email(self):
        department = self.make_unassigned_department()
        User.objects.create_user(
            username='existing_department_email',
            email='department-rep@example.edu',
            password='Existing-Password-2026!',
        )

        response = self.client.post(
            reverse('department_access_request'),
            self.department_payload(department),
        )

        self.assertEqual(response.status_code, 200)
        department.refresh_from_db()
        self.assertIsNone(department.user_id)

    def test_pending_and_rejected_companies_cannot_access_dashboard(self):
        for status in ('PENDING', 'REJECTED'):
            with self.subTest(status=status):
                user = User.objects.create_user(
                    username=f'company_{status.lower()}',
                    password='Strong-Password-2026!',
                )
                company = make_company(f'Company {status}')
                company.user = user
                company.verification_status = status
                company.save(
                    update_fields=['user', 'verification_status']
                )

                self.client.force_login(user)
                response = self.client.get(
                    reverse('company_dashboard')
                )

                self.assertEqual(response.status_code, 403)

    def test_approved_company_can_access_dashboard(self):
        user = User.objects.create_user(
            username='approved_onboarding_company',
            password='Strong-Password-2026!',
        )
        company = make_company('Approved Onboarding Company')
        company.user = user
        company.verification_status = 'APPROVED'
        company.save(
            update_fields=['user', 'verification_status']
        )

        self.client.force_login(user)
        response = self.client.get(reverse('company_dashboard'))

        self.assertEqual(response.status_code, 200)

    def test_pending_and_rejected_departments_cannot_access_dashboard(self):
        for index, status in enumerate(('PENDING', 'REJECTED')):
            with self.subTest(status=status):
                user = User.objects.create_user(
                    username=f'department_{status.lower()}',
                    password='Strong-Password-2026!',
                )
                Department.objects.create(
                    user=user,
                    department_name=f'Department {status}',
                    department_code=f'DPT{index}X',
                    verification_status=status,
                )

                self.client.force_login(user)
                response = self.client.get(
                    reverse('department_dashboard')
                )

                self.assertEqual(response.status_code, 403)

    def test_approved_department_can_access_dashboard(self):
        user = User.objects.create_user(
            username='approved_onboarding_department',
            password='Strong-Password-2026!',
        )
        Department.objects.create(
            user=user,
            department_name='Approved Onboarding Department',
            department_code='AOD-01',
            verification_status='APPROVED',
        )

        self.client.force_login(user)
        response = self.client.get(reverse('department_dashboard'))

        self.assertEqual(response.status_code, 200)

    def test_authenticated_user_cannot_register_another_organization(self):
        user = User.objects.create_user(
            username='already_logged_in',
            password='Strong-Password-2026!',
        )
        self.client.force_login(user)

        for route in ('company_register', 'department_access_request'):
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertRedirects(response, reverse('home'))

    def test_weak_password_is_rejected_by_company_registration_form(self):
        from django.contrib.auth.password_validation import MinimumLengthValidator
        from django.test import override_settings
        from .forms import CompanyRegistrationForm

        with override_settings(AUTH_PASSWORD_VALIDATORS=[{
            'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
            'OPTIONS': {'min_length': 16},
        }]):
            form = CompanyRegistrationForm(
                data=self.company_payload(
                    password1='short-password',
                    password2='short-password',
                )
            )

            self.assertFalse(form.is_valid())
            self.assertIn('password1', form.errors)

    def test_weak_password_is_rejected_by_department_access_form(self):
        from django.test import override_settings
        from .forms import DepartmentAccessRequestForm

        department = self.make_unassigned_department()

        with override_settings(AUTH_PASSWORD_VALIDATORS=[{
            'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
            'OPTIONS': {'min_length': 16},
        }]):
            form = DepartmentAccessRequestForm(
                data=self.department_payload(
                    department,
                    password1='short-password',
                    password2='short-password',
                )
            )

            self.assertFalse(form.is_valid())
            self.assertIn('password1', form.errors)

import re
from django.core import mail


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class StudentAccountActivationTests(TestCase):

    def setUp(self):
        self.student, old_user = make_student(
            roll_no='CLAIM001',
            email='claim001@university.edu',
        )

        self.student.user = None
        self.student.save(update_fields=['user'])
        old_user.delete()

        self.admin = User.objects.create_superuser(
            username='legacy_admin',
            email='claim001@university.edu',
            password='AdminStrongPassword123!',
        )
        self.student.user = self.admin
        self.student.save(update_fields=['user'])

        self.request_url = reverse('student_account_claim')

    def request_code(self):
        response = self.client.post(self.request_url, {
            'action': 'send',
            'roll_no': 'CLAIM001',
            'email': 'claim001@university.edu',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)

        match = re.search(r'\b(\d{6})\b', mail.outbox[0].body)
        self.assertIsNotNone(match)
        return match.group(1)

    def verify(self, otp):
        return self.client.post(self.request_url, {
            'action': 'verify',
            'otp': otp,
            'password1': 'NewStrongPassword123!',
            'password2': 'NewStrongPassword123!',
        })

    def test_verified_claim_creates_student_account_and_preserves_admin(self):
        otp = self.request_code()

        response = self.verify(otp)

        self.assertRedirects(response, reverse('student_dashboard'))

        self.student.refresh_from_db()
        self.admin.refresh_from_db()

        self.assertEqual(self.student.user.username, 'CLAIM001')
        self.assertTrue(self.admin.is_superuser)
        self.assertTrue(self.student.user.check_password('NewStrongPassword123!'))
        self.assertEqual(get_user_role(self.student.user), 'student')

    def test_wrong_otp_does_not_create_account(self):
        self.request_code()

        response = self.verify('000000')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.filter(username='CLAIM001').count(), 0)

        self.student.refresh_from_db()
        self.assertEqual(self.student.user, self.admin)

    def test_expired_otp_does_not_create_account(self):
        self.request_code()

        session = self.client.session
        pending = session['careerbridge_student_claim']
        pending['expires_at'] = 0
        session['careerbridge_student_claim'] = pending
        session.save()

        response = self.verify('123456')

        self.assertRedirects(response, self.request_url)
        self.assertFalse(User.objects.filter(username='CLAIM001').exists())

    def test_profile_linked_to_regular_user_cannot_be_claimed(self):
        self.student.user = None
        self.student.save(update_fields=['user'])

        ordinary_user = User.objects.create_user(
            username='already_claimed',
            password='ExistingStrongPassword123!',
        )
        self.student.user = ordinary_user
        self.student.save(update_fields=['user'])

        response = self.client.post(self.request_url, {
            'action': 'send',
            'roll_no': 'CLAIM001',
            'email': 'claim001@university.edu',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

        self.student.refresh_from_db()
        self.assertEqual(self.student.user, ordinary_user)

    def test_new_student_can_open_and_submit_internship_application(self):
        otp = self.request_code()
        self.verify(otp)

        self.student.refresh_from_db()
        internship = make_internship()
        resume = make_resume(self.student)

        apply_url = reverse('apply', args=[internship.pk])

        get_response = self.client.get(apply_url)
        self.assertEqual(get_response.status_code, 200)

        post_response = self.client.post(apply_url, {
            'existing_resume': resume.pk,
            'cover_letter': 'I am interested in this internship.',
        })

        self.assertRedirects(
            post_response,
            reverse('application_success'),
        )

        application = Application.objects.get()
        self.assertEqual(application.student, self.student)
        self.assertEqual(application.internship, internship)
