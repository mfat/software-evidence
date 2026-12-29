# Optional TRUST.md declarations

[SSH Pilot declaration](https://mfat.github.io/software-evidence/sshpilot/trust.md) · [Flickterm declaration](https://mfat.github.io/software-evidence/flickterm/trust.md) · [Third-party notices](THIRD-PARTY.md)

Both build commands omit declarations by default. Registration, source discovery, tests and agent replies cannot authorize publication. A publisher opts in by supplying a profile. Every generated declaration has `assessments: []`. The support bands in the file define terms. They give the application no rating.

## Try the export without publishing

Use Python 3.12 and Git. The default source-only build needs no extra packages. For the optional validator, run these commands from the generator root.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install --only-binary=:all: -r requirements-publish.txt
python3 -B -m tools.declaration_trial
```

On Windows, create the environment with `py -3 -m venv .venv` and use `.\.venv\Scripts\python.exe` for the remaining Python commands. After package installation the [trial](tools/declaration_trial.py) runs offline. It creates a temporary Git repository with two commits and a fictional publisher. It checks the default build, exports one declaration, verifies the files against a separate profile and manifest digest, and repeats the scans with local Git. It also checks that eight altered copies fail after the catalog and manifest hashes are recalculated. The temporary site is removed. Fresh observation times change the output digests.

## Create a publisher profile

[Register your repository](PROJECTS.md#try-one-public-repository) first. Save a separate JSON file such as `my-publishers.json` outside the generated site. Use the registration ID as the key. Include only the projects you want to declare. Unknown IDs, empty maps and incomplete profiles fail. The following template deliberately fails until you replace the example URL, project ID, date and every placeholder.

```json
{
  "your-project-id": {
    "base_url": "https://example.invalid/evidence",
    "license": "NOASSERTION",
    "last_reviewed": "REPLACE with YYYY-MM-DD",
    "produced_by": {
      "humans": [{"name": "REPLACE with publisher name", "role": "publisher"}],
      "agents": [{"name": "REPLACE with agent name", "role": "REPLACE with contribution", "oversight": "REPLACE"}]
    },
    "governance": {
      "source_of_truth": "REPLACE with the authoritative evidence location",
      "no_fabricated_citations": true,
      "review_policy": "REPLACE with what was checked and by whom",
      "correction_policy": "REPLACE with how errors are reported and corrected",
      "conflict_of_interest": "REPLACE with interests or relationships to disclose"
    }
  }
}
```

- The profile is public. Use an HTTPS base above the project directories, including the GitHub Pages prefix. If the site is served under `/evidence/` and the project ID is `reader`, the declaration belongs at `/evidence/reader/trust.md`. The generator constructs links without visiting them.
- The license field applies to the declaration alone. Use `NOASSERTION` if no separate terms are specified. The generator, the reference validator and the upstream software each have separate distribution terms.
- Record the actual review date. A refresh leaves it unchanged. Name at least one responsible human publisher. Describe automated checks and any limits on human review accurately. List contributing agents with oversight of `none`, `automated`, `human-in-the-loop` or `human-reviewed`. Use an empty agent list only if no agent contributed.
- Confirm the citation policy. Check every value before sharing the output. The exporter rejects common placeholders and reserved example hosts. It cannot tell whether a name, governance statement or license assertion is true.

## Build and check a standalone site

After preparing the registry and publisher file, run the following commands. Keep the printed `manifest_sha256` separately. Substitute that value for `SAVED_DIGEST` in the check.

```sh
python3 -m portal projects build --registry my-projects --fetch --out site --profiles my-publishers.json
python3 -m portal projects check --registry my-projects --site site --profiles my-publishers.json --expected SAVED_DIGEST --replay
```

For an offline replay replace `--fetch` in the build with `--git ID=PATH` for each registered clone, and supply those same arguments alongside `--replay` in the check. In the [standalone workflow](examples/repository-pages.yml), install the validator dependencies in the build job and pass the same reviewed profile path to both commands if you opt in. The example workflow leaves export off.

The site catalog lists each exported `trust.md` beside its `report.json`. One subject identifies the complete report bytes for the release and comparison commit. The source scanner continues to record `declaration: not_issued` because the publisher adds a separate file after the scan. Separate behavior results and agent requests are outside that subject.

Check the registry and profile from a trusted source independent of the downloaded site. The verifier requires the same set of declared projects, regenerates the complete files and compares every byte. A successful check shows publisher, URL and report digest matches under `declarations`. A separate manifest pin detects replacement of an entire consistent site. Git replay checks source contents. Neither a matching hash nor a format check authenticates a publisher, proves independence or establishes application safety.

## Reproduce the curated publication

The [live workflow](.github/workflows/pages.yml) explicitly opts in with [the two reference profiles](data/publishers.json). This mode requires a profile for **every curated project**. SSH Pilot and Flickterm use `NOASSERTION`. Each subject links a claim page to a digest-addressed JSON record. The companion points to the project index. The [archive](ARCHITECTURE.md) belongs to that reference publication.

```sh
python3 -m portal build --profiles data/publishers.json --out public
python3 -m portal verify --site public --trust --profiles data/publishers.json
```

With only `--trust`, verification checks format and internal consistency and reports `publisher_profile: not_supplied`. The production `--published` check requires the configured publisher profiles and archive heads. The default build omits the declarations and associated history. The older `--no-trust` flag still works. Rebuild old placeholder previews before verifying them.

## Compatibility

The adapter targets the experimental [Neuronautix/TRUST.md v0.4.0-rc.1](https://github.com/Neuronautix/TRUST.md/tree/354beab9732bc72e357507c3a3f4b2f67b3cfced). It checks the pinned [reference validator](vendor/trust-md/tools/validate.py) and [schema](vendor/trust-md/schema/v0.4/trust.schema.json) before running the validator in isolated Python mode. Keep their [license](vendor/trust-md/LICENSE), [citation](vendor/trust-md/CITATION.cff) and original bytes intact.

The checker accepts generated v0.4 declarations up to 1 MiB. Duplicate keys, aliases, custom tags, other versions and nonempty assessments fail. A timeout after 15 seconds, any error, warning or notice also fails. These commands do not deploy anything, check remote availability, import an existing declaration or migrate assessments. Preserve existing publisher files before configuring a new output directory.
