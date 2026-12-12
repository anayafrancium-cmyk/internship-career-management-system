"""
All 16 tables from our proposal, as Python classes.

Learning note: each class below = one table in Oracle. Each variable inside
a class = one column. 'ForeignKey' = a link to another table (like the
lines in an ERD diagram).
"""
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

# ---------- ACADEMIC MANAGEMENT ----------


class Department(models.Model):
    department_name = models.CharField(
        max_length=100,
    )

    department_code = models.CharField(
        max_length=10,
        unique=True
    )

    class Meta:
        db_table = 'department'

    def __str__(self):
        return self.department_name





class Program(models.Model):

    DEGREE_LEVEL_CHOICES = [
        ('BACHELORS', 'Bachelors'),
        ('MASTERS', 'Masters'),
        ('PHD', 'PhD'),
    ]

    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name='programs'
    )

    program_name = models.CharField(max_length=100)

    program_code = models.CharField(
        max_length=10,
        unique=True
    )

    degree_level = models.CharField(
        max_length=15,
        choices=DEGREE_LEVEL_CHOICES
    )

    duration_years = models.DecimalField(
        max_digits=2,
        decimal_places=1,
        validators=[
            MinValueValidator(1),
            MaxValueValidator(7)
        ]
    )

    class Meta:
        db_table = 'program'

        constraints = [
            models.UniqueConstraint(
                fields=['department', 'program_name'],
                name='uq_program_dept_name'
            ),

            models.CheckConstraint(
                condition=models.Q(
                    degree_level__in=[
                        'BACHELORS',
                        'MASTERS',
                        'PHD'
                    ]
                ),
                name='valid_program_degree_level'
            ),

            models.CheckConstraint(
                condition=(
                    models.Q(duration_years__gte=1) &
                    models.Q(duration_years__lte=7)
                ),
                name='valid_program_duration'
            ),
        ]

    def __str__(self):
        return self.program_name






class Student(models.Model):
    name = models.CharField(max_length=100)
    roll_no = models.CharField(max_length=20, unique=True)
    email = models.EmailField(unique=True)

    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    phone = models.CharField(max_length=20, blank=True)

    current_semester = models.PositiveSmallIntegerField(
        default=1,
        validators=[
            MinValueValidator(1),
            MaxValueValidator(12)
        ]
    )

    cgpa = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=0,
        validators=[
            MinValueValidator(0),
            MaxValueValidator(4)
        ]
    )

    enrollment_year = models.PositiveSmallIntegerField(default=2026)
    graduation_year = models.PositiveSmallIntegerField(default=2030)

    program = models.ForeignKey(
        Program,
        on_delete=models.PROTECT
    )

    class Meta:
        db_table = 'student'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cgpa__gte=0) & models.Q(cgpa__lte=4),
                name='valid_student_cgpa'
            ),
            models.CheckConstraint(
                condition=models.Q(current_semester__gte=1) &
                models.Q(current_semester__lte=12),
                name='valid_student_semester'
            ),
            models.CheckConstraint(
                condition=models.Q(graduation_year__gte=models.F('enrollment_year')),
                name='valid_student_graduation'
            ),
        ]

    def __str__(self):
        return self.roll_no + ' - ' + self.name



# ---------- SKILL MANAGEMENT ----------

class Skill(models.Model):

    CATEGORY_CHOICES = [
        ('TECHNICAL', 'Technical'),
        ('TOOL', 'Tool'),
        ('LANGUAGE', 'Language'),
        ('SOFT', 'Soft Skill'),
        ('DOMAIN', 'Domain'),
    ]

    name = models.CharField(max_length=50, unique=True)

    skill_category = models.CharField(
        max_length=15,
        choices=CATEGORY_CHOICES,
        default='TECHNICAL'
    )

    class Meta:
        db_table = 'skill'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    skill_category__in=[
                        'TECHNICAL',
                        'TOOL',
                        'LANGUAGE',
                        'SOFT',
                        'DOMAIN'
                    ]
                ),
                name='valid_skill_category'
            )
        ]

    def __str__(self):
        return self.name


class StudentSkill(models.Model):

    PROFICIENCY_CHOICES = [
        ('Beginner', 'Beginner'),
        ('Intermediate', 'Intermediate'),
        ('Advanced', 'Advanced'),
        ('Expert', 'Expert'),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE)

    proficiency = models.CharField(
        max_length=15,
        choices=PROFICIENCY_CHOICES,
        default='Beginner'
    )

    class Meta:
        db_table = 'student_skill'
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'skill'],
                name='unique_student_skill'
            )
        ]

    def __str__(self):
        return str(self.student) + ' -> ' + str(self.skill)


# ---------- COMPANY & INTERNSHIP MANAGEMENT ----------
class Company(models.Model):
    name = models.CharField(max_length=100, unique=True)
    industry = models.CharField(max_length=100)
    website = models.URLField(max_length=200, blank=True)
    address = models.TextField(blank=True)

    class Meta:
        db_table = 'company'
        verbose_name_plural = 'companies'

    def __str__(self):
        return self.name


