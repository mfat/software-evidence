# Reviewing a release with the source graph

Open **Review features and tests**. Choose **Action paths** to start with a control or **Operations** to start with a possible effect. Follow a link in either direction. Both indexes, component lists, source locations and evidence summaries work offline without JavaScript. GitHub source links require a connection.

For example, find a process launch under Operations. Open a trigger, inspect the candidate calls and check the receiver at every boundary. Compare the argument hint with the enclosing control statement. If no trigger is known, the operation stays visible under Unattributed operations. For an unresolved call, inspect the definition and the call site in the source. Never infer absence of behavior from an empty result.

With scripting enabled, open a control in the search results, choose a candidate operation and select **Draft path to this effect**. Review the proposed steps, enter your own criteria and save a local profile. No profile changes automatically. The source verifier checks anchors. The evidence panel separately compares adjacent authored definitions with candidate paths. One disconnected pair is enough to require investigation.

## Reading the graph

The [Phase 12 guide](PHASE12.md) explains the entry kinds and scope counts. In graph.scope, files maps each inventory path to its estimated role, counts provides file and operation totals, and first holds entry and operation index pairs for stored paths entirely inside first-party candidates. An exported API is a possible entry even when no caller is present in the repository.

See [Phase 13](PHASE13.md) for typed transport operations, property access, async wrappers and branch restrictions. The semantic excluded list records caller, callee, call index inside the callee and guard line. An unavailable C grammar leaves the original candidate traversal in place.

See [Phase 14](PHASE14.md) for recovery lines, possible providers, inherited handlers and local method classifications. Install the optional TypeScript checker only in the trusted scanner checkout with `npm ci --prefix portal/compiler --ignore-scripts --no-audit --no-fund`. Match compiler availability on replay. The reader reports compiler status. Build-specific Clang results remain separate from candidate coverage.

[Phase 15](PHASE15.md) adds documented Python API candidates, conventional src imports, bounded re-exports and nullable protocol annotations. A documented method may be an internal helper. Inspect its callers before assuming it can be reached from a user action.

[Phase 16](PHASE16.md) adds an optional Jedi worker for factory calls, framework entries and standard-library metadata operations. Install the trusted tools with `python3 -m pip install --only-binary=:all: -r requirements-python-analysis.txt`. Check the reader for inference status and omitted combinations. Replay with matching versions.

[Phase 19](PHASE19.md) labels source evidence for inferred Python entries. To compare a replayed report to a locally supplied release wheel, use `python3 -m tools.python_wheel SITE/ID/report.json WHEEL --name NAME --version VERSION --sha256 SHA256`. For qualified calls between pinned distributions use `python3 -m tools.python_external_access SITE PINS.json WHEEL_DIRECTORY`. These optional checks do not install packages or establish runtime execution.

[Phase 18](PHASE18.md) uses LibCST from requirements-python-analysis.txt for qualified Python operation sites. Typed API candidates are inferred review starts. To corroborate existing local call pairs after replay, install requirements-python-corroboration.txt in the trusted analysis environment and run `python3 -m tools.python_corroborate SITE CLONES`. The output is separate from the graph and contains report-local function and call indices.

[Phase 17](PHASE17.md) compares static providers and probes runtime and GUI evidence separately. The comparison tools remain experimental.

The review/11 index reuses release files, functions, events, test references, reviewed steps and inventory operations. See [the assembler](portal/review_graph.py), [binding rules](portal/review_bindings.py), [traversal](portal/review_flows.py) and [reader](portal/review_navigation.py).

| Report field | Meaning |
|---|---|
| review.graph.snapshot | Digest of project, commit, roots, file blobs and adapter settings. The report separately pins the generator. |
| review.graph.ids | Definition IDs parallel to review.functions. Resolve numeric references within this one report. |
| review.functions | Calls contain line, spelling and candidate target index. Calls, spans and columns use the same ordinal. A call occurrence is identified by its definition ID and ordinal within the snapshot. |
| review.facts | Classes, import bindings, non-control triggers, extra operation patterns, control regions, branch edges and local argument origins. A null destination can mean exit or an unsupported boundary. |
| review.events | Registration evidence. A link from a control to a handler is separate from the registration function's ordinary calls. |
| review.graph.entries | Kind, path, line, label and candidate definition. Manifest links point to the file start. |
| review.graph.frameworks | Selected imports and C includes with line anchors, plus dependency manifests. |
| review.graph.wrappers | Candidate caller index, underlying operation index and definition chain. |
| review.graph.effects | Operation ID, path, line, symbol, category, owner, call ordinal and optional first-argument hint. Original inventory rows come first. Additional patterns have separate IDs. |
| review.graph.forward | One shortest witness per reachable operation, unresolved caller indices and truncation per trigger. Each hit pairs an operation index with a sequence of definition indices. |
| review.graph.reverse | Trigger indices for each effect, built from exactly the same witnesses. See [gap reasons and dispatch rules](PHASE10.md) for missing owners, limits, disconnected callers and unresolved names. |
| review.graph.gaps | Unresolved call ordinals by definition, excluding probable library calls listed under review.facts.semantic.external. Inspect the complete list even if one route is known. |
| review.graph.cycles | Strongly connected call groups, including self-calls. Traversal visits a node once per trigger. |
| review.graph.components | Directory groups including skipped files, dependencies between groups, callers shared by at least five definitions, triggers and effects. |
| review.graph.suggestions | Optional file pairs with inferred filename labels. One point for an import and two for a call in each direction, counted once per relationship. Only reciprocal strongest neighbors without ties qualify. |
| review.graph.transitions | Pairwise comparison for authored steps. This cannot prove ordering, dispatch, or that a route actually ran. |

