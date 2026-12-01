// SPDX-License-Identifier: AGPL-3.0-or-later
//go:build linux || darwin

package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestMacInventoryBundleAndReceipt(t *testing.T) {
	apps := t.TempDir()
	write := func(root, relative, body string) {
		t.Helper()
		path := filepath.Join(root, relative)
		if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, []byte(body), 0600); err != nil {
			t.Fatal(err)
		}
	}
	write(apps, "Utilities/Example.app/Contents/Info.plist", `<plist><dict>
		<key>CFBundleIdentifier</key><string>com.example.App</string>
		<key>CFBundleName</key><string>Example</string>
		<key>CFBundleShortVersionString</key><string>3.2</string>
		<key>Other</key><dict><key>CFBundleIdentifier</key><string>unrelated</string></dict>
	</dict></plist>`)
	seen := map[string]component{}
	ok, err := scanMacRoot(apps, false, seen, nil)
	if !ok || err != nil || len(seen) != 1 {
		t.Fatalf("app coverage: %t %v %v", ok, err, seen)
	}
	path := filepath.Join(apps, "Utilities", "Example.app")
	key := "bundle:com.example.App:" + digest([]byte(path))
	if seen[key].Version != "3.2" || seen[key].Name != "Example" {
		t.Fatalf("wrong app observation: %+v", seen[key])
	}
	write(apps, "Broken.app/Contents/Info.plist", "invalid")
	if ok, err = scanMacRoot(apps, false, seen, nil); ok || err != nil {
		t.Fatalf("failing app must mark coverage incomplete: %t %v", ok, err)
	}
	receipts := t.TempDir()
	write(receipts, "com.example.pkg.plist", `<plist><dict>
		<key>PackageIdentifier</key><string>com.example.pkg</string>
		<key>PackageVersion</key><string>1.4</string>
	</dict></plist>`)
	ok, err = scanMacRoot(receipts, true, seen, nil)
	if !ok || err != nil || seen["receipt:com.example.pkg"].Version != "1.4" {
		t.Fatalf("wrong receipt observation: %t %v %+v", ok, err, seen)
	}
	cellar := t.TempDir()
	write(cellar, "python@3.12/3.12.1/INSTALL_RECEIPT.json", "{}")
	if err := scanHomebrew(cellar, seen); err != nil || len(seen) != 3 {
		t.Fatalf("wrong Homebrew observation: %v %+v", err, seen)
	}
}

func TestHomebrewReceiptProvenance(t *testing.T) {
	cellar := t.TempDir()
	cases := map[string]string{
		"1.2.3_4": `{"source":{"tap":"homebrew/core","tap_git_head":"1234567890123456789012345678901234567890","path":"/private/path"}}`,
		"1.2.4":   `{"source":{"tap":"other/tools"}}`,
		"1.2.5":   `{"source":{"tap":"https://example.org/private"}}`,
		"1.2.6":   `{"source":`,
	}
	for version, body := range cases {
		dir := filepath.Join(cellar, "formula", version)
		if err := os.MkdirAll(dir, 0700); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(dir, "INSTALL_RECEIPT.json"), []byte(body), 0600); err != nil {
			t.Fatal(err)
		}
	}
	seen := map[string]component{}
	if err := scanHomebrew(cellar, seen); err != nil || len(seen) != len(cases) {
		t.Fatalf("inventory failed: %v, %v", err, seen)
	}
	for _, item := range seen {
		source := item.Homebrew
		switch item.Version {
		case "1.2.3_4":
			if source == nil || source.Tap != "homebrew/core" || source.TapRevision != "1234567890123456789012345678901234567890" {
				t.Fatalf("wrong core receipt source: %+v", source)
			}
		case "1.2.4":
			if source == nil || source.Tap != "other/tools" || source.TapRevision != "" {
				t.Fatalf("wrong other tap source: %+v", source)
			}
		default:
			if source != nil {
				t.Fatalf("unexpected source: %+v", source)
			}
		}

		legacy := report{Scope: macScope, Complete: true, Components: []component{item}}
		legacy.applyCoverageCapabilities(inventoryBaseline{MacCoverage: 3})
		if legacy.Components[0].Homebrew != nil || legacy.Components[0].Version != item.Version {
			t.Fatalf("legacy receiver must retain inventory without source: %+v", legacy)
		}
		modern := report{Scope: macScope, Complete: true, Components: []component{item}}
		modern.applyCoverageCapabilities(inventoryBaseline{MacCoverage: 4})
		if modern.Components[0].Homebrew != source {
			t.Fatalf("new receiver must retain source: %+v", modern)
		}
	}
}

