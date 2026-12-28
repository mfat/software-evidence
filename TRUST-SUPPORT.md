# TRUST.md support

[SSH Pilot declaration](https://mfat.github.io/software-evidence/sshpilot/trust.md) · [Flickterm declaration](https://mfat.github.io/software-evidence/flickterm/trust.md)

The live workflow uses [data/publishers.json](data/publishers.json) for both projects. These are self-published declarations with automated checks. The publisher has not specified a separate declaration license, so the license field is NOASSERTION. The date records the automated declaration review. Automatic refreshes update the observation timestamps independently. See [DEPLOY.md](DEPLOY.md) to reproduce a public build.

Each app gets a separate `<project>/trust.md`. A reader can open the project index, follow one subject to a claim page and compare the SHA-256 of the downloaded JSON record with the subject’s digest. The index and records have content-addressed URLs. Check the linked source revision separately.

A build without a publisher profile runs offline using the Python standard library. It produces **DO NOT PUBLISH** examples with `example.invalid` addresses, a placeholder publisher, license and date. Even these examples can pass format validation. A clean validation result cannot authenticate the publisher or establish that an app is secure.

## Check the format locally

From the project directory, create a virtual environment for the optional reference validator. Package installation requires package access or a local wheel cache. The checks themselves use local files.

On Linux and macOS, run

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install PyYAML 'jsonschema[format]'
python3 -m portal build --out preview
python3 -m portal verify --site preview --trust
```

On Windows PowerShell, run

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install PyYAML 'jsonschema[format]'
.\.venv\Scripts\python.exe -m portal build --out preview
.\.venv\Scripts\python.exe -m portal verify --site preview --trust
```

## Supply publisher details

Maintain `data/publishers.json` with a profile for **every** project. This partial example illustrates the fields for `sshpilot`. Add a sibling `flickterm` object with the same fields and its own accurate values. Replace the example URL and every placeholder. The profile becomes public metadata, so use only information appropriate for publication.

```json
{
  "sshpilot": {
    "base_url": "https://example.invalid/evidence",
    "license": "REPLACE with the declaration license",
    "last_reviewed": "REPLACE with YYYY-MM-DD",
    "produced_by": {
      "humans": [{"name": "REPLACE with publisher name", "role": "publisher"}],
      "agents": [{"name": "REPLACE with actual agent", "role": "REPLACE with contribution", "oversight": "REPLACE"}]
    },
    "governance": {
      "source_of_truth": "REPLACE with the authoritative evidence location",
      "no_fabricated_citations": true,
      "review_policy": "REPLACE with the actual review process",
      "correction_policy": "REPLACE with how errors are reported and corrected",
      "conflict_of_interest": "REPLACE with interests or relationships to disclose"
    }
  }
}
```

- `base_url` is the public HTTPS location above the app directories. Include any GitHub Pages prefix. A base ending in `/evidence` produces a companion path beginning `/evidence/sshpilot/indexes/`.
- Choose a license for the declaration itself. Supply the date its contents were last reviewed. Rebuilding leaves that date alone.
- A named person can take responsibility for publication without performing an application audit. Include each contributing agent and its actual oversight level, one of `none`, `automated`, `human-in-the-loop` or `human-reviewed`. Use an empty list only when no agent contributed.
- Confirm the citation policy and describe any limits on review. Every generated declaration has `assessments: []`. The five required support bands are definitions. The exporter assigns no scores.

Build and check the local output with the activated environment. On Windows, substitute `.\.venv\Scripts\python.exe` for `python3`.

```sh
python3 -m portal build --profiles data/publishers.json --out public
python3 -m portal verify --site public --trust
```

These commands do not deploy anything. Confirm the publisher details, license, real host and URL prefix before making the files public. If an app already has a `TRUST.md`, compare it against the generated file and preserve existing assessments.

## Compatibility and limits

The adapter targets the experimental [Neuronautix/TRUST.md v0.4.0-rc.1](https://github.com/Neuronautix/TRUST.md/tree/354beab9732bc72e357507c3a3f4b2f67b3cfced). The [reference validator](vendor/trust-md/tools/validate.py) and [v0.4 schema](vendor/trust-md/schema/v0.4/trust.schema.json) retain their [Apache 2.0 license](vendor/trust-md/LICENSE) and [citation](vendor/trust-md/CITATION.cff). Keep their original bytes, including line endings. The adapter checks their SHA-256 digests before validation.

The extra check accepts generated v0.4 declarations up to 1 MiB and invokes the validator in isolated Python mode with a 15-second timeout. Errors, warnings and notices all fail the check. The validator never needs to download a linked record. This version exports unassessed records only. It offers no import, assessment migration, remote link checking or publisher authentication.
