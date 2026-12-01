from django.core.management.base import BaseCommand, CommandError

from portal.software_releases import refresh_due


class Command(BaseCommand):
    help = "Refresh public release sources used by active software inventory"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=2)

    def handle(self, *args, **options):
        limit = options["limit"]
        if not 1 <= limit <= 20:
            raise CommandError("Use a source limit of 1–20")
        result = refresh_due(limit)
        self.stdout.write(f"Release sources checked: {result['checked']}; unavailable: {result['failed']}")
