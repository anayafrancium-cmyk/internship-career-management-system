"""
All 16 tables from the ICMS Oracle Schema Specification, implemented while
preserving existing db_table names, surrogate `id` primary keys, and existing
column mappings for compatibility with the live Oracle database.
"""
import datetime

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Upper


# ---------- ACADEMIC MANAGEMENT ----------


class Department(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='department_profile',
    )
    VERIFICATION_CHOICES = [
        ('PENDING', 'Pending'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]

    verification_status = models.CharField(
        max_length=10,
        choices=VERIFICATION_CHOICES,
        default='PENDING',
    )
    department_name = models.CharField(
        max_length=100,
        unique=True,
    )
    department_code = models.CharField(
        max_length=10,
        unique=True,
    )

    class Meta:
        db_table = 'department'

    def __str__(self):
        return f'{self.department_code} - {self.department_name}'


class Program(models.Model):
    DEGREE_LEVEL_CHOICES = [
        ('BACHELORS', 'Bachelors'),
        ('MASTERS', 'Masters'),
        ('PHD', 'PhD'),
    ]

    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name='programs',
    )
    program_name = models.CharField(max_length=100)
    program_code = models.CharField(max_length=10, unique=True)
    degree_level = models.CharField(
        max_length=15,
        choices=DEGREE_LEVEL_CHOICES,
    )
    duration_years = models.DecimalField(
        max_digits=2,
        decimal_places=1,
        validators=[MinValueValidator(1), MaxValueValidator(7)],
    )

    class Meta:
        db_table = 'program'
        constraints = [
            models.UniqueConstraint(
                fields=['department', 'program_name'],
                name='uq_program_dept_name',
            ),
            models.CheckConstraint(
                condition=models.Q(degree_level__in=['BACHELORS', 'MASTERS', 'PHD']),
                name='valid_program_degree_level',
            ),
            models.CheckConstraint(
                condition=models.Q(duration_years__gte=1) & models.Q(duration_years__lte=7),
                name='valid_program_duration',
            ),
        ]

    def __str__(self):
        return f'{self.program_code} - {self.program_name}'


class Student(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='student_profile',
    )
    name = models.CharField(max_length=100)
    roll_no = models.CharField(max_length=20, unique=True)
    email = models.EmailField(unique=True)

    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    phone = models.CharField(max_length=20, blank=True)

    current_semester = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(12)],
    )
    cgpa = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(4)],
    )
    enrollment_year = models.PositiveSmallIntegerField(
        default=2026,
        validators=[MinValueValidator(2000), MaxValueValidator(2100)],
    )
    graduation_year = models.PositiveSmallIntegerField(default=2030)

    program = models.ForeignKey(
        Program,
        on_delete=models.PROTECT,
        related_name='students',
    )

    class Meta:
        db_table = 'student'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cgpa__gte=0) & models.Q(cgpa__lte=4),
                name='valid_student_cgpa',
            ),
            models.CheckConstraint(
                condition=models.Q(current_semester__gte=1) & models.Q(current_semester__lte=12),
                name='valid_student_semester',
            ),
            models.CheckConstraint(
                condition=models.Q(enrollment_year__gte=2000) & models.Q(enrollment_year__lte=2100),
                name='valid_student_enrollment_year',
            ),
            models.CheckConstraint(
                condition=models.Q(graduation_year__gte=models.F('enrollment_year')),
                name='valid_student_graduation',
            ),
        ]

    def clean(self):
        if (
            self.enrollment_year is not None
            and self.graduation_year is not None
            and self.graduation_year < self.enrollment_year
        ):
            raise ValidationError('Graduation year cannot be earlier than enrollment year.')

    def save(self, *args, **kwargs):
        if self.first_name or self.last_name:
            self.name = f'{self.first_name} {self.last_name}'.strip()
        super().save(*args, **kwargs)

    @property
    def full_name(self):
        combined = f'{self.first_name} {self.last_name}'.strip()
        return combined or self.name

    def __str__(self):
        return f'{self.roll_no} - {self.full_name}'


