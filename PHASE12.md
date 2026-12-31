# Phase 12 · How many source paths did we miss?

On five new releases the scanner linked **114 of 171 identified operations (66.7%)** to at least one candidate entry. It recovered **18 of 25 expected flows (72% recall)**. A separate review found support for **23 of 24 sampled predictions (95.8% precision)**. All of these measures describe static source analysis. No target code ran.

## Independent evaluation

The [protocol](data/phase12/PROTOCOL.md) and [pins](data/phase12/projects/) predate inspection of the target sources. The protocol records the original freeze and a subsequent function identity correction prompted by a reference regression. The [scored generator](data/phase12/generator.sha256) used the same rules for all five. No application profile, custom root, model, target dependency, build step or per-project override was used.

I traced source paths and negative examples before running either generator, then fixed [40 labeled pairs](data/phase12/labels.json). These are purposive examples with five positives and three negatives per release. The labels were independent of predictions, with no second reviewer. They emphasize library entry points and event callbacks. They form a small test of those capabilities and cannot establish population precision, complete behavioral coverage or runtime reachability. Retire this set to regression use.

| Release | Phase 11 operations reached | Phase 12 operations reached | First-party paths | Pair precision | Pair recall | Audited precision |
|---|---:|---:|---:|---:|---:|---:|
| [python-dotenv 1.0.1](https://github.com/theskumar/python-dotenv/tree/d6c0b9638349a7dd605d60ee555ff60421c1a594) | 0/15 | 11/15 (73.3%) | 11/13 | 5/5 | 5/5 | 5/5 |
| [Uvicorn 0.30.6](https://github.com/encode/uvicorn/tree/7dc027d5fb980c7bd52ab4611f3109a796cec974) | 30/108 | 62/108 (57.4%) | 62/105 | 4/4 | 4/5 | 5/5 |
| [hiredis 1.2.0](https://github.com/redis/hiredis/tree/60e5075d4ac77424809f855ba3e398df7aacefe8) | 21/33 | 29/33 (87.9%) | 23/23 | 5/5 | 5/5 | 4/5 |
| [write-file-atomic 5.0.1](https://github.com/npm/write-file-atomic/tree/042cff721108a0c1d8a831ba9fa8dca2e5e390da) | unsupported | 8/10 (80%) | 8/10 | 3/3 | 3/5 | 5/5 |
| [Conf 12.0.0](https://github.com/sindresorhus/conf/tree/ff1cc63a372823e7d68afa8a40a1e600fd36e82b) | unsupported | 4/5 (80%) | 4/5 | 1/1 | 1/5 | 4/4 |
| **Pooled** | **51/156** | **114/171** | **108/156** | **18/18** | **18/25** | **23/24** |

- **Same inventory comparison.** On Python and C, 51/156 (32.7%) rose to 102/156 (65.4%), up 32.7 percentage points. All 156 operations survived. Attribution gained 51 and lost zero. The two new languages added 15 sites, 12 attributed. The previous generator had empty inventories for those languages, excluded from comparison. On the 15 comparable positive pairs recall went from 0/15 to 14/15. Prior pair precision was undefined. Prior attribution could come from a different entry than the one the label requires.
- **Scope.** The denominator is all distinct operations the scanner identified within default inventory scope. A first-party witness requires the entry source, each recorded definition and the effect to qualify. The heuristic excluded ten example operations and five utility operations. It found no bundled dependency operations in this cohort. The resulting 156 happens to match the old count but covers a different set. Six operations in hiredis test.c and one in a JavaScript lint configuration slipped through. Removing just these known cases would give 102/149 (68.5%). The frozen result above includes them. Default exclusions such as test directories still apply before classification.
- **Label scoring.** Each row specifies entry file, definition line and qualified name, operation file, line and final API member, then expected reachability. The [scorer](tools/flow_benchmark.py) requires a unique definition and site and a path from that entry. Missing or ambiguous positive pairs count as misses. Precision is TP/(TP+FP) and recall is TP/(TP+FN). The fixed set had 18 TP, 0 FP, 7 FN and 15 TN. Some negatives are easy because a site is absent. Credit for an exact pair does not certify every intermediate edge.
- **Prediction audit.** For up to five first-party sites per release, the scorer selects the shortest stored witness, breaks ties by entry order and ranks sites by the protocol hash. I checked the registration, intervening calls and final operation against source. [Decisions](data/phase12/audit.json) bind to the exact sampled paths. No ambiguous cases. In [hiredis net.c](https://github.com/redis/hiredis/blob/60e5075d4ac77424809f855ba3e398df7aacefe8/net.c#L598) a NULL argument clears the source address at lines 459–461, excluding the guard at 500 and bind at 520. The reported call chain exists but that particular path is infeasible. Sampled precision and fixed-pair precision answer different questions.
- **Remaining gaps.** Four misses in Conf involve accessor identity and implicit property reads or writes. Two asynchronous operations in write-file-atomic go through promisify. Uvicorn's transport write is outside the recognized inventory. Five of 164 candidate entries were unresolved, two in Conf and three in Uvicorn. All 107 inventory files parsed, with no reported traversal truncation. Five additional JS/TS test files were skipped by test-reference analysis.

[Operation comparison](evidence/phase12-summary.json) · [Baseline pair outcomes](evidence/phase12-old.json) · [Per-pair results and sampled paths](evidence/phase12-hold.json) · [Pooled counts](evidence/phase12-pooled.json)

## Six changes

1. [Scope](portal/review_scope.py) separates probable dependencies, examples, utilities, generated sources and tests using paths. The review page shows counts and site labels. The graph retains every inventory site and records qualifying first-party witnesses separately. A path hint cannot prove authorship.
2. [Public declarations](portal/review_public.py) resolve Python package re-exports, explicit exports and exported class methods. C candidates require a matching prototype in a directly included local header and a unique non-static implementation. Internal headers may also qualify. ESM and CommonJS exports supply additional candidates.
3. [Server and loop discovery](portal/review_semantics.py) handles selected imported Python protocols, request handlers, server factories and loop registrations. The C tokenizer checks named callback positions for selected libuv, libevent, pthread and signal APIs. Node server factories and timers can supply callbacks. Registration alone does not establish execution.
4. [Dispatch](portal/review_public.py) uses a bounded C3 linearization for known Python hierarchies. AST and symtable evidence support direct construction and literal getattr on known receivers. Unknown bases, computed selectors and ambiguous targets can leave gaps. Subclass substitutions at runtime remain uncertain.
5. [JavaScript and TypeScript](portal/review_ecma.py) use optional pinned Tree-sitter grammars, byte positions, local links and a small import-based Node file, process and network vocabulary. Missing parsers and syntax errors are explicit skips. Frameworks, cross-module resolution, computed calls, accessors and arbitrary packages are incomplete. Treat the results as lower bounds on inventory size. No target plugins are loaded.
6. [Flow evaluation](tools/flow_benchmark.py) checks pins and pair uniqueness, verifies graph witnesses, separates unavailable scores, and can verify a digest-bound source audit. Use the same commands with other registries and independent labels.

## Reproduce

Use Python 3.12 and Git. Place tagged clones at ../hold12/PROJECT_ID with HEAD at each registered commit. Use a clean environment with the pinned wheels for build and replay. Build ../oldsite12 from [the parent](https://github.com/mfat/software-evidence/tree/d722421333aa5b8d73e0afc409721b946425897a) with its own tools.benchmark, the same clones and an absolute path to this registry. Omit the baseline option for a standalone run.

```bash
python3 -m pip install --only-binary=:all: -r requirements-parsers.txt
python3 -m unittest discover
python3 -m tools.benchmark ../holdsite12 --registry data/phase12/projects --clones ../hold12 --baseline ../oldsite12 --sample 0
python3 -m tools.flow_benchmark ../oldsite12 data/phase12/labels.json --aggregate
python3 -m tools.flow_benchmark ../holdsite12 data/phase12/labels.json
python3 -m tools.flow_benchmark ../holdsite12 data/phase12/labels.json --audit data/phase12/audit.json
python3 -m tools.check_reader_privacy --site ../holdsite12
python3 -m tools.check_review --site ../holdsite12 --chromium /path/to/chromium
```

The benchmark performs build and Git replay. Browser checks use Playwright. Sample hashes use SHA-256 of compact JSON with sorted keys and ASCII escaping. Regenerate and review audit decisions if paths change. The optional parser packages are installed in the portability job. Other environments without them will report missing adapters.

## Reference regressions

[All three original releases](evidence/phase12-reference.json) gained 402 attributions on 5,676 unchanged sites, from 2,443 to 2,845. The [24 fixed call cases](evidence/phase12-calls.json) all matched. See [registration controls](evidence/control-sample-v7.json), [graph checks](evidence/discovery-v7.json) and [remaining gaps](evidence/gaps-v7.json). Reference improvements do not establish accuracy on new repositories.
