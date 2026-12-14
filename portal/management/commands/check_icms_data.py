from django.core.management.base import BaseCommand
from django.db.models import Count, F, Q

from portal.models import (
    Application, Company, Department, Internship, Offer, Placement,
    Program, Student,
)


class Command(BaseCommand):
    help = "Audit ICMS data integrity and recruitment workflow consistency."

    def handle(self, *args, **options):
        inventory = [
            ("Departments", Department.objects.count()),
            ("Programs", Program.objects.count()),
            ("Students", Student.objects.count()),
            ("Companies", Company.objects.count()),
            ("Internships", Internship.objects.count()),
            ("Applications", Application.objects.count()),
            ("Offers", Offer.objects.count()),
            ("Placements", Placement.objects.count()),
        ]

        self.stdout.write(self.style.MIGRATE_HEADING("ICMS DATA INVENTORY"))
        for label, count in inventory:
            self.stdout.write(f"{label:18} {count:>8}")

        checks = [
            (
                "Internships with a contact from another company",
                Internship.objects.exclude(contact__company_id=F("company_id")),
            ),
            (
                "Applications with another student's resume",
                Application.objects.exclude(resume__student_id=F("student_id")),
            ),
            (
                "Placements without an accepted offer",
                Placement.objects.exclude(offer__status="ACCEPTED"),
            ),
            (
                "Accepted/declined offers missing response timestamps",
                Offer.objects.filter(
                    status__in=["ACCEPTED", "DECLINED"],
                    responded_at__isnull=True,
                ),
            ),
            (
                "Completed placements missing end dates",
                Placement.objects.filter(status="COMPLETED", end_date__isnull=True),
            ),
            (
                "Non-upcoming placements missing start dates",
                Placement.objects.exclude(status="UPCOMING").filter(start_date__isnull=True),
            ),
            (
                "Internships marked OPEN with no remaining capacity",
                Internship.objects.filter(status="OPEN").annotate(
                    active_placements=Count(
                        "applications__offer__placement",
                        filter=~Q(applications__offer__placement__status="TERMINATED"),
                        distinct=True,
                    )
                ).filter(active_placements__gte=F("available_positions")),
            ),
        ]

        issue_count = 0
        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("INTEGRITY CHECKS"))

        for label, queryset in checks:
            count = queryset.count()
            if count:
                issue_count += 1
                ids = list(queryset.values_list("pk", flat=True)[:10])
                self.stdout.write(self.style.ERROR(
                    f"FAIL: {label}: {count}; sample IDs: {ids}"
                ))
            else:
                self.stdout.write(self.style.SUCCESS(f"PASS: {label}"))

        if issue_count:
            self.stdout.write(self.style.ERROR(
                f"Audit completed with {issue_count} failing check(s)."
            ))
            raise SystemExit(1)

        self.stdout.write(self.style.SUCCESS(
            "AUDIT PASSED: no checked integrity issues found."
        ))