# ---------- SKILL MANAGEMENT ----------


class Skill(models.Model):
    CATEGORY_CHOICES = [
        ('TECHNICAL', 'Technical'),
        ('TOOL', 'Tool'),
        ('LANGUAGE', 'Language'),
        ('SOFT', 'Soft Skill'),
        ('DOMAIN', 'Domain'),
    ]

    name = models.CharField(max_length=80, unique=True)
    skill_category = models.CharField(
        max_length=30,
        choices=CATEGORY_CHOICES,
        default='TECHNICAL',
    )

    class Meta:
        db_table = 'skill'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    skill_category__in=['TECHNICAL', 'TOOL', 'LANGUAGE', 'SOFT', 'DOMAIN']
                ),
                name='valid_skill_category',
            ),
            models.UniqueConstraint(
                Upper('name'),
                name='uq_skill_name_upper',
            ),
        ]

    def __str__(self):
        return self.name


class StudentSkill(models.Model):
    PROFICIENCY_CHOICES = [
        ('BEGINNER', 'Beginner'),
        ('INTERMEDIATE', 'Intermediate'),
        ('ADVANCED', 'Advanced'),
        ('EXPERT', 'Expert'),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='student_skills')
    skill = models.ForeignKey(Skill, on_delete=models.PROTECT, related_name='student_skills')
    proficiency = models.CharField(
        max_length=15,
        choices=PROFICIENCY_CHOICES,
        default='BEGINNER',
    )
    years_experience = models.DecimalField(
        max_digits=3,
        decimal_places=1,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(40)],
    )

    class Meta:
        db_table = 'student_skill'
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'skill'],
                name='unique_student_skill',
            ),
            models.CheckConstraint(
                condition=models.Q(
                    proficiency__in=['BEGINNER', 'INTERMEDIATE', 'ADVANCED', 'EXPERT']
                ),
                name='valid_student_skill_prof',
            ),
            models.CheckConstraint(
                condition=models.Q(years_experience__gte=0) & models.Q(years_experience__lte=40),
                name='valid_student_skill_exp',
            ),
        ]

    def __str__(self):
        return f'{self.student} -> {self.skill}'


# ---------- COMPANY & INTERNSHIP MANAGEMENT ----------


class Company(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='company_profile',
    )
    COMPANY_SIZE_CHOICES = [
        ('1-50', '1-50'),
        ('51-200', '51-200'),
        ('201-1000', '201-1000'),
        ('1000+', '1000+'),
    ]

    VERIFICATION_CHOICES = [
        ('PENDING', 'Pending'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]

    verification_status = models.CharField(
        max_length=10,
        choices=VERIFICATION_CHOICES,
        default='PENDING',
    )

    name = models.CharField(max_length=150, unique=True)
    industry = models.CharField(max_length=100)
    company_email = models.EmailField(max_length=100, unique=True)
    website = models.URLField(max_length=200, blank=True)
    location = models.CharField(max_length=150)
    address = models.TextField(blank=True)
    company_size = models.CharField(
        max_length=10,
        choices=COMPANY_SIZE_CHOICES,
        null=True,
        blank=True,
    )

    class Meta:
        db_table = 'company'
        verbose_name_plural = 'companies'
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(company_size__in=['1-50', '51-200', '201-1000', '1000+'])
                    | models.Q(company_size__isnull=True)
                ),
                name='valid_company_size',
            ),
        ]

    def __str__(self):
        return self.name


class CompanyContact(models.Model):
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name='contacts')
    person_name = models.CharField(max_length=100)
    designation = models.CharField(max_length=80, blank=True)
    email = models.EmailField(max_length=100)
    phone = models.CharField(max_length=20, blank=True)

    class Meta:
        db_table = 'company_contact'
        constraints = [
            models.UniqueConstraint(
                fields=['company', 'email'],
                name='uq_contact_company_email',
            ),
            models.UniqueConstraint(
                fields=['id', 'company'],
                name='uq_contact_id_company',
            ),
        ]

    def __str__(self):
        return f'{self.person_name} ({self.company})'


