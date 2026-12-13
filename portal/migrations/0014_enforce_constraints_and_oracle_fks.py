import django.core.validators
import django.db.models.deletion
import django.db.models.functions.text
from django.db import migrations, models


class OracleOnlyRunSQL(migrations.RunSQL):
    """Run Oracle-specific DDL only when connected to Oracle."""

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor == 'oracle':
            super().database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor == 'oracle':
            super().database_backwards(app_label, schema_editor, from_state, to_state)


class Migration(migrations.Migration):

    dependencies = [
        ('portal', '0013_backfill_and_normalize_data'),
    ]

    operations = [
        # Finalize NOT NULL / UNIQUE fields after backfill
        migrations.AlterField(
            model_name='department',
            name='department_name',
            field=models.CharField(max_length=100, unique=True),
        ),
        # Enforce uniqueness only after migration 0013 normalizes data.
        migrations.AlterField(
            model_name='company',
            name='name',
            field=models.CharField(max_length=150, unique=True),
        ),
        migrations.AlterField(
            model_name='skill',
            name='name',
            field=models.CharField(max_length=80, unique=True),
        ),
        migrations.AlterField(
            model_name='company',
            name='company_email',
            field=models.EmailField(max_length=100, unique=True),
        ),
        migrations.AlterField(
            model_name='company',
            name='location',
            field=models.CharField(max_length=150),
        ),
        migrations.AlterField(
            model_name='internship',
            name='contact',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='internships',
                to='portal.companycontact',
            ),
        ),
        migrations.AlterField(
            model_name='internship',
            name='posted_at',
            field=models.DateTimeField(auto_now_add=True),
        ),
        migrations.AlterField(
            model_name='internship',
            name='start_date',
            field=models.DateField(),
        ),
        migrations.AlterField(
            model_name='internship',
            name='stipend',
            field=models.DecimalField(
                decimal_places=2,
                default=0,
                max_digits=10,
                validators=[django.core.validators.MinValueValidator(0)],
            ),
        ),
        migrations.AlterField(
            model_name='application',
            name='last_updated',
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.AlterField(
            model_name='application',
            name='resume',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='applications',
                to='portal.resume',
            ),
        ),
        migrations.AlterField(
            model_name='application',
            name='status',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='applications',
                to='portal.applicationstatus',
            ),
        ),
        migrations.AlterField(
            model_name='interview',
            name='interviewer_name',
            field=models.CharField(max_length=100),
        ),
        migrations.AlterField(
            model_name='offer',
            name='joining_date',
            field=models.DateField(),
        ),
        migrations.AlterField(
            model_name='offer',
            name='offer_expiry_date',
            field=models.DateField(),
        ),

        # Indexes & Constraints
        migrations.AddIndex(
            model_name='applicationstatushistory',
            index=models.Index(
                fields=['application', 'changed_at'],
                name='idx_app_history_timeline',
            ),
        ),
        migrations.AddConstraint(
            model_name='student',
            constraint=models.CheckConstraint(
                condition=models.Q(enrollment_year__gte=2000) & models.Q(enrollment_year__lte=2100),
                name='valid_student_enrollment_year',
            ),
        ),
        migrations.AddConstraint(
            model_name='skill',
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Upper('name'),
                name='uq_skill_name_upper',
            ),
        ),
        migrations.AddConstraint(
            model_name='studentskill',
            constraint=models.CheckConstraint(
                condition=models.Q(
                    proficiency__in=['BEGINNER', 'INTERMEDIATE', 'ADVANCED', 'EXPERT']
                ),
                name='valid_student_skill_prof',
            ),
        ),
        migrations.AddConstraint(
            model_name='studentskill',
            constraint=models.CheckConstraint(
                condition=models.Q(years_experience__gte=0) & models.Q(years_experience__lte=40),
                name='valid_student_skill_exp',
            ),
        ),
        migrations.AddConstraint(
            model_name='company',
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(company_size__in=['1-50', '51-200', '201-1000', '1000+'])
                    | models.Q(company_size__isnull=True)
                ),
                name='valid_company_size',
            ),
        ),
        migrations.AddConstraint(
            model_name='companycontact',
            constraint=models.UniqueConstraint(
                fields=('company', 'email'),
                name='uq_contact_company_email',
            ),
        ),
        migrations.AddConstraint(
            model_name='companycontact',
            constraint=models.UniqueConstraint(
                fields=('id', 'company'),
                name='uq_contact_id_company',
            ),
        ),
        migrations.AddConstraint(
            model_name='internship',
            constraint=models.CheckConstraint(
                condition=models.Q(internship_type__in=['FULL_TIME', 'PART_TIME']),
                name='valid_internship_type',
            ),
        ),
        migrations.AddConstraint(
            model_name='internship',
            constraint=models.CheckConstraint(
                condition=models.Q(work_mode__in=['ONSITE', 'REMOTE', 'HYBRID']),
                name='valid_internship_work_mode',
            ),
        ),
        migrations.AddConstraint(
            model_name='internship',
            constraint=models.CheckConstraint(
                condition=models.Q(stipend__gte=0),
                name='valid_internship_stipend',
            ),
        ),
        migrations.AddConstraint(
            model_name='internship',
            constraint=models.CheckConstraint(
                condition=models.Q(duration_months__gte=1) & models.Q(duration_months__lte=12),
                name='valid_internship_duration',
            ),
        ),
        migrations.AddConstraint(
            model_name='internship',
            constraint=models.CheckConstraint(
                condition=models.Q(available_positions__gte=1),
                name='valid_internship_positions',
            ),
        ),
        migrations.AddConstraint(
            model_name='internship',
            constraint=models.CheckConstraint(
                condition=models.Q(minimum_cgpa__gte=0) & models.Q(minimum_cgpa__lte=4),
                name='valid_internship_min_cgpa',
            ),
        ),
        migrations.AddConstraint(
            model_name='internship',
            constraint=models.CheckConstraint(
                condition=models.Q(status__in=['OPEN', 'CLOSED', 'FILLED', 'CANCELLED']),
                name='valid_internship_status',
            ),
        ),
        migrations.AddConstraint(
            model_name='internship',
            constraint=models.CheckConstraint(
                condition=models.Q(start_date__gt=models.F('deadline')),
                name='valid_internship_start_after_deadline',
            ),
        ),
        migrations.AddConstraint(
            model_name='internshipskill',
            constraint=models.UniqueConstraint(
                fields=('internship', 'skill'),
                name='uq_internship_skill',
            ),
        ),
        migrations.AddConstraint(
            model_name='internshipskill',
            constraint=models.CheckConstraint(
                condition=models.Q(importance_level__in=['LOW', 'MEDIUM', 'HIGH']),
                name='valid_internship_skill_imp',
            ),
        ),
        migrations.AddConstraint(
            model_name='internshipskill',
            constraint=models.CheckConstraint(
                condition=models.Q(is_mandatory__in=['Y', 'N']),
                name='valid_internship_skill_mand',
            ),
        ),
        migrations.AddConstraint(
            model_name='resume',
            constraint=models.UniqueConstraint(
                fields=('student', 'title'),
                name='uq_resume_student_title',
            ),
        ),
        migrations.AddConstraint(
            model_name='resume',
            constraint=models.UniqueConstraint(
                fields=('id', 'student'),
                name='uq_resume_id_student',
            ),
        ),
        migrations.AddConstraint(
            model_name='application',
            constraint=models.UniqueConstraint(
                fields=('student', 'internship'),
                name='uq_application_student_internship',
            ),
        ),
        migrations.AddConstraint(
            model_name='interview',
            constraint=models.UniqueConstraint(
                fields=('application', 'interview_round'),
                name='uq_interview_app_round',
            ),
        ),
        migrations.AddConstraint(
            model_name='interview',
            constraint=models.CheckConstraint(
                condition=models.Q(interview_round__gte=1),
                name='valid_interview_round',
            ),
        ),
        migrations.AddConstraint(
            model_name='interview',
            constraint=models.CheckConstraint(
                condition=models.Q(mode__in=['ONSITE', 'ONLINE', 'PHONE']),
                name='valid_interview_mode',
            ),
        ),
        migrations.AddConstraint(
            model_name='interview',
            constraint=models.CheckConstraint(
                condition=models.Q(result__in=['PENDING', 'PASSED', 'FAILED', 'NO_SHOW']),
                name='valid_interview_result',
            ),
        ),
        migrations.AddConstraint(
            model_name='offer',
            constraint=models.CheckConstraint(
                condition=models.Q(stipend__gte=0),
                name='valid_offer_stipend',
            ),
        ),
        migrations.AddConstraint(
            model_name='offer',
            constraint=models.CheckConstraint(
                condition=models.Q(offered_duration__gte=1) & models.Q(offered_duration__lte=12),
                name='valid_offer_duration',
            ),
        ),
        migrations.AddConstraint(
            model_name='offer',
            constraint=models.CheckConstraint(
                condition=models.Q(
                    status__in=['PENDING', 'ACCEPTED', 'DECLINED', 'EXPIRED', 'WITHDRAWN']
                ),
                name='valid_offer_status',
            ),
        ),
        migrations.AddConstraint(
            model_name='offer',
            constraint=models.CheckConstraint(
                condition=models.Q(offer_expiry_date__gte=models.F('offer_date')),
                name='valid_offer_expiry_date',
            ),
        ),
        migrations.AddConstraint(
            model_name='offer',
            constraint=models.CheckConstraint(
                condition=models.Q(joining_date__gte=models.F('offer_date')),
                name='valid_offer_joining_date',
            ),
        ),
        migrations.AddConstraint(
            model_name='offer',
            constraint=models.CheckConstraint(
                condition=(
                    ~models.Q(status__in=['ACCEPTED', 'DECLINED'])
                    | models.Q(responded_at__isnull=False)
                ),
                name='valid_offer_responded_at',
            ),
        ),
        migrations.AddConstraint(
            model_name='placement',
            constraint=models.CheckConstraint(
                condition=models.Q(status__in=['UPCOMING', 'ONGOING', 'COMPLETED', 'TERMINATED']),
                name='valid_placement_status',
            ),
        ),
        migrations.AddConstraint(
            model_name='placement',
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(end_date__isnull=True)
                    | (
                    models.Q(start_date__isnull=False)
                    & models.Q(end_date__gte=models.F('start_date'))
                    )
            ),
            name='valid_placement_dates',
            ),
        ),
        migrations.AddConstraint(
            model_name='placement',
            constraint=models.CheckConstraint(
                condition=models.Q(status='UPCOMING') | models.Q(start_date__isnull=False),
                name='valid_placement_start_req',
            ),
        ),
        migrations.AddConstraint(
            model_name='placement',
            constraint=models.CheckConstraint(
                condition=~models.Q(status='COMPLETED') | models.Q(end_date__isnull=False),
                name='valid_placement_end_req',
            ),
        ),

        # Oracle-only composite foreign keys required by the specification
        OracleOnlyRunSQL(
            sql="""
                ALTER TABLE internship
                ADD CONSTRAINT fk_internship_contact_comp
                FOREIGN KEY (contact_id, company_id)
                REFERENCES company_contact (id, company_id)
            """,
            reverse_sql="""
                ALTER TABLE internship
                DROP CONSTRAINT fk_internship_contact_comp
            """,
        ),
        OracleOnlyRunSQL(
            sql="""
                ALTER TABLE application
                ADD CONSTRAINT fk_application_resume_student
                FOREIGN KEY (resume_id, student_id)
                REFERENCES resume (id, student_id)
            """,
            reverse_sql="""
                ALTER TABLE application
                DROP CONSTRAINT fk_application_resume_student
            """,
        ),
    ]
