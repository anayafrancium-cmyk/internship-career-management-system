import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('portal', '0011_skill_skill_category_alter_studentskill_proficiency_and_more'),
    ]

    operations = [
        # Student
        migrations.AddField(
            model_name='student',
            name='user',
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='student_profile',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name='student',
            name='enrollment_year',
            field=models.PositiveSmallIntegerField(
                default=2026,
                validators=[
                    django.core.validators.MinValueValidator(2000),
                    django.core.validators.MaxValueValidator(2100),
                ],
            ),
        ),
        migrations.AlterField(
            model_name='student',
            name='program',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='students',
                to='portal.program',
            ),
        ),

        # Skill & StudentSkill
        migrations.AlterField(
            model_name='skill',
            name='name',
            field=models.CharField(max_length=80),
        ),
        migrations.AlterField(
            model_name='skill',
            name='skill_category',
            field=models.CharField(
                choices=[
                    ('TECHNICAL', 'Technical'),
                    ('TOOL', 'Tool'),
                    ('LANGUAGE', 'Language'),
                    ('SOFT', 'Soft Skill'),
                    ('DOMAIN', 'Domain'),
                ],
                default='TECHNICAL',
                max_length=30,
            ),
        ),
        migrations.AddField(
            model_name='studentskill',
            name='years_experience',
            field=models.DecimalField(
                decimal_places=1,
                default=0,
                max_digits=3,
                validators=[
                    django.core.validators.MinValueValidator(0),
                    django.core.validators.MaxValueValidator(40),
                ],
            ),
        ),
        migrations.AlterField(
            model_name='studentskill',
            name='proficiency',
            field=models.CharField(
                choices=[
                    ('BEGINNER', 'Beginner'),
                    ('INTERMEDIATE', 'Intermediate'),
                    ('ADVANCED', 'Advanced'),
                    ('EXPERT', 'Expert'),
                ],
                default='BEGINNER',
                max_length=15,
            ),
        ),
        migrations.AlterField(
            model_name='studentskill',
            name='skill',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='student_skills',
                to='portal.skill',
            ),
        ),
        migrations.AlterField(
            model_name='studentskill',
            name='student',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='student_skills',
                to='portal.student',
            ),
        ),

        # Company & CompanyContact (add new required columns nullable first for backfill)
        migrations.AlterField(
            model_name='company',
            name='name',
            field=models.CharField(max_length=150),
        ),
        migrations.AddField(
            model_name='company',
            name='company_email',
            field=models.EmailField(blank=True, max_length=100, null=True),
        ),
        migrations.AddField(
            model_name='company',
            name='company_size',
            field=models.CharField(
                blank=True,
                choices=[
                    ('1-50', '1-50'),
                    ('51-200', '51-200'),
                    ('201-1000', '201-1000'),
                    ('1000+', '1000+'),
                ],
                max_length=10,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name='company',
            name='location',
            field=models.CharField(blank=True, max_length=150, null=True),
        ),
        migrations.AlterField(
            model_name='companycontact',
            name='company',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='contacts',
                to='portal.company',
            ),
        ),
        migrations.AddField(
            model_name='companycontact',
            name='designation',
            field=models.CharField(blank=True, default='', max_length=80),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name='companycontact',
            name='email',
            field=models.EmailField(max_length=100),
        ),
        migrations.AlterField(
            model_name='companycontact',
            name='phone',
            field=models.CharField(blank=True, max_length=20),
        ),

        # Internship & InternshipSkill
        migrations.AlterField(
            model_name='internship',
            name='company',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='internships',
                to='portal.company',
            ),
        ),
        migrations.AddField(
            model_name='internship',
            name='contact',
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='internships',
                to='portal.companycontact',
            ),
        ),
        migrations.AlterField(
            model_name='internship',
            name='description',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='internship',
            name='internship_type',
            field=models.CharField(
                choices=[('FULL_TIME', 'Full Time'), ('PART_TIME', 'Part Time')],
                default='FULL_TIME',
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name='internship',
            name='work_mode',
            field=models.CharField(
                choices=[('ONSITE', 'Onsite'), ('REMOTE', 'Remote'), ('HYBRID', 'Hybrid')],
                default='ONSITE',
                max_length=10,
            ),
        ),
        migrations.AlterField(
            model_name='internship',
            name='stipend',
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                default=0,
                max_digits=10,
                null=True,
                validators=[django.core.validators.MinValueValidator(0)],
            ),
        ),
        migrations.AddField(
            model_name='internship',
            name='duration_months',
            field=models.PositiveSmallIntegerField(
                default=3,
                validators=[
                    django.core.validators.MinValueValidator(1),
                    django.core.validators.MaxValueValidator(12),
                ],
            ),
        ),
        migrations.AddField(
            model_name='internship',
            name='available_positions',
            field=models.PositiveSmallIntegerField(
                default=1,
                validators=[django.core.validators.MinValueValidator(1)],
            ),
        ),
        migrations.AddField(
            model_name='internship',
            name='minimum_cgpa',
            field=models.DecimalField(
                decimal_places=2,
                default=0,
                max_digits=3,
                validators=[
                    django.core.validators.MinValueValidator(0),
                    django.core.validators.MaxValueValidator(4),
                ],
            ),
        ),
        migrations.AddField(
            model_name='internship',
            name='start_date',
            field=models.DateField(null=True),
        ),
        migrations.AlterField(
            model_name='internship',
            name='status',
            field=models.CharField(
                choices=[
                    ('OPEN', 'Open'),
                    ('CLOSED', 'Closed'),
                    ('FILLED', 'Filled'),
                    ('CANCELLED', 'Cancelled'),
                ],
                default='OPEN',
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name='internship',
            name='posted_at',
            field=models.DateTimeField(auto_now_add=True, null=True),
        ),
        migrations.AlterUniqueTogether(
            name='internshipskill',
            unique_together=set(),
        ),
        migrations.AlterField(
            model_name='internshipskill',
            name='skill',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                to='portal.skill',
            ),
        ),

        # Resume
        migrations.AlterField(
            model_name='resume',
            name='file',
            field=models.FileField(max_length=300, upload_to='resumes/'),
        ),
        migrations.AlterField(
            model_name='resume',
            name='student',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='resumes',
                to='portal.student',
            ),
        ),

        # Application & ApplicationStatusHistory
        migrations.AlterUniqueTogether(
            name='application',
            unique_together=set(),
        ),
        migrations.AlterField(
            model_name='application',
            name='internship',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='applications',
                to='portal.internship',
            ),
        ),
        migrations.AlterField(
            model_name='application',
            name='resume',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='applications',
                to='portal.resume',
            ),
        ),
        migrations.AddField(
            model_name='application',
            name='status',
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='applications',
                to='portal.applicationstatus',
            ),
        ),
        migrations.AddField(
            model_name='application',
            name='last_updated',
            field=models.DateTimeField(auto_now=True, null=True),
        ),
        migrations.AlterField(
            model_name='application',
            name='student',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='applications',
                to='portal.student',
            ),
        ),
        migrations.AlterField(
            model_name='applicationstatushistory',
            name='application',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='status_history',
                to='portal.application',
            ),
        ),
        migrations.AlterField(
            model_name='applicationstatushistory',
            name='note',
            field=models.CharField(blank=True, max_length=500),
        ),
        migrations.AlterField(
            model_name='applicationstatushistory',
            name='status',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                to='portal.applicationstatus',
            ),
        ),

        # Interview
        migrations.AlterModelOptions(
            name='interview',
            options={'ordering': ['interview_round', 'interview_date']},
        ),
        migrations.AlterField(
            model_name='interview',
            name='application',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='interviews',
                to='portal.application',
            ),
        ),
        migrations.AddField(
            model_name='interview',
            name='feedback',
            field=models.CharField(blank=True, default='', max_length=1000),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='interview',
            name='interview_location',
            field=models.CharField(blank=True, default='', max_length=200),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='interview',
            name='interview_round',
            field=models.PositiveSmallIntegerField(
                default=1,
                validators=[django.core.validators.MinValueValidator(1)],
            ),
        ),
        migrations.AddField(
            model_name='interview',
            name='interviewer_email',
            field=models.EmailField(blank=True, default='', max_length=100),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='interview',
            name='interviewer_name',
            field=models.CharField(blank=True, max_length=100, null=True),
        ),
        migrations.AlterField(
            model_name='interview',
            name='mode',
            field=models.CharField(
                choices=[('ONSITE', 'Onsite'), ('ONLINE', 'Online'), ('PHONE', 'Phone')],
                default='ONLINE',
                max_length=10,
            ),
        ),
        migrations.AlterField(
            model_name='interview',
            name='result',
            field=models.CharField(
                choices=[
                    ('PENDING', 'Pending'),
                    ('PASSED', 'Passed'),
                    ('FAILED', 'Failed'),
                    ('NO_SHOW', 'No Show'),
                ],
                default='PENDING',
                max_length=10,
            ),
        ),

        # Offer
        migrations.AlterField(
            model_name='offer',
            name='application',
            field=models.OneToOneField(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='offer',
                to='portal.application',
            ),
        ),
        migrations.AddField(
            model_name='offer',
            name='joining_date',
            field=models.DateField(null=True),
        ),
        migrations.AddField(
            model_name='offer',
            name='offer_expiry_date',
            field=models.DateField(null=True),
        ),
        migrations.AddField(
            model_name='offer',
            name='offered_duration',
            field=models.PositiveSmallIntegerField(
                default=3,
                validators=[
                    django.core.validators.MinValueValidator(1),
                    django.core.validators.MaxValueValidator(12),
                ],
            ),
        ),
        migrations.AddField(
            model_name='offer',
            name='responded_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name='offer',
            name='status',
            field=models.CharField(
                choices=[
                    ('PENDING', 'Pending'),
                    ('ACCEPTED', 'Accepted'),
                    ('DECLINED', 'Declined'),
                    ('EXPIRED', 'Expired'),
                    ('WITHDRAWN', 'Withdrawn'),
                ],
                default='PENDING',
                max_length=10,
            ),
        ),
        migrations.AlterField(
            model_name='offer',
            name='stipend',
            field=models.DecimalField(
                decimal_places=2,
                max_digits=10,
                validators=[django.core.validators.MinValueValidator(0)],
            ),
        ),

        # Placement
        migrations.AlterField(
            model_name='placement',
            name='offer',
            field=models.OneToOneField(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='placement',
                to='portal.offer',
            ),
        ),
        migrations.AlterField(
            model_name='placement',
            name='start_date',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name='placement',
            name='status',
            field=models.CharField(
                choices=[
                    ('UPCOMING', 'Upcoming'),
                    ('ONGOING', 'Ongoing'),
                    ('COMPLETED', 'Completed'),
                    ('TERMINATED', 'Terminated'),
                ],
                default='UPCOMING',
                max_length=12,
            ),
        ),
    ]
