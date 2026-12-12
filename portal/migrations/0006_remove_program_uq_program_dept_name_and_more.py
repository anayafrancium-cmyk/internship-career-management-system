
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('portal', '0005_remove_department_name_unique'),
    ]

    operations = [
        # Department name: required, but NOT unique.
        # The database uniqueness was already removed in migration 0005.
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql="""
                        ALTER TABLE DEPARTMENT
                        MODIFY (DEPARTMENT_NAME NVARCHAR2(100) NOT NULL)
                    """,
                    reverse_sql="""
                        ALTER TABLE DEPARTMENT
                        MODIFY (DEPARTMENT_NAME NVARCHAR2(100) NULL)
                    """,
                ),
            ],
            state_operations=[
                migrations.AlterField(
                    model_name='department',
                    name='department_name',
                    field=models.CharField(max_length=100),
                ),
            ],
        ),

        migrations.AlterField(
            model_name='department',
            name='department_code',
            field=models.CharField(max_length=10, unique=True),
        ),

        migrations.AlterField(
            model_name='program',
            name='degree_level',
            field=models.CharField(
                choices=[
                    ('BACHELORS', 'Bachelors'),
                    ('MASTERS', 'Masters'),
                    ('PHD', 'PhD'),
                ],
                max_length=15,
            ),
        ),

        migrations.AlterField(
            model_name='program',
            name='department',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='programs',
                to='portal.department',
            ),
        ),

        migrations.AlterField(
            model_name='program',
            name='program_code',
            field=models.CharField(max_length=10, unique=True),
        ),

        # PROGRAM_NAME is already non-null in Django's migration state,
        # but is still nullable in the physical Oracle database.
        migrations.RunSQL(
            sql="""
                ALTER TABLE PROGRAM
                MODIFY (PROGRAM_NAME NVARCHAR2(100) NOT NULL)
            """,
            reverse_sql="""
                ALTER TABLE PROGRAM
                MODIFY (PROGRAM_NAME NVARCHAR2(100) NULL)
            """,
        ),

        migrations.AddConstraint(
            model_name='program',
            constraint=models.CheckConstraint(
                condition=models.Q(
                    degree_level__in=['BACHELORS', 'MASTERS', 'PHD']
                ),
                name='valid_program_degree_level',
            ),
        ),

        migrations.AddConstraint(
            model_name='program',
            constraint=models.CheckConstraint(
                condition=models.Q(
                    duration_years__gte=1,
                    duration_years__lte=7,
                ),
                name='valid_program_duration',
            ),
        ),
    ]
