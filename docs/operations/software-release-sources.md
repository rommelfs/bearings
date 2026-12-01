# Public software release sources

The catalog maps an exact, versionless inventory product identifier to a
reviewed public release source, a public CVE catalog identity, or both. One mapping is reused by every installation
with that identifier. Software names alone never select a remote source.
Mappings and release observations are public metadata. The worker sends no
installed versions, machine details, organization data or unresolved bundle IDs
to the release providers.

Migration 0085 installs starter entries for 86Box, 1Password for Mac,
1Password for Safari and 3DMark. An operator can add more in **Bearings
administration → Software release sources** or through a reviewed JSON
manifest. Supported locators are a GitHub owner/repository, a Homebrew cask
token and a US Mac App Store listing ID. The App Store response must match
both the listing ID and bundle ID.

```json
[
  {
    "identifier": "pkg:generic/macos-bundle/net.86Box.86Box",
    "adapter": "github",
    "locator": "86Box/86Box"
  }
]
```

Validate first, then apply the same manifest:

```sh
./deploy/ubuntu24/manage.py import_software_release_sources ./reviewed-sources.json
./deploy/ubuntu24/manage.py import_software_release_sources ./reviewed-sources.json --apply
```

An existing mapping with different source details requires separate operator
review. An identical existing mapping retains its cached evidence and enabled
setting. To include a CVE identity, provide both `cve_vendor` and `cve_product` as
exact keys from the public CVE catalog. Optionally add `cve_profile`
(`numeric` or `numeric_v`) after checking that the vendor's published
version rules use that format. For a CVE-only mapping, omit `adapter` and
`locator`. During automatic enrollment, Bearings reuses the reviewed
identity for matching products without an existing watch. Linux distribution
packages and recognized operating-system and Windows registry identities
continue to use their dedicated rules. Organization administrators can
inspect or pause enrolled watches under **Automatic CVE discovery**.
A product with no reliable mapping remains an explicit coverage gap.

The worker checks up to two due sources at a time, and only sources used in
active software inventory. The interval is 12 hours. Failed or older-than-36-
hours checks have an explicit unavailable status; previous successful values
are retained. For a manually triggered refresh of up to 20 due sources:

```sh
./deploy/ubuntu24/manage.py sync_software_releases --limit 20
```

Custom outbound/proxy allowlists must permit the configured adapters'
`api.github.com`, `formulae.brew.sh`, or `itunes.apple.com` destinations.
TLS, bounded responses, timeouts and redirect refusal use the shared
connector. A public release alone does not establish a host-compatible
upgrade or vulnerability applicability.