Python discovery covers selected GTK/Qt signals, direct timers and thread targets, main guards, explicitly named public function exports, route and command decorators, and supported pyproject scripts and plugins. The resolver handles conservative direct and relative imports, module aliases and simple same-file constructors. C support includes main, selected GLib registrations and local token matches. See [Phase 9](PHASE9.md) for cross-file constructor and method lookup, shared C headers, optional Clang analysis, callback forwarding and the limits of each rule. Arbitrary macros, build flags and indirect calls remain outside the portable model. Public functions without a supported registration remain searchable. The scanner never imports the target to resolve dynamic behavior.

The traversal defaults are 16 call edges, 1,024 visited definitions per trigger and 50,000 total witnesses. Recursion does not generate infinite routes. A witness is a possible syntactic connection. Mutually exclusive branches, dead code, late binding and unrelated lookalike methods can all affect results. Unresolved dispatch stops the path, including IPC without an explicit binding. Multiple candidate callers remain available through the call records. File grouping cannot create edges.

[Local value analysis](portal/review_values.py) follows simple assignments backwards at selected file and process arguments. It records branch regions and control edges for supported Python statements. It clears uncertain bindings after branches and loops. Constants are classified without publishing values. Complex transformations, exception propagation, finally overrides, indirect calls and unmodeled contexts remain uncertain. This is a partial control graph. For a precise supported parameter-to-argument question across files, use [the existing path tracer](PYTHON-PATHS.md). C argument slicing is outside this version.

## Repeat the checks

Use sibling clones containing the three registered commits and the matching tags. Check out the selected releases to reproduce the same branch comparison. The following commands use Bash from the generator root.

```bash
python3 -m unittest discover
python3 -m tools.benchmark_controls .. > sample.json
diff -u evidence/control-sample-v6.json sample.json
args=(--paths data/paths --artifacts evidence/upload-verified
      --git sshpilot=../sshpilot --git flickterm=../flickterm --git tvhplayer=../tvhplayer)
python3 -m portal projects build "${args[@]}" --out preview
python3 -m portal projects check "${args[@]}" --site preview --replay
python3 -m tools.check_reader_privacy --site preview
python3 -m tools.check_discovery preview
python3 -m tools.check_review --site preview
```

