# Phase 10 · Where attribution stops

The same 5,779 candidate operations were compared across the same three tagged releases. A covered operation has at least one source path from a recognized trigger. It counts once regardless of how many paths reach it. This measures static traceability. Runtime reachability, test execution and correctness require separate evidence.

| Pinned release | [Review/4](evidence/discovery-v4.json) | [Review/5](evidence/discovery-v5.json) | Newly attributed | Still without a path |
|---|---:|---:|---:|---:|
| [SSH Pilot 6.6.10](https://github.com/mfat/sshpilot/tree/82532a45b280146a6ce8b776a6fdc1264e6a3da6) | 1,712/4,904 (34.9%) | 2,074 (42.3%) | 362 | 2,830 |
| [Flickterm 0.1.16](https://github.com/mfat/flickterm/tree/c929f518856c4e64c796c62dd1f15f86a2a18e50) | 171/471 (36.3%) | 257 (54.6%) | 86 | 214 |
| [TVHplayer 4.9.1](https://github.com/mfat/tvhplayer/tree/5818ee75733b5bfac6067703a5ca33d0771932ba) | 102/404 (25.2%) | 146 (36.1%) | 44 | 258 |
| Total | 1,985/5,779 (34.3%) | 2,477/5,779 (42.9%) | 492 | 3,302 |

The gain was 8.5 percentage points using unrounded counts. No previously attributed operation lost all paths. The [comparison](evidence/phase10-comparison.json) checks release commits, definition identities and every operation's path, line, spelling, category, owner and call ordinal. Review/5 produced 5,423 trigger–operation pairs. No traversal hit its limits.

## Classification of the original gaps

| First observable boundary | SSH Pilot | Flickterm | TVHplayer | Original | Recovered | Current classification |
|---|---:|---:|---:|---:|---:|---:|
| Disconnected caller chain | 1,466 | 124 | 101 | 1,691 | 286 | 1,433 |
| No indexed caller or name match | 684 | 110 | 33 | 827 | 135 | 692 |
| Unresolved call name match | 672 | 66 | 78 | 816 | 44 | 710 |
| No unique call owner | 215 | 0 | 70 | 285 | 0 | 285 |
| Unresolved callback name match | 155 | 0 | 20 | 175 | 27 | 182 |
| Analysis limit | 0 | 0 | 0 | 0 | 0 | 0 |
| Total | 3,192 | 300 | 302 | 3,794 | 492 | 3,302 |

[Original gaps](evidence/gaps-v4.json) and [current gaps](evidence/gaps-v5.json) list every zero-based operation index by reason under the corresponding release and snapshot. Look up an index in review.graph.effects in that report. The offline reader also shows the current reason on each unattributed operation. A surviving gap can change categories as new callers and callbacks become visible. The recovered column uses the original category.

The [classifier](portal/review_gaps.py) applies one rule per gap in order. A missing or ambiguous source location leaves ownership unknown. An independent unbounded traversal distinguishes an exhausted traversal budget from a disconnected owner. An incoming edge within a disconnected subgraph gives the caller-chain label. For owners without incoming edges, the classifier checks unresolved callback spellings first, then unresolved calls excluding probable libraries. All remaining owners have no indexed match. Spelling matches can be coincidental. The labels describe the recorded graph and cannot prove which missing runtime relationship caused a gap.

## Why these changes

The largest group already had callers. Reconnecting entry points can therefore recover multiple operations at once. The [scanner](portal/review_scan.py), [dispatch analysis](portal/review_dispatch.py) and [semantic pass](portal/review_semantics.py) use Python AST, symtable, the existing C tokenizer and bounded graph propagation. No target import, model, build script or runtime instrumentation is needed.

- Added selected GTK and Qt signals and normalized detailed settings and notification names to avoid publishing their keys. Recovered Python startup through [raise SystemExit](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/main.py#L2845).
- Followed direct imported functions when fallback paths agree, concrete parameter annotations and simple assignments. Propagated self through up to four levels of direct positional module helper calls when all indexed inputs agree. For example, [setup](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/window.py#L3417) passes the window into [sidebar construction](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/sidebar.py#L5953), which attaches the [copy-key callback](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/sidebar.py#L5750). Unseen callers and runtime subclasses can invalidate inferred types.
- Recognized designated GAction activation handlers in arrays passed to the registration API and selected GObject initialization macros. See [Flickterm actions](https://github.com/mfat/flickterm/blob/c929f518856c4e64c796c62dd1f15f86a2a18e50/src/flick-application.c#L820). Preprocessor conditions remain unknown.
- Added candidate handler registrations for literal instance dictionaries with a matching dynamic lookup followed by invocation. No dispatch key is published. This does not bridge IPC or prove delivery. Many daemon handlers defer work through lambdas or interfaces that still stop traversal.

Choosing the first shortest witness per recovered operation gives 370 ordinary registrations, 67 main guards, 40 GAction registrations, six framework overrides, five GObject initialization hooks, three declared APIs and one dispatch-table entry. These totals describe the chosen paths. Multiple rules can contribute to one result.

## Accuracy checks

| Project | Correct local targets / registrations before → after | Fixed call decisions before → after | Newly recovered paths inspected |
|---|---:|---:|---:|
| SSH Pilot | 4/12 → 7/12 | 8/8 → 8/8 | 6/6 |
| Flickterm | 8/14 → 14/14 | 8/8 → 8/8 | 6/6 |
| TVHplayer | 5/8 → 5/8 | 8/8 → 8/8 | 6/6 |

The [old](evidence/control-sample-v4.json) and [new](evidence/control-sample-v5.json) six-file samples show 22 → 34 detected registrations, 17 → 26 correct local targets, 12 → 0 missed, five → eight unresolved and zero wrong links. The eight remaining sites have no expected local target. There is one extra Qt timer in both runs. Correct local targets on the files originally reserved for evaluation went from 9/18 to 14/18. These files have since been inspected during development. The [24 fixed decisions](evidence/phase10-calls.json) retained [Phase 9 results](evidence/phase9-after.json).

For each release the comparison orders newly recovered operations by SHA-256 of their old operation ID and lists six shortest witnesses with source anchors. Manual inspection found source support at each registration, intervening call and final operation in those 18 paths. Two TVHplayer operations share one thread route. Static checks do not verify branch feasibility or platform availability. These small samples cannot establish project-wide accuracy. Across all reports, unresolved trigger records increased from 578 to 658 as registration detection expanded.

## Reproduction and next work

Build the [previous generator](https://github.com/mfat/software-evidence/tree/c0ff24be4b27f81936f7bc5816e1bed1f7c2b86b) in a separate checkout with its own inputs and repeat [the current replay](DISCOVERY.md#repeat-the-checks). From the current checkout run the following against the two verified site directories.

```bash
python3 -m tools.attribution_gaps ../old-site
python3 -m tools.attribution_gaps preview
python3 -m tools.compare_attribution ../old-site preview
python3 -m tools.semantic_benchmark preview
python3 -m tools.benchmark_controls ..
```

Next inspect the 1,433 disconnected operations for deferred callbacks and interface injection. Separately test span-aware ownership on the 285 operations without a unique owner. Preserve inventory identity and use a fresh, independently labeled sample before generalizing accuracy.
