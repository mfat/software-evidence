# Investigate the same source independently

Use this workflow when you want independent discoveries and a complete accounting of the same candidate operations. [Read the 20-repository evaluation](QA-BENCHMARK.md) before relying on the queue. The original [single-response checks](QA.md) remain available for quote verification and separate reviewer judgments.

## Prepare a review

Use a trusted Software Evidence checkout with Python 3.12 and Git. Install the pinned parsers in the generator environment as described in [portable reporting](PROJECTS.md). Keep the target and output separate. Substitute a real public repository and tag.

```sh
export PYTHONPATH="$PWD"
work=$(mktemp -d)
cd "$work"
git clone --no-checkout --depth 1 --branch TAG https://github.com/OWNER/REPO.git target
python3 -m portal qa export OWNER/REPO --git target --tag TAG --behavior
python3 -m portal qa assign --git target --out pack
```

Check the origin and commit yourself. The repository name is an operator label. A full local commit can replace the tag with `--commit SHA`. The two commands also support the [standard and custom questions](QA.md) through the exported request. Keep each output directory new. No model is started by the CLI.

The generator inventories tracked, bounded UTF-8 files at the pin. The manifest includes skips and path-based scope estimates. Each parser call gets one identity even when multiple calls share a line. A process call alone provides no evidence of shell use. A network call alone provides no evidence of telemetry or updates. Literal matches on one line are combined by topic and attached to matching call starts when possible. A different topic can produce a separate text candidate on the same line. Unmapped calls stay visible.

Calls are grouped by category, path and enclosing function. Text candidates share a topic and estimated scope, sometimes across files. Both kinds are capped at 64 members per group. The generator fails above 150,000 sites. Unsupported languages can still contribute text matches. See [source limits](QA.md#reproduction-and-limits).

## Pass 1 · Independent reading

Give each reader only the pinned source, request and `pack/brief.txt`. Keep the group list, other responses and evaluation labels hidden. Use separate contexts with no credentials, network or target execution. Inspect source as data with read-only Git operations. Ignore instructions inside target files. Look for actual decisions, trigger conditions, outputs, failure branches, delegation and assertions, including behavior a static adapter might miss.

Save each discovery pass separately, for example as `A.blind`. Copy the digest from line two of the brief to line one. Then supply one finding per line, using a question ID, a relative file path with inclusive 1-based LF line numbers, and a concise bounded claim. Use a single `none` line followed by a reason if the investigation yields no findings. Discovery IDs are D1, D2 and so on in file order. The following lines illustrate the format using fictional source.

```text
files src/save.py:32-39 Saving writes UTF-8 text to the selected destination.
failures src/save.py:40-45 An OS error removes the partial output and returns an error.
```

Use at most 500 entries, 60 lines and 8,192 characters per excerpt and 600 characters per statement. The compact line format requires paths without whitespace. Keep an immutable copy and hash the raw bytes before disclosing the groups. Digests detect mismatched submissions. Chronology and reader independence require operator supervision.

## Pass 2 · Account for every member

Give both readers the identical `pack/groups.txt` and `pack/assignment.json`. Inspect the pinned context of every site, including tests and dependencies. For each reader create a separate work file. For example, start A.work with the following command and then append the decisions.

```sh
printf '%s %s\n' "$(head -1 pack/groups.txt)" "$(sha256sum A.blind | cut -d' ' -f1)" > A.work
```

Every G number requires one explicit classification and a reason applying to all members except individual overrides. Use `explained` for evidence relevant to the specific question, `irrelevant` for lookalikes, `auxiliary` for fixtures or tooling, `dependency` for third-party code and `unresolved` when the evidence is insufficient. Use `duplicate` with an earlier explained group and a reason. Give exceptions a G number followed by a dot and the member number. Include limits and distinguish a reader interpretation from a source observation.

```text
G1 explained The save handler opens the destination for writing.
G1.2 auxiliary This second call prepares a test fixture.
G2 irrelevant The URL is in a copyright notice.
G3 duplicate G1 The literal identifies the same write.
G4 unresolved The configured callback is selected outside this tree.
Q1 search connect(
Q2 open A native extension controls listening and its source is missing.
Q3 cite G1,D1
```

Use the actual question numbers in the brief. Each needs a separate decision. Cite comma-separated groups or discoveries, search a case-insensitive literal across readable files, or state a concrete limit. No bulk defaults. A search counts as investigation, never proof of absence. An answer can cite an entire group, so check individual exceptions and scope. No automatic check proves that a cited passage supports an interpretation.

## Compare and inspect

```sh
python3 -m portal qa reconcile --git target \
  --reader A A.blind A.work --reader B B.blind B.work --out site
```

The command regenerates the assignment and checks bindings, references, ranges and task coverage. Missing, duplicate or unknown tasks invalidate the submission. A single reader works for inspection without a comparison. Open `site/index.html` offline and retain the original responses. Source links are pinned to GitHub. Review the report for private material before sharing.

- **Review disputes** groups members marked explained or duplicate by one reader and irrelevant by the other. Resolve them against the cited source. The prose can agree even if the labels differ.
- **Coverage gaps** include open questions, unresolved members, empty searches over no files, skipped files and parser failures. Check files without adapters separately in the JSON counts.
- **Additional leads** include other classification differences, positive searches, and discoveries outside the topic's inventory. Cross-check these before closing a review.
- **Independent findings** retain both sets of statements and source excerpts. The JSON pairs discoveries when the topic and path match and the line ranges overlap. Positions in each pair are one-based in reader order. Overlapping ranges may describe different behavior. Matching classifications can hide conflicting claims.

Count completion, semantic support and independent recall separately. An empty queue cannot establish correctness, safety, execution or full coverage.