class Internship(models.Model):
    TYPE_CHOICES = [
        ('FULL_TIME', 'Full Time'),
        ('PART_TIME', 'Part Time'),
    ]
    WORK_MODE_CHOICES = [
        ('ONSITE', 'Onsite'),
        ('REMOTE', 'Remote'),
        ('HYBRID', 'Hybrid'),
    ]
    STATUS_CHOICES = [
        ('OPEN', 'Open'),
        ('CLOSED', 'Closed'),
        ('FILLED', 'Filled'),
        ('CANCELLED', 'Cancelled'),
    ]

    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name='internships')
    contact = models.ForeignKey(
        CompanyContact,
        on_delete=models.PROTECT,
        related_name='internships',
    )
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    internship_type = models.CharField(
        max_length=10,
        choices=TYPE_CHOICES,
        default='FULL_TIME',
    )
    location = models.CharField(max_length=100)
    work_mode = models.CharField(
        max_length=10,
        choices=WORK_MODE_CHOICES,
        default='ONSITE',
    )
    stipend = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
    )
    duration_months = models.PositiveSmallIntegerField(
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(12)],
    )
    available_positions = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    minimum_cgpa = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(4)],
    )
    deadline = models.DateField()
    start_date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='OPEN')
    posted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'internship'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(internship_type__in=['FULL_TIME', 'PART_TIME']),
                name='valid_internship_type',
            ),
            models.CheckConstraint(
                condition=models.Q(work_mode__in=['ONSITE', 'REMOTE', 'HYBRID']),
                name='valid_internship_work_mode',
            ),
            models.CheckConstraint(
                condition=models.Q(stipend__gte=0),
                name='valid_internship_stipend',
            ),
            models.CheckConstraint(
                condition=models.Q(duration_months__gte=1) & models.Q(duration_months__lte=12),
                name='valid_internship_duration',
            ),
            models.CheckConstraint(
                condition=models.Q(available_positions__gte=1),
                name='valid_internship_positions',
            ),
            models.CheckConstraint(
                condition=models.Q(minimum_cgpa__gte=0) & models.Q(minimum_cgpa__lte=4),
                name='valid_internship_min_cgpa',
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=['OPEN', 'CLOSED', 'FILLED', 'CANCELLED']),
                name='valid_internship_status',
            ),
            models.CheckConstraint(
                condition=models.Q(start_date__gt=models.F('deadline')),
                name='valid_internship_start_after_deadline',
            ),
        ]

    def clean(self):
        if self.contact_id and self.company_id and self.contact.company_id != self.company_id:
            raise ValidationError('Selected company contact must belong to the selected company.')
        if self.start_date and self.deadline and self.start_date <= self.deadline:
            raise ValidationError('Start date must be strictly after the application deadline.')

    @property
    def filled_positions(self):
        return Placement.objects.filter(
            offer__application__internship=self
        ).exclude(status='TERMINATED').count()

    @property
    def remaining_positions(self):
        return max(0, self.available_positions - self.filled_positions)

    @property
    def is_open_for_applications(self):
        return (
            self.status == 'OPEN'
            and self.deadline >= datetime.date.today()
            and self.remaining_positions > 0
        )

    def __str__(self):
        return f'{self.title} @ {self.company}'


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

    internship = models.ForeignKey(Internship, on_delete=models.CASCADE)
    skill = models.ForeignKey(Skill, on_delete=models.PROTECT)
    importance_level = models.CharField(max_length=10, choices=IMPORTANCE_CHOICES)
    is_mandatory = models.CharField(max_length=1, choices=MANDATORY_CHOICES, default='N')

    class Meta:
        db_table = 'internship_skill'
        constraints = [
            models.UniqueConstraint(
                fields=['internship', 'skill'],
                name='uq_internship_skill',
            ),
            models.CheckConstraint(
                condition=models.Q(importance_level__in=['LOW', 'MEDIUM', 'HIGH']),
                name='valid_internship_skill_imp',
            ),
            models.CheckConstraint(
                condition=models.Q(is_mandatory__in=['Y', 'N']),
                name='valid_internship_skill_mand',
            ),
        ]


