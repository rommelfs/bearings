"""Load a reviewed public source manifest without repointing existing identities."""

import json
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from portal.models import SoftwareReleaseSource
from portal.software_releases import validate_source

MAX_BYTES = 512_000
FIELDS = {"identifier", "adapter", "locator", "cve_vendor", "cve_product", "cve_profile"}


class Command(BaseCommand):
    help = "Validate or import a reviewed JSON list of exact product identifiers and release sources"

    def add_arguments(self, parser):
        parser.add_argument("manifest", type=Path)
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            with options["manifest"].open("rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError
            rows = json.loads(raw)
        except (OSError, ValueError, RecursionError):
            raise CommandError("Use a readable JSON manifest up to 512 KB.") from None
        if not isinstance(rows, list) or not 1 <= len(rows) <= 5000:
            raise CommandError("Use a JSON list of 1–5,000 release sources.")
        sources = {}
        for number, row in enumerate(rows, start=1):
            if (
                not isinstance(row, dict)
                or not set(row) <= FIELDS
                or any(not isinstance(value, str) for value in row.values())
                or not 1 <= len(row.get("identifier", "")) <= 255
            ):
                raise CommandError(f"Invalid fields for source at row {number}.")
            source = SoftwareReleaseSource(**row)
            try:
                validate_source(source)
            except ValidationError:
                raise CommandError(f"Invalid product identifier or source locator at row {number}.") from None
            if source.identifier in sources:
                raise CommandError(f"Duplicate identifier at row {number}.")
            sources[source.identifier] = source
        existing = {
            source.identifier: source
            for source in SoftwareReleaseSource.objects.select_for_update().filter(identifier__in=sources)
        }
        for identifier, source in existing.items():
            if any(getattr(source, key) != getattr(sources[identifier], key) for key in FIELDS):
                raise CommandError(
                    "A source conflicts with an existing mapping. Review that mapping in administration."
                )
        new = [source for identifier, source in sources.items() if identifier not in existing]
        if options["apply"]:
            try:
                SoftwareReleaseSource.objects.bulk_create(new, batch_size=250)
            except IntegrityError:
                raise CommandError("Mappings changed concurrently. Validate the manifest again.") from None
        self.stdout.write(
            f"{len(new)} {'added' if options['apply'] else 'new'}; {len(existing)} already configured."
        )
