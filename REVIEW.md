# Review a release

See [review/10 discovery and reproduction](DISCOVERY.md) for action paths, reverse lookups, components, supplied jobs and the instrumented upload trial. Use review/2 instructions below for historical reports. The event reference format remains available in review/10. See [portable analysis and independent measurements](PHASE14.md) and [Python holdout results](PHASE15.md).

Start with a concrete question. Open the repository directory and choose **Review features and tests**. Search for a control, method or file. No account or model is needed. The downloaded pages work offline. Links to GitHub need a network connection.

For a new repository, use the [registration guide](PROJECTS.md). A first preview needs Git and Python 3.12.

```sh
python3 -m portal projects add OWNER/REPO --registry my-projects --out preview
python3 -m portal projects check --registry my-projects --site preview --replay
```

Open `preview/index.html`. The scanner reads Git objects without importing the application, installing its dependencies or executing its tests. The scope is tagged Python and C source. Tests and dependency filenames are indexed separately across the repository. Inspect filenames, symbols and profile text before publication. The older onboarding trial retains its minimal set of pages.

## Is the SFTP upload button tested?

Open SSH Pilot v6.6.10 and search for **SFTP upload**. Choose the single-file workflow. There are three distinct questions.

| Question | What the pinned source supports |
| --- | --- |
| Which control starts the action? | The [arrow binding](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/file_manager_window.py#L1345) delegates to a [dynamic pane action](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/file_manager/pane.py#L3120-L3137). Upload depends on state. |
| Does a test exercise the upload handler? | [The test source](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/tests/test_file_manager_ui_i18n.py#L198-L231) directly calls the handler with a mock signal emitter. Its assertions check the operation, paths, destination and translated feedback. The report does not establish whether this test ran. |
| Did a real click transfer the correct bytes? | **Unverified.** The source walkthrough follows a proposed route through the daemon, [remote rename](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/daemon/transfer_runtime.py#L1967) and completion callback. This needs an interaction test with an independent remote observation. |

A useful control would deliberately disconnect the button while leaving the handler intact. A test that calls the handler directly could still pass. A real interaction test should fail. Keep the source checks and both test results visible.

## What the interface can establish

| View | Evidence and limits |
| --- | --- |
| Workflows | The editable profile supplies intent, criteria, step descriptions and order. Each step must resolve to a unique named definition containing its line in the pinned release. This checks locations. The causal relationship, actual execution and correctness of the prose still require review. |
| Controls and functions | Python AST and C tokens expose definitions and selected GTK, GLib and Qt registrations, including some lambdas and action helpers. Follow local candidate calls and simple direct imports from top-level Python files one at a time. Source order can differ from execution order. Dynamic dispatch, aliases, inheritance, generated code, inactive branches, macros and nested callbacks can produce omissions or false links. |
| Outside workflows | A registration lacks a matching exact reference or unique legacy step. This can reveal missing criteria. A single line may create many controls. A feature can have many entry points or none of the supported signals. |
| Test evidence | Test bodies contain a call with the same final identifier. These are leads. Receiver type and assertions require inspection. No matching name leaves execution unknown. Isolated behavior results require the validated release file, function and span. Failures and errors remain visible. |
| Risks | Inspect explicit shell requests, command string APIs, supplied SARIF locations and grouped system operations. Review actual inputs, authorization, error handling and downstream effects. Dependency files point to follow-up work on origins, licensing and vulnerabilities. No score or clean bill of health is issued. |
| Design | A rule checks a required or forbidden call spelling in one file, directory or the selected roots. A match cannot prove architectural compliance. Unread or absent scope is incomplete. A forbidden hit remains visible even in an incomplete scope. |
| Duplication | Compare Python AST bodies after removing a leading docstring or C tokens after skipping comments and preprocessor lines. Both require a span of at least five lines. Python needs three body statements and C needs a token offset of at least 24 from opening to closing brace. Names and literals affect equality. Check surrounding contracts before extracting a helper. |
| Test changes | Compare conventional test filenames and blobs from the release and the second revision. A rename may look like a removal and an addition. Skip and expected-failure markers describe source, including conditional markers. Check actual test logs to distinguish outcomes. |

The release index excludes test and dependency files from the function browser. Test inputs include Python, C and headers under test or tests directories, common test filename prefixes and suffixes. Helpers in these files can appear. Virtual environments and dependency caches are excluded. The bounded Git reader limits file size, count and total bytes for each pass. See [the scanner](portal/review_scan.py) for exact patterns. Existing source inventories, cross-file path queries, behavior tests, agent proposals, history, replay and declarations retain their separate meanings.

## Set goals and acceptance criteria

1. Open **Edit a project profile locally**. Adjust the goal, workflow titles and criteria. Enter one observable criterion per line. Include success, cancellation and a failure case where applicable.
2. Use **Review unassigned controls** to inspect possible additions. A resolved control inside a function can seed a workflow draft. Replace the suggested handler definition line with an executable body line before using per-test coverage.
3. Save the draft in a trusted directory such as `my-reviews/PROJECT.json`. The filename must use the registered ID. Saving a draft leaves the open page unchanged. Edit the JSON to refine steps and design rules. Review the diff before applying it. Use [the three sample profiles](data/reviews/) as examples.
4. Rebuild and compare with your trusted files.

```sh
python3 -m portal projects build --registry my-projects --reviews my-reviews --fetch --out preview
python3 -m portal projects check --registry my-projects --reviews my-reviews --site preview --replay
```

The standard registry reads matching profiles from `data/reviews`. Other registries need an explicit `--reviews` directory. A project without a profile shows detected operations and leaves its purpose open. Source code alone cannot establish its intended purpose. A changed release must have a newly checked profile or retire the old one. A different commit is rejected.

Each step is a four-element array of repository path, qualified function name, one-based line and explanation. Decisions have a title, scope, mode (`require` or `forbid`) and symbol. Use `.` for the entire selected scope. The check compares literal call spellings in function bodies plus symbols recognized by the existing system-call inventory. Avoid rules that presume full data flow. Use [the path checker](PYTHON-PATHS.md) for supported parameter-to-argument questions.

## Bring existing test and scanner results

This is optional. Generate inputs in a trusted, isolated test or scanner job on the exact registered commit. Keep the raw files and job provenance outside the site. The portal does not run commands from a project. Prefer the project's established tools. For a pytest suite already using pytest-cov, request per-test contexts with `--cov-context=test` and export `coverage json --show-contexts` from the repository root. A coverage run alone has no assertion verdict.

Place these files together in a separate input directory. Substitute the registered ID for `PROJECT`.

| File | Contents |
| --- | --- |
| `PROJECT.coverage.json` | coverage.py JSON with repository-relative paths, executed and missing lines. Contexts are optional. |
| `PROJECT.sarif.json` | SARIF 2.1.0, for example a CodeQL result. The importer uses the first physical location with an exact repository-relative URI, a line and a rule ID. It counts omitted results, including suppressions and unsupported locations. |
| `PROJECT.json` | A manifest from the trusted job containing `repo` and `commit` plus the SHA-256 of each supplied file under `coverage` or `sarif`. Omit unused keys. |

Example manifest shape, with placeholders to replace from the producing job.

```json
{
  "repo": "OWNER/REPO",
  "commit": "FULL_TAGGED_COMMIT",
  "coverage": "SHA256_OF_THE_COVERAGE_JSON_BYTES",
  "sarif": "SHA256_OF_THE_SARIF_BYTES"
}
```

Add `--artifacts my-inputs` to both the build and check commands above. The checker requires the original inputs when results are present. Wrong revisions, different bytes, conflicting hit and miss lines and out-of-range source locations stop the check. Preserve a separately obtained digest of the site inventory too. A publisher can still mislabel an external run. Verify provenance independently.

Coverage highlights exact step lines. A shared context means the same pytest-style name ending in `|run` appears at every selected step. It cannot establish step order, a real UI interaction or a passing test. The public projection omits raw contexts and SARIF messages. Tool and rule IDs, filenames, locations and line coverage are public. Review them before publication. An unavailable scanner, an incomplete scan or zero imported results cannot establish safety.

## Replay and acceptance checks

The full `projects verify` command on the review page re-reads Git and regenerates source observations. The profile remains a supplied input. External artifacts are explicitly marked `not_replayed`. For trusted profile and artifact comparison, use `projects check` with those inputs. An individual `--id` replay covers only the selected source call.

Reproduce the three sample pages with clones containing the registered tags. Use a detached checkout of each tag to make the local comparison revision equal the release. The combined architecture scan also needs the historical branch objects from `data/snapshot.json`.

```sh
python3 -m unittest discover
python3 -m portal projects build --paths data/paths --out review-output \
  --git sshpilot=../sshpilot --git flickterm=../flickterm --git tvhplayer=../tvhplayer
python3 -m portal projects check --paths data/paths --site review-output --replay \
  --git sshpilot=../sshpilot --git flickterm=../flickterm --git tvhplayer=../tvhplayer
python3 -m tools.check_reader_privacy --site review-output
python3 -m tools.check_review --site review-output
```

The last command is a development check with Playwright and Chromium. Use `--chromium PATH` for a local executable. It tests both widths with scripting enabled and disabled, including offline walkthroughs and a round trip of a local profile draft when scripting is available.

## Original review acceptance targets

1. Record a real button interaction, its handler, the downstream operation and an independent assertion in one isolated test. Bind a pass, a failure and a disconnected-control negative example to the same release, test identity, environment and runner. A handler-only test must never receive workflow credit.
2. Compare discovered controls against a manually enumerated sample of GTK, Qt and C screens. Record misses, false links and unresolved callbacks. Add support only with lookalikes and negative fixtures.
3. Ingest dependency and scanner job completion records alongside results. Keep unavailable tools, partial runs, suppressed findings and confirmed issues distinct. Rehearse the expanded publication before a release decision.

The [GitHub review guide](https://docs.github.com/en/copilot/tutorials/review-ai-generated-code) informed the questions about behavior, intent, quality, dependencies and missing tests. The product's evidence comes from the named inputs for each revision.

## Exact control references in review/2

A feature can include an optional `event_refs` object. Keys are zero-based step indices as decimal strings. The value is the full `event-v1-` identifier displayed for that registration. The draft editor supplies this field for new controls. Only explicitly named events count for that feature when this object is present. The validator checks the step location and recomputes identifiers from the release commit, source location, registration and candidate target. Run Git replay to verify the source itself. Refresh references after changing the revision or target index.

Legacy features omit this field. A step at a unique registration line counts as a legacy match. If multiple registrations share the line, all stay outside workflows until individually selected. Counts appear above the workflow editor. Use the original generator to replay review/1 archives, including [d082af1](https://github.com/mfat/software-evidence/tree/d082af1ded502153c0e04e63591aad7f6ef02acf) for the initial preview.

Call spans parallel the call list, and event spans are on individual records. Each span holds the zero-based start byte column, one-based end line and exclusive end byte column in normalized UTF-8. An unmatched C parenthesis may yield a null span. A direct absolute Python import from an indexed root module is a candidate only. Installed modules, runtime search paths and re-exports remain outside this check.

## Registration benchmark v1

Run `python3 -m tools.benchmark_controls .. > sample.json` with sibling Git clones named sshpilot, tvhplayer and flickterm containing the pinned objects. Compare the original generator using `diff -u evidence/control-sample-v1.json sample.json`. See [review/5 results](PHASE10.md) and [review/4 results](PHASE9.md). For review/3 use `evidence/control-sample-v3.json`. [The sample](tools/benchmark_controls.py) fixes the development and held-out files and the expected local handler names. It includes every explicit registration site in those six files, even lifecycle and settings signals outside the current vocabulary. Each sampled site occupies a distinct starting line. Repeated runtime instances count once. Synthetic tests separately check shared-line registrations.

| Framework | Split | Expected | Correct local link | Unresolved | Missed | Wrong links | Extra |
|---|---|---:|---:|---:|---:|---:|---:|
| GTK | Development | 6 | 1 | 2 | 3 | 0 | 0 |
| GTK | Held out | 6 | 2 | 0 | 4 | 0 | 0 |
| Qt | Development | 4 | 0 | 0 | 4 | 0 | 0 |
| Qt | Held out | 4 | 2 | 2 | 0 | 0 | 0 |
| C GLib | Development | 6 | 3 | 0 | 3 | 0 | 0 |
| C GLib | Held out | 8 | 2 | 0 | 6 | 0 | 0 |

[Recorded results](evidence/control-sample-v1.json) match the pre-change baseline. The scanner detected 14 of 34 registrations. The sample is small and deliberately includes unsupported signals. It cannot establish project-wide accuracy. Do not tune against the held-out files. Freeze a new independent sample if those files inform new rules.