# ---------- APPLICATION MANAGEMENT ----------


class Resume(models.Model):
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name='resumes')
    title = models.CharField(max_length=100)
    file = models.FileField(upload_to='resumes/', max_length=300)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'resume'
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'title'],
                name='uq_resume_student_title',
            ),
            models.UniqueConstraint(
                fields=['id', 'student'],
                name='uq_resume_id_student',
            ),
        ]

    def __str__(self):
        return f'{self.title} ({self.student.roll_no})'


class ApplicationStatus(models.Model):
    name = models.CharField(max_length=30, unique=True)

    class Meta:
        db_table = 'application_status'
        verbose_name = 'Status'
        verbose_name_plural = 'Statuses'

    def __str__(self):
        return self.name


class Application(models.Model):
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name='applications')
    internship = models.ForeignKey(
        Internship,
        on_delete=models.PROTECT,
        related_name='applications',
    )
    resume = models.ForeignKey(
        Resume,
        on_delete=models.PROTECT,
        related_name='applications',
    )
    status = models.ForeignKey(
        ApplicationStatus,
        on_delete=models.PROTECT,
        related_name='applications',
    )
    cover_letter = models.TextField(blank=True)
    applied_at = models.DateTimeField(auto_now_add=True)
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'application'
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'internship'],
                name='uq_application_student_internship',
            ),
        ]

    def clean(self):
        if self.resume_id and self.student_id and self.resume.student_id != self.student_id:
            raise ValidationError('Attached resume must belong to the applying student.')

    @property
    def current_status(self):
        if self.status_id:
            return self.status.name
        latest = self.status_history.order_by('-changed_at', '-id').first()
        return latest.status.name if latest else 'SUBMITTED'

    def __str__(self):
        return f'{self.student} applied to {self.internship}'


class ApplicationStatusHistory(models.Model):
    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name='status_history',
    )
    status = models.ForeignKey(ApplicationStatus, on_delete=models.PROTECT)
    changed_at = models.DateTimeField(auto_now_add=True)
    note = models.CharField(max_length=500, blank=True)

    class Meta:
        db_table = 'application_status_history'
        verbose_name_plural = 'Application Status Histories'
        ordering = ['changed_at', 'id']
        indexes = [
            models.Index(fields=['application', 'changed_at'], name='idx_app_history_timeline'),
        ]

    def __str__(self):
        return f'{self.application} -> {self.status}'


# ---------- RECRUITMENT & PLACEMENT ----------


class Interview(models.Model):
    MODE_CHOICES = [
        ('ONSITE', 'Onsite'),
        ('ONLINE', 'Online'),
        ('PHONE', 'Phone'),
    ]
    RESULT_CHOICES = [
        ('PENDING', 'Pending'),
        ('PASSED', 'Passed'),
        ('FAILED', 'Failed'),
        ('NO_SHOW', 'No Show'),
    ]

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name='interviews',
    )
    interview_round = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    interview_date = models.DateTimeField()
    mode = models.CharField(max_length=10, choices=MODE_CHOICES, default='ONLINE')
    interview_location = models.CharField(max_length=200, blank=True)
    interviewer_name = models.CharField(max_length=100)
    interviewer_email = models.EmailField(max_length=100, blank=True)
    result = models.CharField(max_length=10, choices=RESULT_CHOICES, default='PENDING')
    feedback = models.CharField(max_length=1000, blank=True)

    class Meta:
        db_table = 'interview'
        ordering = ['interview_round', 'interview_date']
        constraints = [
            models.UniqueConstraint(
                fields=['application', 'interview_round'],
                name='uq_interview_app_round',
            ),
            models.CheckConstraint(
                condition=models.Q(interview_round__gte=1),
                name='valid_interview_round',
            ),
            models.CheckConstraint(
                condition=models.Q(mode__in=['ONSITE', 'ONLINE', 'PHONE']),
                name='valid_interview_mode',
            ),
            models.CheckConstraint(
                condition=models.Q(result__in=['PENDING', 'PASSED', 'FAILED', 'NO_SHOW']),
                name='valid_interview_result',
            ),
        ]

    def __str__(self):
        return f'Round {self.interview_round} Interview for {self.application}'