func TestHomebrewProvenancePreservesInventoryAtReportLimit(t *testing.T) {
	item := macComponent("brew:formula:"+strings.Repeat("a", 64), "formula", "1.2.3")
	item.Homebrew = &homebrewSource{Tap: "homebrew/core", TapRevision: strings.Repeat("b", 40)}
	snapshot := report{Scope: macScope, Complete: true}
	for range 4800 {
		snapshot.Components = append(snapshot.Components, item)
	}
	snapshot.applyCoverageCapabilities(inventoryBaseline{MacCoverage: 4})
	raw, err := snapshot.inventoryFingerprint()
	if err != nil || raw == "" || len(snapshot.Components) != 4800 || snapshot.Components[0].Homebrew != nil {
		t.Fatalf("optional provenance must not displace inventory: %v", err)
	}
}

func TestMacCoverageIdentifiesSourcesAndAcceptsMissingHomebrew(t *testing.T) {
	apps, systemApps, receipts := t.TempDir(), t.TempDir(), t.TempDir()
	missingCellar := filepath.Join(t.TempDir(), "missing")
	seen := map[string]component{}
	if gaps := macInventoryGaps(seen, apps, systemApps, receipts, []string{missingCellar}, nil); len(gaps) != 0 {
		t.Fatalf("optional Homebrew is not a gap: %v", gaps)
	}
	broken := filepath.Join(apps, "Broken.app", "Contents")
	if err := os.MkdirAll(broken, 0700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(broken, "Info.plist"), []byte("invalid"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(receipts, "com.example.pkg.plist"), []byte("invalid"), 0600); err != nil {
		t.Fatal(err)
	}
	var issues []macCoverageIssue
	gaps := macInventoryGaps(seen, apps, systemApps, receipts, []string{missingCellar}, func(issue macCoverageIssue) {
		issues = append(issues, issue)
	})
	if len(issues) != 2 || issues[0].Path != filepath.Join(apps, "Broken.app", "Contents", "Info.plist") ||
		issues[1].Source != "macos-installer-receipts" {
		t.Fatalf("unexpected local diagnostics: %v", issues)
	}
	if len(gaps) != 2 || gaps[0] != "macos-applications" || gaps[1] != "macos-installer-receipts" {
		t.Fatalf("wrong macOS coverage detail: %v", gaps)
	}
	capture := report{Scope: macScope, Gaps: &gaps}
	capture.applyCoverageCapabilities(inventoryBaseline{MacCoverage: 2})
	if capture.Gaps == nil {
		t.Fatal("capable receiver lost the source details")
	}
	capture.applyCoverageCapabilities(inventoryBaseline{Supported: true})
	if capture.Gaps != nil {
		t.Fatal("older receiver was sent unsupported source details")
	}
}

func TestMacApplicationInventoryReadsFlatAndWrappedBundles(t *testing.T) {
	apps := t.TempDir()
	add := func(relative, id string) {
		t.Helper()
		path := filepath.Join(apps, relative)
		if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
			t.Fatal(err)
		}
		data := "<plist><dict><key>CFBundleIdentifier</key><string>" + id + "</string></dict></plist>"
		if err := os.WriteFile(path, []byte(data), 0600); err != nil {
			t.Fatal(err)
		}
	}
	add("Flat.app/Info.plist", "com.example.flat")
	add("Wrapper.app/Wrapper/Mobile.app/Info.plist", "com.example.mobile")
	add("Linked.app/Wrapper/Linked.app/Contents/Info.plist", "com.example.linked")
	if err := os.Symlink("Wrapper/Linked.app", filepath.Join(apps, "Linked.app", "WrappedBundle")); err != nil {
		t.Fatal(err)
	}
	add("Alias.app/Wrapper/Mobile.app/Info.plist", "com.example.alias")
	if err := os.Symlink("Wrapper/Mobile.app/Info.plist", filepath.Join(apps, "Alias.app", "Info.plist")); err != nil {
		t.Fatal(err)
	}
	seen := map[string]component{}
	if complete, err := scanMacRoot(apps, false, seen, nil); err != nil || !complete {
		t.Fatalf("valid alternate layout was skipped: %t %v", complete, err)
	}
	for bundle, id := range map[string]string{"Flat.app": "flat", "Wrapper.app": "mobile", "Linked.app": "linked", "Alias.app": "alias"} {
		key := "bundle:com.example." + id + ":" + digest([]byte(filepath.Join(apps, bundle)))
		if seen[key].Name != "com.example."+id {
			t.Fatalf("no observation for %s", bundle)
		}
	}
	if err := os.Mkdir(filepath.Join(apps, "OutOfBundle.app"), 0700); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink("../Flat.app", filepath.Join(apps, "OutOfBundle.app", "WrappedBundle")); err != nil {
		t.Fatal(err)
	}
	if complete, err := scanMacRoot(apps, false, seen, nil); err != nil || complete || len(seen) != 4 {
		t.Fatalf("accepted a wrapped bundle outside the app directory: %t %v %+v", complete, err, seen)
	}
}

