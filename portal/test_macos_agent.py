"""macOS wire, publication and download contracts with synthetic data."""

import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import override_settings

from . import agents, test_agents
from .agent_protocol import report_data
from .models import Installation
from .netbox_export import snapshot
from .agent_freshness import recent_component
from .tests import Fixture


class MacOSAgentTests(Fixture):
    legacy_manual_projection = False
    setUp = test_agents.AgentTests.setUp
    post = test_agents.AgentTests.post
    enroll = test_agents.AgentTests.enroll
    relax = test_agents.AgentTests.relax
    send = test_agents.AgentTests.send

    def mac_report(self, sequence=1):
        report = test_agents.AgentTests.data(self, sequence)
        report.update(
            scope="macos-machine",
            os={
                "id": "macos",
                "version": "15.7.2",
                "build": "24G325",
                "architecture": "arm64",
                "kernel": "24.6.0",
                "kernel_scope": "host",
                "reboot_hint": "unknown",
            },
            services=[],
            components=[
                self.component("mac-app:os", "macOS", "15.7.2"),
                self.component("mac-app:bundle:com.example.Tool:" + "a" * 64, "Example", "4.2"),
                self.component("mac-app:receipt:com.example.pkg", "com.example.pkg", ""),
                self.component("mac-app:brew:python@3.12:" + "1" * 64, "python@3.12", "3.12.1"),
            ],
            gaps=[],
        )
        return report

    @staticmethod
    def component(key, name, version):
        return {
            "key": key,
            "manager": "mac-app",
            "name": name,
            "architecture": "all",
            "version": version,
        }

    def test_homebrew_tap_is_retained_without_changing_installation_identity(self):
        self.enroll()
        first = self.mac_report()
        first["components"][-1]["version"] = "3.12.1_2"
        self.assertEqual(self.send(first).status_code, 202)
        agents.process_pending()
        component = self.device.components.get(key__startswith="mac-app:brew:")
        self.assertEqual(component.package_source, {})
        original_installation = component.installation_id

        self.relax()
        second = self.mac_report(2)
        formula = second["components"][-1]
        formula["version"] = "3.12.1_2"
        formula["homebrew"] = {"tap": "homebrew/core", "tap_revision": "a" * 40}
        response = self.send(second)
        self.assertEqual(response.status_code, 202, response.content)
        self.assertEqual(response["Bearings-MacOS-Homebrew-Source"], "1")
        agents.process_pending()
        component.refresh_from_db()
        self.device.refresh_from_db()
        self.assertEqual(component.installation_id, original_installation)
        self.assertEqual(component.installation.version, "3.12.1_2")
        self.assertEqual(component.package_source, formula["homebrew"])
        exported = next(row for row in snapshot(self.device)["software"] if row["key"] == formula["key"])
        self.assertEqual(exported["package_source"], {})

    def test_homebrew_rejects_unscoped_or_invalid_receipt_metadata(self):
        report = self.mac_report()
        report["components"][0]["homebrew"] = {"tap": "homebrew/core"}
        with self.assertRaises(ValueError):
            report_data(report)
        del report["components"][0]["homebrew"]
        report["components"][-1]["homebrew"] = {"tap": "https://example.test/tap"}
        with self.assertRaises(ValueError):
            report_data(report)
        report["components"][-1]["homebrew"] = {"tap": "homebrew/core", "tap_revision": "latest"}
        with self.assertRaises(ValueError):
            report_data(report)

    def test_signed_macos_snapshot_projection_and_compact_check(self):
        self.enroll()
        first = self.mac_report()
        response = self.send(first)
        self.assertEqual(response.status_code, 202, response.content)
        agents.process_pending()
        self.device.refresh_from_db()
        self.assertEqual(str(self.device.inventory_baseline_id), first["report_id"])
        self.assertEqual(self.device.os["build"], "24G325")
        system = Installation.objects.get(asset=self.asset, product__name="macOS")
        self.assertTrue(system.is_operating_system)
        self.assertEqual(system.version, "15.7.2")
        self.assertTrue(Installation.objects.filter(asset=self.asset, product__name="Example", version="4.2"))
        self.assertTrue(
            Installation.objects.filter(asset=self.asset, product__name="com.example.pkg", version="")
        )

        self.relax()
        compact = test_agents.AgentTests.inventory_check(self, 2, baseline=first["report_id"])
        response = self.send(compact)
        self.assertIn(response.status_code, (200, 202), response.content)
        self.assertEqual(response.json()["status"], "applied")
        self.assertEqual(response["Bearings-MacOS-Coverage"], "1")
        self.assertEqual(response["Bearings-MacOS-App-Observations"], "1")

        self.relax()
        incomplete = self.mac_report(3)
        del incomplete["gaps"]
        incomplete["complete"] = False
        incomplete["components"] = incomplete["components"][:1]
        response = self.send(incomplete)
        self.assertEqual(response.status_code, 202, response.content)
        agents.process_pending()
        self.device.refresh_from_db()
        self.assertIsNone(self.device.inventory_baseline_id)
        self.assertEqual(self.device.inventory_capture_gaps, ["packages"])
        self.assertFalse(self.device.components.filter(missing_since__isnull=False).exists())

        self.relax()
        self.assertIn("source unspecified", self.device.inventory_gap_labels[0])

        identified = self.mac_report(4)
        identified.update(
            complete=False, gaps=["macos-installer-receipts"], components=incomplete["components"]
        )
        self.assertEqual(self.send(identified).status_code, 202)
        agents.process_pending()
        self.device.refresh_from_db()
        self.assertEqual(self.device.inventory_gap_labels, ["macOS installer receipts"])
        self.assertFalse(self.device.components.filter(missing_since__isnull=False).exists())
        self.login(self.admin)
        page = self.client.get(self.url("asset", pk=self.asset.pk))
        self.assertContains(page, "incomplete (macOS installer receipts)")
        self.assertContains(page, "Latest applied macOS-client observation")

        self.relax()
        reduced = self.mac_report(5)
        reduced["components"] = reduced["components"][:1]
        self.assertEqual(self.send(reduced).status_code, 202)
        agents.process_pending()
        self.assertEqual(self.device.components.filter(missing_since__isnull=False).count(), 3)
        self.device.refresh_from_db()
        self.assertFalse(self.device.inventory_capture_gaps)
        self.assertIsNotNone(self.device.inventory_success_at)

    def test_unresolved_mac_app_preserves_prior_installation_without_claiming_freshness(self):
        self.enroll()
        first = self.mac_report()
        self.assertEqual(self.send(first).status_code, 202)
        agents.process_pending()
        known_key = first["components"][1]["key"]
        previous = self.device.components.get(key=known_key)
        location = known_key.rsplit(":", 1)[-1]

        self.relax()
        unresolved = self.mac_report(2)
        unresolved["components"][1] = self.component("mac-app:unidentified:" + location, "Example", "4.3")
        unresolved["components"].append(self.component("mac-app:directory:" + "b" * 64, "App stub", ""))
        self.assertEqual(self.send(unresolved).status_code, 202)
        agents.process_pending()
        self.device.refresh_from_db()
        previous.refresh_from_db()
        self.assertEqual(self.device.inventory_baseline_id.hex, unresolved["report_id"].replace("-", ""))
        self.assertEqual(self.device.inventory_capture_gaps, [])
        self.assertIsNone(previous.missing_since)
        self.assertTrue(previous.stale)
        self.assertFalse(self.device.components.filter(recent_component(), pk=previous.pk).exists())
        self.assertEqual(previous.installation.version, "4.2")
        unknown = self.device.components.get(key=unresolved["components"][1]["key"])
        self.assertIsNone(unknown.installation_id)
        exported = {item["key"]: item for item in snapshot(self.device)["software"]}
        self.assertNotIn(unknown.key, exported)
        self.assertTrue(exported[known_key]["package_identity"]["identity_unverified"])
        self.login(self.admin)
        asset_page = self.client.get(self.url("asset", pk=self.asset.pk))
        self.assertContains(asset_page, "2 macOS app observations need review")
        page = self.client.get(self.url("agent-center"), {"device": self.device.pk})
        self.assertContains(page, "App metadata read; bundle identity needs review")
        self.assertContains(page, "App directory observed; bundle metadata unavailable")

        self.relax()
        found = self.mac_report(3)
        self.assertEqual(self.send(found).status_code, 202)
        agents.process_pending()
        previous.refresh_from_db()
        unknown.refresh_from_db()
        self.assertFalse(previous.stale)
        self.assertIsNotNone(unknown.missing_since)

    def test_mac_directory_evidence_requires_unique_location_and_empty_version(self):
        report = self.mac_report()
        report["components"].append(self.component("mac-app:directory:" + "a" * 64, "App stub", ""))
        with self.assertRaises(ValueError):
            report_data(report)
        report = self.mac_report()
        report["components"].append(self.component("mac-app:directory:" + "b" * 64, "App stub", "1"))
        with self.assertRaises(ValueError):
            report_data(report)

    def test_macos_scope_refuses_inconsistent_os_and_component_identity(self):
        report = self.mac_report()
        report["components"][0]["version"] = "15.6"
        with self.assertRaises(ValueError):
            report_data(report)
        report = self.mac_report()
        report["scope"] = "system-packages"
        with self.assertRaises(ValueError):
            report_data(report)

    def test_mac_coverage_cannot_be_used_by_other_scopes_or_claim_completeness(self):
        report = self.mac_report()
        report["gaps"] = ["macos-homebrew"]
        with self.assertRaises(ValueError):
            report_data(report)
        report = test_agents.AgentTests.data(self)
        report["gaps"] = ["macos-installer-receipts"]
        with self.assertRaises(ValueError):
            report_data(report)

    def test_download_page_and_verified_artifacts(self):
        from .client_downloads import MACOS_ARTIFACTS

        self.login(self.admin)
        self.assertContains(self.client.get("/downloads/?organization=alpha"), "macOS")
        with TemporaryDirectory() as directory, override_settings(MACOS_CLIENT_DOWNLOAD_DIR=directory):
            url = "/downloads/macos/bearings-macos-arm64.zip"
            self.assertNotContains(self.client.get("/downloads/macos/"), url)
            self.assertEqual(self.client.get(url).status_code, 404)
            records = []
            for name in MACOS_ARTIFACTS.keys() - {"SHA256SUMS"}:
                body = ("synthetic payload for " + name).encode()
                if name == "update.json":
                    body = b'{"schema":"bearings.macos-release-envelope.v2"}'
                Path(directory, name).write_bytes(body)
                records.append(f"{hashlib.sha256(body).hexdigest()}  {name}")
            Path(directory, "SHA256SUMS").write_text("\n".join(records) + "\n")
            self.assertContains(self.client.get("/downloads/macos/"), url)
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"synthetic payload", b"".join(response.streaming_content))
            manifest = Path(directory, "update.json")
            ready = manifest.read_bytes()
            manifest.write_bytes(ready.replace(b"envelope.v2", b"envelope.v1"))
            self.assertNotContains(self.client.get("/downloads/macos/"), url)
            self.assertEqual(self.client.get(url).status_code, 404)
            manifest.write_bytes(ready.replace(b"macos-release-envelope.v2", b"macos-unsigned-envelope.v1"))
            page = self.client.get("/downloads/macos/")
            self.assertContains(page, url)
            self.assertContains(page, "no Apple Developer ID or notarization")
            Path(directory, "bearings-macos-arm64.zip").write_text("modified")
            self.assertEqual(self.client.get(url).status_code, 404)
