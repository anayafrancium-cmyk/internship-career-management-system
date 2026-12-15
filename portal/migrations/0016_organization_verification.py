from django.db import migrations, models


VERIFICATION_CHOICES = [
    ('PENDING', 'Pending'),
    ('APPROVED', 'Approved'),
    ('REJECTED', 'Rejected'),
]


def approve_existing_organizations(apps, schema_editor):
    Company = apps.get_model('portal', 'Company')
    Department = apps.get_model('portal', 'Department')

    Company.objects.using(schema_editor.connection.alias).all().update(
        verification_status='APPROVED'
    )
    Department.objects.using(schema_editor.connection.alias).all().update(
        verification_status='APPROVED'
    )


class Migration(migrations.Migration):

    dependencies = [
        ('portal', '0015_company_user_department_user'),
    ]

    operations = [
        migrations.AddField(
            model_name='company',
            name='verification_status',
            field=models.CharField(
                choices=VERIFICATION_CHOICES,
                default='APPROVED',
                max_length=10,
                null=True,
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='department',
            name='verification_status',
            field=models.CharField(
                choices=VERIFICATION_CHOICES,
                default='APPROVED',
                max_length=10,
                null=True,
            ),
            preserve_default=False,
        ),
        migrations.RunPython(
            approve_existing_organizations,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name='company',
            name='verification_status',
            field=models.CharField(
                choices=VERIFICATION_CHOICES,
                default='PENDING',
                max_length=10,
            ),
        ),
        migrations.AlterField(
            model_name='department',
            name='verification_status',
            field=models.CharField(
                choices=VERIFICATION_CHOICES,
                default='PENDING',
                max_length=10,
            ),
        ),
        migrations.RunSQL(
            sql=[
                'ALTER TABLE "COMPANY" MODIFY "VERIFICATION_STATUS" NOT NULL',
                'ALTER TABLE "DEPARTMENT" MODIFY "VERIFICATION_STATUS" NOT NULL',
            ],
            reverse_sql=[
                'ALTER TABLE "COMPANY" MODIFY "VERIFICATION_STATUS" NULL',
                'ALTER TABLE "DEPARTMENT" MODIFY "VERIFICATION_STATUS" NULL',
            ],
        ),
    ]