class CompanyContact(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    person_name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=20)

    class Meta:
        db_table = 'company_contact'

    def __str__(self):
        return self.person_name + ' (' + str(self.company) + ')'


class Internship(models.Model):
    STATUS_CHOICES = [
        ('Open', 'Open'),
        ('Closed', 'Closed'),
    ]
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    title = models.CharField(max_length=150)
    description = models.TextField()
    location = models.CharField(max_length=100)
    stipend = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    deadline = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='Open')

    class Meta:
        db_table = 'internship'

    def __str__(self):
        return self.title + ' @ ' + str(self.company)


class InternshipSkill(models.Model):
    IMPORTANCE_CHOICES = [
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
    ]

    MANDATORY_CHOICES = [
        ('Y', 'Yes'),
        ('N', 'No'),
    ]

    internship = models.ForeignKey(
        Internship,
        on_delete=models.CASCADE
    )
    skill = models.ForeignKey(
        Skill,
        on_delete=models.CASCADE
    )
    importance_level = models.CharField(
        max_length=10,
        choices=IMPORTANCE_CHOICES
    )
    is_mandatory = models.CharField(
        max_length=1,
        choices=MANDATORY_CHOICES,
        default='N'
    )

    class Meta:
        db_table = 'internship_skill'
        unique_together = ('internship', 'skill')


# ---------- APPLICATION MANAGEMENT ----------
class Resume(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    title = models.CharField(max_length=100)          # e.g. "Resume - final version"
    file = models.FileField(upload_to='resumes/')      # saved under media/resumes/
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'resume'

    def __str__(self):
        return self.title


class ApplicationStatus(models.Model):
    # lookup table: the possible stages of an application
    name = models.CharField(max_length=30, unique=True)

    class Meta:
        db_table = 'application_status'
        verbose_name = "Status"
        verbose_name_plural = "Statuses"

    def __str__(self):
        return self.name


class Application(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    internship = models.ForeignKey(Internship, on_delete=models.CASCADE)
    resume = models.ForeignKey(Resume, on_delete=models.SET_NULL, null=True, blank=True)
    cover_letter = models.TextField(blank=True)
    applied_at = models.DateTimeField(auto_now_add=True)

    @property
    def current_status(self):
        latest = self.status_history.order_by(
        '-changed_at',
        '-id'
    ).first()
        return latest.status.name if latest else 'Not Reviewed'
    
    class Meta:
        db_table = 'application'
        unique_together = ('student', 'internship')  # prevents duplicate applications!

    def __str__(self):
        return str(self.student) + ' applied to ' + str(self.internship)


class ApplicationStatusHistory(models.Model):
    # every time an application's status changes, we add a row here
    application = models.ForeignKey(Application, on_delete=models.CASCADE)
    status = models.ForeignKey(ApplicationStatus, on_delete=models.CASCADE)
    changed_at = models.DateTimeField(auto_now_add=True)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = 'application_status_history'
        verbose_name_plural = "Application Status Histories"
        ordering = ['changed_at', 'id']

    def __str__(self):
        return str(self.application) + ' -> ' + str(self.status)


# ---------- RECRUITMENT & PLACEMENT ----------
class Interview(models.Model):
    MODE_CHOICES = [
        ('Online', 'Online'),
        ('Onsite', 'Onsite'),
    ]
    RESULT_CHOICES = [
        ('Pending', 'Pending'),
        ('Passed', 'Passed'),
        ('Failed', 'Failed'),
    ]
    application = models.ForeignKey(Application, on_delete=models.CASCADE)
    interview_date = models.DateTimeField()
    mode = models.CharField(max_length=10, choices=MODE_CHOICES, default='Online')
    result = models.CharField(max_length=10, choices=RESULT_CHOICES, default='Pending')

    class Meta:
        db_table = 'interview'

    def __str__(self):
        return 'Interview for ' + str(self.application)


class Offer(models.Model):
    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('Accepted', 'Accepted'),
        ('Declined', 'Declined'),
    ]
    application = models.OneToOneField(Application, on_delete=models.CASCADE)  # one offer per application
    stipend = models.DecimalField(max_digits=10, decimal_places=2)
    offer_date = models.DateField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='Pending')

    class Meta:
        db_table = 'offer'

    def __str__(self):
        return 'Offer for ' + str(self.application)


class Placement(models.Model):
    STATUS_CHOICES = [
        ('Ongoing', 'Ongoing'),
        ('Completed', 'Completed'),
    ]
    offer = models.OneToOneField(Offer, on_delete=models.CASCADE)  # one accepted offer = one placement
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='Ongoing')

    class Meta:
        db_table = 'placement'

    def clean(self):
        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValidationError('End date cannot be before start date.')

    def __str__(self):
        return 'Placement from ' + str(self.offer)
