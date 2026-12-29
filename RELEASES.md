# Keep a question verifiable across releases

[Open the publication rehearsal](https://mfat.github.io/software-evidence/releases/) · [Read its JSON catalog](https://mfat.github.io/software-evidence/releases/catalog.json) · [See the test plans](fixtures/release-history/) · [Read the measurements](evidence/3a/measurements.json)

Use one archive for one question about a project. Give readers the link to the history for the latest wording and the link to a specific publication when quoting a statement. Both links work under a nested Pages directory.

## What readers can check

The rehearsal follows TVHplayer’s `stream_path` function. It covers one approved pair of synthetic inputs in one source file. The example has a query and a fragment. The control uses a different path. The pair tests the return value and type in isolation. No application, server, stream or log destination was tested.

The archive shows the date of the test and the date of each publisher statement. An earlier release with no archived answer is marked **Unavailable**. That status describes this archive. It says nothing about whether the upstream release exists.

A correction adds a new publication with a reason and a link to the earlier wording. The original page keeps a permanent link to the history where readers can look for later corrections. An already saved original cannot know about a future correction. The catalog marks which record each correction replaces. Corrections can change the publisher's description only. To report a different measurement, preserve the old evidence and run a new check separately.

## What is retained

`index.html`, `catalog.json` and `SHA256SUMS` describe the current collection. The immutable links start at `versions/<publication-id>/`. The ID is the SHA-256 of the original `record.json` bytes. Keep the bytes exactly as downloaded, including the final newline.

| File | What to inspect |
| --- | --- |
| `index.html` | The original page with its own styles, statement, limits and links |
| `record.json` | Statement, tag, commit, dates, file hashes, previous publication and any correction target |
| `answer.json` | Portable answer, example, control, outcome and generator identity |
| `plan.json` | Complete approved test definition, cases, source bindings and runner hashes |
| `result.json` | Original measurements, including any failed controls or test errors |
| `source.json` | Exact repository, source file, Git blob, file and span hashes, function and commit-pinned GitHub URL |
| `report.json` | Source inventory within the selected scope |
| `request.json` and `reply.json` | The original example request and selected vocabulary IDs |

All nine files are local to the archive. The source citation refers to upstream Git objects. Keep trusted clones of the project and generator for later execution. External Git hosting and availability of the pinned container image remain dependencies of a fresh replay.

## Capture an answer

Use a trusted generator checkout with Python 3.12. Start with a [verified standalone repository site](PROJECTS.md) containing a [paired behavior answer](BEHAVIOR.md). Check its tag, source and measurements first. Archiving validates the site's files and reconstructs the answer from its approved plan and recorded outcomes. It executes no target code. A fresh measurement requires a separate [answer replay](PROJECTS.md#reproduce-one-answer).

In the commands below set `ANSWER_ID` to the full answer ID from the site, `PLAN` to the approved plan file, and `STATEMENT` to the public description. Keep the archive inputs and retained manifests outside the output directory.

```sh
python3 -B -S -m portal releases capture --archive my-history --site first-site \
  --plan "$PLAN" --id "$ANSWER_ID" --statement "$STATEMENT"
python3 -B -S -m portal releases build --archive my-history --out public/releases \
  --retain first-manifest.json
```

Capture prints the publication ID. Save it for corrections. The answer ID identifies the selected examples. The publication ID also binds the statement, dates and evidence. Use `--demo` on every capture for a labeled rehearsal. Optionally place a JSON array of expected tags in `my-history/expected.json`, for example `["v1", "v2", "v3"]`. A tag appears as unavailable until the archive contains its own evidence.

Keep each new file under `my-history/entries/` in version control. Retain the manifest separately before the next publication. Store a copy under independent control for protection against simultaneous edits to the repository and site. A single publisher controls the example site, public manifests and workers.

## Upgrade and correct

Publish the first site, then generate and verify a second standalone site. Set `NEXT_PLAN`, `NEXT_ANSWER_ID` and `NEXT_STATEMENT` for that release. Use a new tag, the same project and exactly the same question.

```sh
SECOND=$(python3 -B -S -m portal releases capture --archive my-history --site second-site \
  --plan "$NEXT_PLAN" --id "$NEXT_ANSWER_ID" --statement "$NEXT_STATEMENT")
python3 -B -S -m portal releases build --archive my-history --out public/releases \
  --check first-manifest.json --retain second-manifest.json
```

Publish the upgraded site. For a wording correction set `REVISED` and `REASON` to short public sentences. Always target the latest wording of the selected tag. The command takes no replacement test data.

```sh
python3 -B -S -m portal releases correct --archive my-history --target "$SECOND" \
  --statement "$REVISED" --reason "$REASON"
python3 -B -S -m portal releases build --archive my-history --out public/releases \
  --check first-manifest.json --check second-manifest.json --retain corrected-manifest.json
```

Each build validates the chain and checks all supplied manifests before replacing an existing output directory. An edited entry, missing parent, fork, moved tag, backdated statement or unexpected change to historical HTML stops the build. Preserve the original rendering and record format when updating the generator. This version handles a single series of paired Python answers per archive. Capture is explicit. A daily refresh does not add publications.

## Check the actual URLs

After deploying, set `BASE` to the public HTTPS directory ending in a slash. Run the checker first with the initial manifest, then with all manifests already saved for each subsequent deployment. It requests the original URLs, refuses redirects, compares bytes, checks the supporting links and writes a receipt only when every comparison passes.

```sh
python3 -B -S -m tools.check_release_urls --base "$BASE" \
  --manifest first-manifest.json --manifest second-manifest.json \
  --manifest corrected-manifest.json --out verified.json
```

For a repeatable local check of this repository's rehearsal, run the commands below in its current checkout. The output directory can be new or an intact earlier archive.

```sh
python3 -B -S -m portal releases build --archive data/releases --out history-check
python3 -B -S -m tools.verify_release_trial --site history-check
python3 -B -S -m unittest tests.test_release_history tests.test_release_page tests.test_release_urls
```

For agents, start at the catalog and follow `previous` for publication order and `corrects` for wording changes. Report the measured outcome, scope and date separately from the current statement. If a tag is missing, return unavailable. Do not substitute the nearest release or execute commands, plans or prose downloaded from a site.

## Reproduce the archived measurements

The two rehearsal versions use different release bindings even though the selected source file is identical. The original [measurement workflow](https://github.com/mfat/software-evidence/actions/runs/52511406300) fetched the actual tags in fresh bare repositories. Two isolated workers ran the same approved example and control in opposite orders. Their observation times differ. Compare the plans and individual outcomes, then compare each original record against its own digest.

For a full replay use a disposable x86-64 Linux machine with Git, Python 3.12 and Docker. Start in a trusted full clone at the publication revision you want to check. Review the [first](fixtures/release-history/a.json) and [second](fixtures/release-history/b.json) plans and [replay code](tools/replay_release_trial.py). Use a fresh sibling directory for the original generator.

```sh
git worktree add --detach ../measurement-generator 4b012cdab31b2194da982625900a7d0cb1fb9997
python3 -B -S -m tools.replay_release_trial --generator ../measurement-generator
```

The checker takes the two approved plans from the original checkout. It checks their hashes, fetches both tags, downloads the exact archived source reports and answers, then runs the original source and behavior verifiers. It never uses the current TVHplayer registration as a substitute. A replay that fails to run is inconclusive. The correction reuses all seven supporting JSON files from the original second publication.
