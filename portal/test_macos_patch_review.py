"""Synthetic Apple and customer profile version rules, scoped to an enrolled Mac."""

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from django.utils import timezone

from . import agents, apple_cves, discovery
from .models import DiscoveryMatch, Finding, Installation, ProductWatch
from .review_queue import current_discovery_match, current_discovery_exclusion
from .test_macos_agent import MacOSAgentTests
from .tests import Fixture

CVE = "CVE-2025-24118"
ORIGIN = "https://catalog.example.invalid"
PAYLOAD = {
    "cveMetadata": {"cveId": CVE, "state": "PUBLISHED"},
    "containers": {
        "cna": {
            "providerMetadata": {"orgId": apple_cves.APPLE_CNA},
            "references": [{"url": "https://support.apple.com/en-us/122067"}],
            "affected": [
                {
                    "vendor": "Apple",
                    "product": "macOS",
                    "versions": [
                        {"version": "0", "status": "affected", "versionType": "custom", "lessThan": "14.7.3"},
                        {"version": "0", "status": "affected", "versionType": "custom", "lessThan": "15.3"},
                    ],
                }
            ],
        }
    },
}


class MacPatchReviewTests(Fixture):
    legacy_manual_projection = False
    setUp = MacOSAgentTests.setUp
    post = MacOSAgentTests.post
    enroll = MacOSAgentTests.enroll
    relax = MacOSAgentTests.relax
    send = MacOSAgentTests.send
    mac_report = MacOSAgentTests.mac_report
    component = staticmethod(MacOSAgentTests.component)

    def capture(self, sequence, version, build, updates=None):
        report = self.mac_report(sequence)
        report["os"].update(version=version, build=build)
        report["components"][0]["version"] = version
        if updates:
            report["os"]["macos_updates"] = updates
        response = self.send(report)
        self.assertEqual(response.status_code, 202, response.content)
        agents.process_pending()

    def test_current_apple_ranges_and_board_proof(self):
        self.enroll()
        self.capture(1, "14.7.2", "23H311")
        installation = Installation.objects.get(asset=self.asset, is_operating_system=True)
        watch = ProductWatch.objects.create(
            product=installation.product, vendor="apple", product_key="macos", source_url=ORIGIN
        )
        with patch.object(discovery, "product_records", return_value=(ORIGIN, [(CVE, PAYLOAD)])) as lookup:
            discovery.sync_watch(watch.pk)
            self.assertIn("since", lookup.call_args.kwargs)
        finding = Finding.objects.get(installation=installation)
        self.assertEqual(DiscoveryMatch.objects.get(finding=finding).result, "potential")
        self.assertTrue(Finding.objects.filter(pk=finding.pk).filter(current_discovery_match()).exists())

        self.relax()
        self.capture(2, "14.7.3", "23H417")
        self.assertFalse(Finding.objects.filter(pk=finding.pk).filter(current_discovery_match()).exists())
        with patch.object(discovery, "product_records", return_value=(ORIGIN, [])):
            discovery.sync_watch(watch.pk)
        self.assertTrue(Finding.objects.filter(pk=finding.pk).filter(current_discovery_exclusion()).exists())
        match = DiscoveryMatch.objects.get(finding=finding)
        self.assertIn("14.7.3", match.explanation)
        self.relax()
        self.capture(3, "16.0", "25A100")
        with patch.object(discovery, "product_records", return_value=(ORIGIN, [(CVE, PAYLOAD)])):
            discovery.sync_watch(watch.pk)
        self.assertEqual(DiscoveryMatch.objects.get(finding=finding).result, "unknown")

    def test_update_evidence_displays_pending_and_retains_previous_on_failure(self):
        self.enroll()
        evidence = {
            "build": "24G325",
            "checked_at": timezone.now().isoformat(),
            "apple": {
                "status": "ok",
                "items": [{"name": "macOS Update", "installed": "", "available": "15.7.3"}],
            },
            "homebrew": {
                "status": "ok",
                "items": [{"name": "python@3.12", "installed": "3.12.1", "available": "3.12.2"}],
            },
        }
        self.capture(1, "15.7.2", "24G325", evidence)
        self.device.refresh_from_db()
        first_change = self.device.inventory_changed_at
        self.login(self.admin)
        page = self.client.get(self.url("asset", pk=self.asset.pk))
        self.assertContains(page, "2 available updates reported")
        self.assertContains(page, 'href="#macos-updates"')
        self.assertContains(page, "15.7.3")
        self.assertContains(page, "python@3.12")
        url = self.url("asset", pk=self.asset.pk)
        filtered = self.client.get(url, {"software_update": "device_updates"})
        self.assertEqual(
            {item.product.name for item in filtered.context["software_page"]},
            {"macOS", "python@3.12"},
        )
        self.relax()
        failed = deepcopy(evidence)
        failed["checked_at"] = timezone.now().isoformat()
        failed["apple"] = {"status": "error", "items": []}
        self.capture(2, "15.7.2", "24G325", failed)
        self.device.refresh_from_db()
        self.assertEqual(self.device.inventory_changed_at, first_change)
        page = self.client.get(self.url("asset", pk=self.asset.pk))
        self.assertContains(page, "Current update availability is unknown")
        self.assertContains(page, "Last successful observation")
        self.assertContains(page, "15.7.3")
        filtered = self.client.get(url, {"software_update": "device_updates"})
        self.assertEqual(
            {item.product.name for item in filtered.context["software_page"]},
            {"python@3.12"},
        )
        filtered = self.client.get(url, {"software_update": "unknown"})
        self.assertIn("macOS", {item.product.name for item in filtered.context["software_page"]})

    def test_observed_mac_lxc_classification_can_be_corrected_without_reenrollment(self):
        self.asset.kind = "vm"
        self.asset.virtualization_type = "lxc"
        self.asset.object_type = "virtualization.virtualmachine"
        self.asset.upstream_data = {"agent_observed_only": True}
        self.asset.save()
        self.enroll()
        self.login(self.admin)
        url = self.url("edit-local-asset", pk=self.asset.pk)
        response = self.client.post(
            url,
            {"kind": "laptop", "virtualization_type": "lxc", "criticality": "normal", "lifecycle": "active"},
        )
        self.assertEqual(response.status_code, 302, response.content)
        self.asset.refresh_from_db()
        self.device.refresh_from_db()
        self.assertEqual(
            (self.asset.kind, self.asset.virtualization_type, self.asset.object_type),
            ("laptop", "", "dcim.device"),
        )
        self.assertEqual(self.device.asset_id, self.asset.pk)
        self.assertTrue(self.device.enabled)
        self.assertTrue(self.device.distro_requested)

        self.asset.external_id = "42"
        self.asset.save(update_fields=["external_id"])
        response = self.client.get(url)
        self.assertNotIn("kind", response.context["form"].fields)
        self.assertNotIn("virtualization_type", response.context["form"].fields)

    def test_numeric_customer_watch_profile_compares_only_explicit_rules(self):
        product = SimpleNamespace(identifier="pkg:generic/macos-bundle/com.example.tool")
        installation = SimpleNamespace(product=product, version="v2.10.0.1", build="", edition="")
        watch = SimpleNamespace(
            vendor="example", product_key="tool", product=product, version_profile="numeric_v"
        )
        data = deepcopy(PAYLOAD)
        data["containers"]["cna"]["affected"] = [
            {
                "vendor": "Example",
                "product": "Tool",
                "versions": [
                    {"version": "2.9", "lessThan": "2.11", "status": "affected", "versionType": "custom"}
                ],
            }
        ]
        with patch("portal.windows_cves.context", return_value=None):
            self.assertEqual(discovery.evaluate(watch, installation, data)[0], "potential")
            installation.version = "v2.12"
            self.assertEqual(discovery.evaluate(watch, installation, data)[0], "unknown")