func TestMacPlistRetainsUnambiguousFieldsAfterDuplicates(t *testing.T) {
	info, err := plistInfo([]byte(`<plist><dict>
		<key>CFBundleIdentifier</key><string>com.example.app</string>
		<key>CFBundleIdentifier</key><string>com.example.app</string>
		<key>CFBundleName</key><string>Example</string>
		<key>CFBundleVersion</key><string>1</string>
		<key>CFBundleVersion</key><string>2</string>
		<key>CFBundleVersion</key><string>1</string>
	</dict></plist>`))
	if err != nil || info["CFBundleIdentifier"] != "com.example.app" || info["CFBundleName"] != "Example" || info["CFBundleVersion"] != "" {
		t.Fatalf("unambiguous fields lost or conflicting version accepted: %v %v", info, err)
	}
	info, err = plistInfo([]byte(`<plist><dict>
		<key>CFBundleIdentifier</key><string>com.example.first</string>
		<key>CFBundleIdentifier</key><string>com.example.second</string>
	</dict></plist>`))
	if err != nil || info["CFBundleIdentifier"] != "" {
		t.Fatalf("selected a conflicting bundle identity: %v %v", info, err)
	}
}

func TestMacUnresolvedBundlesDoNotMaskReadFailures(t *testing.T) {
	apps := t.TempDir()
	contents := filepath.Join(apps, "Unidentified.app", "Contents")
	if err := os.MkdirAll(contents, 0700); err != nil {
		t.Fatal(err)
	}
	plist := `<plist><dict><key>CFBundleName</key><string>Observed name</string><key>CFBundleVersion</key><string>5.4</string></dict></plist>`
	if err := os.WriteFile(filepath.Join(contents, "Info.plist"), []byte(plist), 0600); err != nil {
		t.Fatal(err)
	}
	directory := filepath.Join(apps, "Leftover.app")
	if err := os.Mkdir(directory, 0700); err != nil {
		t.Fatal(err)
	}
	seen := map[string]component{}
	notes := 0
	complete, err := scanMacRoot(apps, false, seen, func(_ string, _ error, note bool) {
		if note {
			notes++
		}
	})
	if err != nil || !complete || notes != 2 || len(seen) != 2 {
		t.Fatalf("enumerated apps should preserve two notes without a read failure: %t %v %d", complete, err, notes)
	}
	unknown := seen["unidentified:"+digest([]byte(filepath.Join(apps, "Unidentified.app")))]
	leftover := seen["directory:"+digest([]byte(directory))]
	if unknown.Name != "Observed name" || unknown.Version != "5.4" || leftover.Version != "" {
		t.Fatalf("wrong metadata for unresolved apps: %+v, %+v", unknown, leftover)
	}
	for version := 0; version <= 2; version++ {
		gaps := []string{}
		snapshot := report{Scope: macScope, Complete: true, Gaps: &gaps, Components: []component{unknown, leftover}}
		snapshot.applyCoverageCapabilities(inventoryBaseline{MacCoverage: version})
		if version == 2 {
			if !snapshot.Complete || len(snapshot.Components) != 2 {
				t.Fatalf("current publisher lost unresolved observations: %+v", snapshot)
			}
		} else if snapshot.Complete || len(snapshot.Components) != 0 || (version == 0) != (snapshot.Gaps == nil) {
			t.Fatalf("downgrade falsely reported complete coverage: %+v", snapshot)
		}
	}
}

func TestMacUpdateEvidenceRequiresRecognizableOutput(t *testing.T) {
	raw := "Software Update Tool\nFinding available software\n* Label: macOS Example 15.4-24E1\n Title: macOS Example, Version: 15.4, Size: 123K, Recommended: YES"
	apple, err := appleUpdateItems(raw)
	if err != nil || len(apple) != 1 || apple[0].Available != "15.4" {
		t.Fatalf("unexpected Apple evidence: %v %v", apple, err)
	}
	if items, err := appleUpdateItems("No new software available."); err != nil || len(items) != 0 {
		t.Fatalf("unexpected Apple empty result: %v %v", items, err)
	}
	for _, incomplete := range []string{"", "Finding available software", "* Label: interrupted", raw + "\nNo new software available."} {
		if _, err := appleUpdateItems(incomplete); err == nil {
			t.Fatalf("accepted incomplete or contradictory output: %q", incomplete)
		}
	}
	brew, err := brewUpdateItems([]byte(`{"formulae":[{"name":"python@3.13","installed_versions":["3.13.0"],"current_version":"3.13.1"}],"casks":[]}`), "")
	if err != nil || len(brew) != 1 || brew[0].Installed != "3.13.0" || brew[0].Available != "3.13.1" {
		t.Fatalf("unexpected Homebrew evidence: %v %v", brew, err)
	}
	if _, err := brewUpdateItems([]byte(`{"casks":[]}`), ""); err == nil {
		t.Fatal("absence of formulae result was treated as success")
	}
}
