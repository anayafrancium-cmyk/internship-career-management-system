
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
)
from django.contrib.auth.models import AnonymousUser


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

        self.assertRedirects(
            response,
            reverse('internship_detail', args=[self.internship.pk]),
        )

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

        self.assertRedirects(response, reverse('home'))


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
        )

        Department.objects.create(
            department_name='Conflicted Test Department',
            department_code='CTD',
            user=user,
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
        )

        self.assertEqual(get_user_role(user), 'conflicted')
