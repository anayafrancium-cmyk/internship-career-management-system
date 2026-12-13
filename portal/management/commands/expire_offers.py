
from django.core.management.base import BaseCommand

from portal.services import expire_overdue_offers


class Command(BaseCommand):
    help = 'Expire all pending internship offers past their expiry date.'

    def handle(self, *args, **options):
        count = expire_overdue_offers()

        self.stdout.write(
            self.style.SUCCESS(
                f'Successfully expired {count} overdue offer(s).'
            )
        )