class Offer(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('ACCEPTED', 'Accepted'),
        ('DECLINED', 'Declined'),
        ('EXPIRED', 'Expired'),
        ('WITHDRAWN', 'Withdrawn'),
    ]

    application = models.OneToOneField(
        Application,
        on_delete=models.PROTECT,
        related_name='offer',
    )
    stipend = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    offered_duration = models.PositiveSmallIntegerField(
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(12)],
    )
    offer_date = models.DateField(auto_now_add=True)
    joining_date = models.DateField()
    offer_expiry_date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='PENDING')
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'offer'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(stipend__gte=0),
                name='valid_offer_stipend',
            ),
            models.CheckConstraint(
                condition=models.Q(offered_duration__gte=1) & models.Q(offered_duration__lte=12),
                name='valid_offer_duration',
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=['PENDING', 'ACCEPTED', 'DECLINED', 'EXPIRED', 'WITHDRAWN']),
                name='valid_offer_status',
            ),
            models.CheckConstraint(
                condition=models.Q(offer_expiry_date__gte=models.F('offer_date')),
                name='valid_offer_expiry_date',
            ),
            models.CheckConstraint(
                condition=models.Q(joining_date__gte=models.F('offer_date')),
                name='valid_offer_joining_date',
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(status__in=['ACCEPTED', 'DECLINED'])
                    | models.Q(responded_at__isnull=False)
                ),
                name='valid_offer_responded_at',
            ),
        ]

    def clean(self):
        base_date = self.offer_date or datetime.date.today()
        if self.offer_expiry_date and self.offer_expiry_date < base_date:
            raise ValidationError('Offer expiry date cannot be before offer date.')
        if self.joining_date and self.joining_date < base_date:
            raise ValidationError('Joining date cannot be before offer date.')
        if self.status in ('ACCEPTED', 'DECLINED') and not self.responded_at:
            raise ValidationError('Response timestamp is required when an offer is accepted or declined.')

    @property
    def is_past_expiry(self):
        return self.status == 'PENDING' and self.offer_expiry_date < datetime.date.today()

    def __str__(self):
        return f'Offer for {self.application}'


class Placement(models.Model):
    STATUS_CHOICES = [
        ('UPCOMING', 'Upcoming'),
        ('ONGOING', 'Ongoing'),
        ('COMPLETED', 'Completed'),
        ('TERMINATED', 'Terminated'),
    ]

    offer = models.OneToOneField(
        Offer,
        on_delete=models.PROTECT,
        related_name='placement',
    )
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='UPCOMING')

    class Meta:
        db_table = 'placement'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=['UPCOMING', 'ONGOING', 'COMPLETED', 'TERMINATED']),
                name='valid_placement_status',
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(end_date__isnull=True)
                    | (
                        models.Q(start_date__isnull=False)
                        & models.Q(end_date__gte=models.F('start_date'))
                    )
                ),
                name='valid_placement_dates',
            ),
            models.CheckConstraint(
                condition=models.Q(status='UPCOMING') | models.Q(start_date__isnull=False),
                name='valid_placement_start_req',
            ),
            models.CheckConstraint(
                condition=~models.Q(status='COMPLETED') | models.Q(end_date__isnull=False),
                name='valid_placement_end_req',
            ),
        ]

    def clean(self):
        if self.offer_id and self.offer.status != 'ACCEPTED':
            raise ValidationError('Placement can only be created from an ACCEPTED offer.')
        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValidationError('Actual end date cannot be before actual start date.')
        if self.status != 'UPCOMING' and not self.start_date:
            raise ValidationError('Actual start date is required once placement is not UPCOMING.')
        if self.status == 'COMPLETED' and not self.end_date:
            raise ValidationError('Actual end date is required when placement is COMPLETED.')

    def __str__(self):
        return f'Placement from {self.offer}'
