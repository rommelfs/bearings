"""Exact release identities, cached evidence and full bounded software export."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.utils import timezone

from .connectors.http import ConnectorError
from .discovery import evaluate
from .models import Installation, Product, SoftwareReleaseSource
from .product_matching import enroll_products
from .software_releases import refresh_due, version_from_source
from .tests import Fixture


class SoftwareReleaseTests(Fixture):
    def setUp(self):
        self.release = SoftwareReleaseSource.objects.get(
            identifier="pkg:generic/macos-bundle/net.86Box.86Box"
        )
        self.product.identifier = self.release.identifier
        self.product.save(update_fields=["identifier"])
        self.installation.version = "5.2"
        self.installation.save(update_fields=["version"])

    def test_worker_reuses_one_release_and_retains_failed_evidence_without_claiming_an_update(self):
        other = Product.objects.create(organization=self.b, name="86Box", identifier=self.release.identifier)
        Installation.objects.create(asset=self.other, product=other, version="5.2")
        with patch("portal.software_releases.version_from_source", return_value="v6.0") as fetch:
            self.assertEqual(refresh_due(2), {"checked": 1, "failed": 0})
            self.assertEqual(refresh_due(2), {"checked": 0, "failed": 0})
            fetch.assert_called_once()
        self.login(self.reader)
        for url in (
            self.url("asset", pk=self.asset.pk),
            self.url("software-coverage") + f"?asset={self.asset.pk}",
        ):
            response = self.client.get(url)
            self.assertContains(response, "Newer version published")
            self.assertContains(response, "Published version v6.0")
        self.release.last_attempt = None
        self.release.save(update_fields=["last_attempt"])
        with patch("portal.software_releases.version_from_source", side_effect=ConnectorError("test")):
            self.assertEqual(refresh_due(2), {"checked": 0, "failed": 1})
        self.release.refresh_from_db()
        self.assertEqual(self.release.version, "v6.0")
        page = self.client.get(self.url("asset", pk=self.asset.pk))
        self.assertContains(page, "Current release information unavailable")
        self.assertNotContains(page, "Newer version published")

    def test_public_catalog_and_cve_coverage_explain_each_independent_status(self):
        store = SoftwareReleaseSource.objects.get(locator="1569813296")
        store.version = "8.12.46"
        store.checked_at = timezone.now()
        store.save(update_fields=["version", "checked_at"])
        app = Product.objects.create(
            organization=self.a, name="Safari extension", identifier=store.identifier
        )
        Installation.objects.create(asset=self.asset, product=app, version="8.12.46")
        Installation.objects.create(asset=self.asset, product=app, version="8.12.47")
        receipt = Product.objects.create(
            organization=self.a,
            name="Package installer",
            identifier="pkg:generic/macos-receipt/com.example.app",
        )
        Installation.objects.create(asset=self.asset, product=receipt, version="8.12.46")
        self.login(self.reader)
        for url in (
            self.url("asset", pk=self.asset.pk),
            self.url("software-coverage") + f"?asset={self.asset.pk}",
        ):
            response = self.client.get(url)
            self.assertContains(response, "Installed version matches this catalog")
            self.assertContains(response, "Installed version is newer than this catalog")
            self.assertContains(response, "Apple App Store (US)")
            self.assertContains(response, "No automatic CVE check configured")
            self.assertContains(response, "Check the installed app for updates.")
            self.assertNotContains(response, "0 recorded CVE review")
            self.assertNotContains(response, "0 visible CVE review")

    def test_host_update_filter_matches_the_complete_inventory_before_pagination(self):
        self.release.version = "v6.0"
        self.release.checked_at = timezone.now()
        self.release.save(update_fields=["version", "checked_at"])
        self.product.name = "Zulu 86Box"
        self.product.save(update_fields=["name"])
        for index in range(30):
            product = Product.objects.create(
                organization=self.a, name=f"Alpha {index}", identifier=f"pkg:generic/example/{index}"
            )
            Installation.objects.create(asset=self.asset, product=product, version="1.0")
        current = Installation.objects.create(asset=self.asset, product=self.product, version="6.0")
        self.login(self.reader)
        url = self.url("asset", pk=self.asset.pk)
        response = self.client.get(url)
        self.assertNotContains(response, "Zulu 86Box")
        self.assertIn("asset;dur=", response["Server-Timing"])
        response = self.client.get(url, {"software_q": "86box", "software_update": "catalog_newer"})
        self.assertEqual(list(response.context["software_page"].object_list), [self.installation])
        response = self.client.get(url, {"software_update": "catalog_current"})
        self.assertEqual(list(response.context["software_page"].object_list), [current])
        response = self.client.get(url, {"software_update": "unknown"})
        self.assertContains(response, "software_update=unknown")
        self.assertEqual(response.context["software_page"].paginator.count, 30)
        self.release.error = True
        self.release.save(update_fields=["error"])
        response = self.client.get(url, {"software_update": "catalog_current"})
        self.assertContains(response, "No installed software matches these filters.")
        self.assertEqual(self.client.get(url, {"software_update": "invalid"}).status_code, 400)

    def test_store_requires_the_exact_bundle_and_listing_and_github_requires_a_stable_release(self):
        store = SoftwareReleaseSource.objects.get(locator="1569813296")
        response = {
            "results": [{"bundleId": "com.1password.safari", "trackId": 1569813296, "version": "8.12.46"}]
        }
        with (
            patch("portal.software_releases.approved_base", side_effect=lambda url: url),
            patch("portal.software_releases.request_json", return_value=response) as http,
        ):
            self.assertEqual(version_from_source(store), "8.12.46")
            self.assertEqual(http.call_args.kwargs["params"], {"id": "1569813296", "country": "us"})
            response["results"][0]["bundleId"] = "com.1password.1password"
            with self.assertRaises(ConnectorError):
                version_from_source(store)
            http.return_value = {"tag_name": "v6.0", "draft": False, "prerelease": True}
            with self.assertRaises(ConnectorError):
                version_from_source(self.release)

    def test_export_contains_all_573_rows_without_machine_or_foreign_details(self):
        Installation.objects.bulk_create(
            Installation(asset=self.asset, product=self.product, version=f"5.2.{i}") for i in range(570)
        )
        self.product.name = "=UNSAFE()"
        self.product.save(update_fields=["name"])
        foreign = Product.objects.create(
            organization=self.b, name="Secret foreign package", identifier="pkg:generic/foreign"
        )
        Installation.objects.create(asset=self.asset, product=foreign, version="private-foreign-version")
        more = Product.objects.create(
            organization=self.a, name="Other package", identifier="pkg:generic/local"
        )
        Installation.objects.create(asset=self.asset, product=more, version="1")
        self.login(self.reader)
        response = self.client.get(
            self.url("software-coverage"), {"asset": self.asset.pk, "export": "csv", "page": 2, "q": "no hit"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        rows = list(csv.DictReader(response.content.decode().splitlines()))
        self.assertEqual(len(rows), 573)
        self.assertEqual(rows[0]["product"], "'=UNSAFE()")
        self.assertNotContains(response, self.asset.name)
        self.assertNotContains(response, "private-foreign-version")
        self.assertNotContains(response, "Secret foreign package")
        self.assertEqual(
            self.client.get(
                self.url("software-coverage"), {"asset": self.other.pk, "export": "csv"}
            ).status_code,
            404,
        )

    def test_bulk_import_is_validate_first_idempotent_and_does_not_replace_mappings(self):
        data = {"identifier": "pkg:generic/public-test", "adapter": "github", "locator": "Owner/Repo"}
        with TemporaryDirectory() as directory:
            manifest = Path(directory) / "sources.json"
            manifest.write_text(json.dumps([data]))
            call_command("import_software_release_sources", manifest)
            self.assertFalse(SoftwareReleaseSource.objects.filter(identifier=data["identifier"]).exists())
            call_command("import_software_release_sources", manifest, apply=True)
            call_command("import_software_release_sources", manifest, apply=True)
            manifest.write_text(json.dumps([{**data, "locator": "Wrong/Repo"}]))
            with self.assertRaises(CommandError):
                call_command("import_software_release_sources", manifest, apply=True)
        self.assertEqual(
            SoftwareReleaseSource.objects.get(identifier=data["identifier"]).locator, "Owner/Repo"
        )

    def test_reviewed_cve_only_mapping_enrolls_matching_products_across_organizations(self):
        self.release.adapter = ""
        self.release.locator = ""
        self.release.cve_vendor = "example"
        self.release.cve_product = "example-product"
        self.release.cve_profile = "numeric_v"
        self.release.full_clean()
        self.release.save()
        other = Product.objects.create(
            organization=self.b, name="Other display name", identifier=self.release.identifier
        )
        Installation.objects.create(asset=self.other, product=other, version="v5.2")
        enroll_products()
        for product in (self.product, other):
            self.assertEqual(product.watch.vendor, "example")
            self.assertEqual(product.watch.product_key, "example-product")
            self.assertEqual(product.watch.version_profile, "numeric_v")
        other.watch.enabled = False
        other.watch.save(update_fields=["enabled"])
        self.assertEqual(enroll_products(), 0)
        other.watch.refresh_from_db()
        self.assertFalse(other.watch.enabled)
        with patch("portal.software_releases.version_from_source") as fetch:
            self.assertEqual(refresh_due(2), {"checked": 0, "failed": 0})
            fetch.assert_not_called()

    def test_generic_cve_rule_defers_when_platform_is_unresolved(self):
        watch = SimpleNamespace(
            product=self.product, vendor="example", product_key="test", version_profile=""
        )
        self.installation.version = "5.2.0"
        payload = {
            "containers": {
                "cna": {
                    "affected": [
                        {
                            "vendor": "example",
                            "product": "test",
                            "platforms": ["Windows"],
                            "versions": [{"status": "affected", "version": "5.2.0"}],
                        }
                    ]
                }
            }
        }
        self.assertEqual(evaluate(watch, self.installation, payload)[0], "unknown")