The last check needs Playwright and Chromium. Use `--chromium PATH` for a local executable. Omit the artifacts option from both commands to build a source-only report. Use [the previous generator](https://github.com/mfat/software-evidence/tree/36f9433fb6fc259676c188e8dfaf03fd0314b780) for review/2 reports. Never copy old operation or event identities onto another revision.

## Supplied evidence

Add `jobs` or `workflow` alongside the existing artifact keys in the [artifact binding](REVIEW.md). Each value is the SHA-256 of the matching PROJECT.jobs.json or PROJECT.workflow.json bytes. The external records are supplied evidence. A source replay does not rerun them. Require the exact external files for a site check and verify provenance separately.

A jobs file contains repo, commit and a runs array. Each run has kind, tool, version, status, digest of the external result, scope digest and feature. Use a zero-based feature index for a test associated with a supplied profile, otherwise null. Test status is passed, failed, skipped, unavailable or partial. Scanner and dependencies jobs accept unavailable, partial, completed-empty or completed-results. Digest and scope are lowercase SHA-256 strings. These are publisher declarations. Test results remain separate from coverage. SARIF shows reported locations and counts suppressed results among omissions. A reported location still needs confirmation. Manifest extraction covers simple requirements and pyproject dependency names. Direct URLs and unsupported shapes are omitted. No package is installed or resolved.

## Upload interaction

The [runner](probes/upload/run.py) is opt-in. Use a disposable loopback-only Linux environment with a private temporary directory, Git, tar, Xvfb, xauth, xdpyinfo, xdotool, OpenSSH sftp-server, system Python with PyGObject, GTK 4, libadwaita and VTE. Run `python3 -m probes.upload.run ../sshpilot my-receipts` from the generator root. Use a new directory per run. It archives the pinned source from Git, creates a temporary home and private authenticated display for each variant, and discards test data. No external host, credentials or application installation is required.

The [scenario](probes/upload/scenario.py) uses a real pointer event on the application's own transfer arrow, a selected FilePane entry, the handler and operation signal, and the application's upload and daemon batch code. An instrumented window supplies pane state, preapproved conflict handling and a synchronous subprocess bridge. A local OpenSSH server speaks SFTP over pipes. A harness label displays the error from the upload code. The runner independently compares destination and source bytes. The run ID travels through the worker and back. The two receipts use different run IDs and random input bytes.

| Variant | Observation required |
|---|---|
| Ordinary upload | Button click, handler, batch, completion, destination digest matches |
| Read-only peer | Permission denied, visible failure feedback, pre-existing bytes unchanged |
| Disconnected arrow | Pointer click delivered, no handler or batch, destination absent |

The disconnected control intentionally fails the upload assertion. This verifies the component test can detect that break. It gives no credit for production daemon transport, full window initialization, login, conflict dialogs, asynchronous production error presentation or binary equivalence. The application is never run by source discovery. [Receipt checks](portal/workflow_receipts.py) reject wrong order, missing events, changed observations, mixed runs and changed identities. The environment digest covers kernel, architecture and selected executable hashes. It is not a complete software bill of materials.

## Current release measurements

[Review/6](PHASE11.md) adds evidence for frameworks and candidate wrappers. See [independent results](evidence/phase11-after.json), [reference comparison](evidence/phase11-reference.json) and [gap indices](evidence/gaps-v6.json). Use the matching version for historical reports.

## Historical review/5 results

[Review/5](PHASE10.md) covers 2,477 of 5,779 candidate operations. See [measurements](evidence/discovery-v5.json) and [gap indices](evidence/gaps-v5.json). The reader groups missing paths by the first observable boundary.

## Historical review/3 results

[Discovery checks](tools/check_discovery.py) independently verify every witness edge, the reverse index, the inventory prefix and directory accounting. Run `python3 -m tools.check_discovery preview` to compare with the [recorded measurements](evidence/discovery-v3.json). The source roots and pinned releases are in [the registry](data/projects/).

| Application | Trigger candidates | Unresolved triggers | Operations | With a trigger | Without a trigger | Trigger–operation pairs |
|---|---:|---:|---:|---:|---:|---:|
| SSH Pilot | 1,283 | 439 | 4,904 | 995 | 3,909 | 1,455 |
| Flickterm | 32 | 4 | 471 | 35 | 436 | 39 |
| TVHplayer | 401 | 104 | 404 | 60 | 344 | 89 |

All 5,779 candidate operations are accounted for. Only 1,090 have a supported trigger path. The other 4,689 require investigation. No traversal hit its configured limits. This gap includes many unmodeled relationships. These are counts of syntactic possibilities, not test coverage or observed runtime operations.

The [updated six-file benchmark](evidence/control-sample-v3.json) found 19 of the 34 original registrations, compared with 14 in [the baseline](evidence/control-sample-v1.json). Fourteen now point to the expected local definition, five remain unresolved and fifteen were missed. The sole extra result is [a real Qt timer](https://github.com/mfat/tvhplayer/blob/5818ee75733b5bfac6067703a5ca33d0771932ba/tvhplayer/about_dialog.py#L182), outside the original signal census. No wrong local links were found in this small sample. It cannot establish precision on other projects. The sample has been inspected during development and future accuracy estimates need an independent set.

The directory view covers every selected file, even when it provides little separation. For example, TVHplayer has only two directory groups. Its one inferred pair connects [the HTTP backend](https://github.com/mfat/tvhplayer/blob/5818ee75733b5bfac6067703a5ca33d0771932ba/tvhplayer/core/http_backend.py#L12) with the backend abstraction. SSH Pilot has 51 directory groups and 15 inferred pairs, but the pair list misses the relationship between [credential management and the credential model](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/credential_manager.py#L36). Flickterm has three groups and no suggested pair. Keep the suggestions optional. There is no evidence yet of a general reviewer productivity improvement.

The SSH Pilot review HTML is about 16.3 MB. A local headless Chromium smoke run at 360 pixels reached the criteria editor from an event URL in about 1.44 seconds for SSH Pilot, 0.32 for TVHplayer and 0.19 for Flickterm. This includes browser automation and one click. It is a single local observation without a network download. The exported drafts for all three projects passed the profile checks and each first transition read “candidate callback binding”.
