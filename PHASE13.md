# Phase 13 · Five fixes and an independent test

**The changes recovered seven known misses, but recall on the fresh repositories stayed at 24%.** Both versions found the same 57 attributed operations. The new scanner detected 12 more operations without a known trigger. That increased the denominator and reduced pooled attribution from 20.1% to 19.3%. Keep the product in preview.

## New repositories

I pinned [five releases](data/phase13/projects/) and the [protocol](data/phase13/PROTOCOL.md), froze the [generator](data/phase13/generator.sha256), then inspected Git sources to select [25 expected and 15 forbidden pairs](data/phase13/labels.json) before either scan. Both generators used the same default roots and no profiles. All five are now regression inputs. The previous generator was [0daf810](https://github.com/mfat/software-evidence/tree/0daf810a23eaa173cc3c690bc7d839282a132674). The scanner and scoring code use deterministic tools. The source judgments were made by the implementer without an independent second reviewer. These small, deliberately chosen examples cannot establish population or runtime accuracy.

| Release | Phase 12 coverage | Phase 13 coverage | First-party paths | Pair precision | Pair recall | Audited precision |
|---|---:|---:|---:|---:|---:|---:|
| [aiosmtpd 1.4.6](https://github.com/aio-libs/aiosmtpd/tree/f40ac96bfa6a77b593492939049729f46d141767) | 12/111 | 12/123 (9.8%) | 7/109 | 1/1 | 1/5 | 5/5 |
| [Click 8.1.7](https://github.com/pallets/click/tree/874ca2bc1c30d93a4ac6e36a15ed685eafe89097) | 33/50 | 33/50 (66%) | 33/44 | 4/4 | 4/5 | 4/5 |
| [make-dir 3.1.0](https://github.com/sindresorhus/make-dir/tree/6d029fe1f75f1a02fcdd7a67f34eadf0941a424f) | 1/1 | 1/1 (100%) | 1/1 | 1/1 | 1/5 | 1/1 |
| [Mongoose 7.14](https://github.com/cesanta/mongoose/tree/6bb40e6ec96f95bfd36a816b430ea2726fac9d05) | 11/121 | 11/121 (9.1%) | 0/80 | — | 0/5 | — |
| [path-scurry 1.11.1](https://github.com/isaacs/path-scurry/tree/766c9b06aacef86b43c9999cabc5eb824b5958d6) | — | — | — | — | 0/5 | — |
| **Pooled** | **57/283** | **57/295** | **41/234** | **6/6** | **6/25** | **10/11** |

- **Coverage** counts identified sites reachable from any candidate entry, once each. Shared-site coverage stayed 57/283. No attributed site was lost. First-party coverage fell from 41/222 (18.5%) to 41/234 (17.5%). The scope estimate separates 38 example, 18 dependency and five test operations. All remain in the full inventory. No path search was truncated. Of 612 entry candidates, 18 lacked targets.
- **Pair scoring** requires the exact entry definition and operation site. Precision is TP/(TP+FP) and recall is TP/(TP+FN). Both versions recorded 6 TP, 0 FP, 19 FN and 15 TN. An absent site makes a negative easy to reject. A dash means no denominator. The TypeScript source failed to parse, so all five expected paths still count as misses. make-dir demonstrates why 100% attribution of a single recognized operation can coexist with poor recall.
- **Emitted-path precision** was 90.9% in both versions. The same 11 witnesses were sampled by hash, up to five per repository. I checked entry, links and effect, with no ambiguous judgments. [Click's format_epilog](https://github.com/pallets/click/blob/874ca2bc1c30d93a4ac6e36a15ed685eafe89097/src/click/core.py#L1397) calls write_text, but the [formatter appends to a memory buffer](https://github.com/pallets/click/blob/874ca2bc1c30d93a4ac6e36a15ed685eafe89097/src/click/formatting.py#L133). The file-write classification was wrong. No first-party predictions were available for audit on two releases.

[Baseline](evidence/phase13-old-pooled.json) · [Current](evidence/phase13-hold-pooled.json) · [Site comparison](evidence/phase13-summary.json) · [Previous paths](evidence/phase13-old.json) · [Current paths](evidence/phase13-hold.json) · [Audit decisions](data/phase13/audit.json)

## Where the 19 expected flows failed

The scorer records the first missing prerequisite for each positive pair.

- **Eight missing entries.** Three SMTP callbacks lack recognized entry bindings, even where an annotated stream operation is now detected. Five Mongoose functions lack unique API roots. The tree contains both combined and split C implementations, platform variants and duplicate names in examples. Declarations inside conditional C++ linkage blocks also challenge the header tokenizer. Mongoose had 404 non-regular entries and five undecodable files skipped.
- **Six missing or ambiguous operations.** Four make-dir calls go through an overridable filesystem object, including local promisified aliases. Click uses a generic output stream and aiosmtpd closes an incompletely resolved transport. Guessing by method spelling would give misleading matches.
- **Five missing definitions.** The TypeScript grammar reported a missing comma near the generator overload at [line 2361](https://github.com/isaacs/path-scurry/blob/766c9b06aacef86b43c9999cabc5eb824b5958d6/src/index.ts#L2361). Both versions skipped the entire file. This is a parser limitation, not a finding about the validity of the repository. The other file in scope yielded zero operations. All other releases except Mongoose had no inventory skips.

## Five implemented changes

1. [Tree-sitter property binding](portal/review_ecma.py) distinguishes getter and setter definitions while retaining source names and offsets. Reads and assignments on this within a class resolve separately. Compound updates can involve both. Unknown receivers, inherited accessors and dynamic keys remain limited.
2. [Async wrappers](portal/review_ecma.py) resolve util.promisify from Node imports, including immediate invocation and stable module-level constant aliases. The scanner records the underlying operation at invocation. Arbitrary wrapper functions and injected objects need additional evidence.
3. [Branch constraints](portal/review_constraints.py) use Python AST Boolean arguments and optional Tree-sitter C NULL arguments, direct null stores and conditional sites. [Traversal](portal/review_flows.py) carries restrictions on the incoming call and retains alternate callers. Mixed or unknown arguments prevent pruning for that caller. The reader links to the condition and excluded site. The analysis is local and can miss aliasing, macro effects, indirect mutations and build variants. It cannot prove runtime infeasibility.
4. [Transport discovery](portal/review_transport.py) uses imported Python type annotations and receiver writes to recognize selected asyncio streams, transports and sockets. Conflicting receiver types suppress inference. An annotation is evidence of intended type, with no guarantee of runtime dispatch.
5. [Scope classification](portal/review_scope.py) separates standalone test names and common build, lint and test configuration filenames. Classification remains heuristic and does not remove inventory sites.

## Regression checks

On the [previously seen releases](evidence/phase13-regression.json), [fixed-pair recall](evidence/phase13-retest.json) rose from 18/25 to 25/25, with zero false positives among 15 negatives. One previously unlinked site gained a path. Of 72 newly inventoried sites, 28 had a trigger. The total rose from 114/171 to 143/243, so the percentage fell from 66.7% to 58.8%. Conf accessors, write-file-atomic's promisified calls and Uvicorn's transport write explain the seven recovered pairs. In hiredis the NULL caller no longer reaches bind at net.c line 520, and the explicit bind caller still does. The six test.c operations and one lint configuration operation now appear outside first-party scope.

The [original three projects](evidence/phase13-reference.json) retained 2,845/5,676 attributed sites with [zero gains or losses](evidence/phase13-reference-gaps.json). All [24 call controls](evidence/phase13-calls.json) matched. [Registration results](evidence/control-sample-v8.json) remained at 26 correct, eight unresolved, one extra, zero wrong and zero missed. See [graph checks](evidence/discovery-v8.json) and [gap counts](evidence/gaps-v8.json).

## Reproduce

Use Git and Python 3.12. Put each tagged clone under ../hold13/PROJECT_ID at the exact registered commit. From a separate checkout of the parent revision build ../oldsite13 with its own tools.benchmark using the same clones and an absolute path to this registry. Install matching pinned parser wheels in the trusted scanner environment. No scanned package is installed, imported or executed.

```bash
python3 -m pip install --only-binary=:all: -r requirements-parsers.txt
python3 -m unittest discover
sha256sum -c data/phase13/labels.sha256
python3 -m tools.benchmark ../holdsite13 --registry data/phase13/projects --clones ../hold13 --baseline ../oldsite13 --sample 0
python3 -m tools.flow_benchmark ../oldsite13 data/phase13/labels.json --audit data/phase13/audit.json
python3 -m tools.flow_benchmark ../holdsite13 data/phase13/labels.json --audit data/phase13/audit.json
python3 -m tools.check_reader_privacy --site ../holdsite13
python3 -m tools.check_review --site ../holdsite13 --chromium /path/to/chromium
```

The benchmark rebuilds and replays against Git. The browser check requires Playwright. Omit --audit to obtain individual outcomes and samples. The audit is bound to the exact sample digest. Changed predictions require a fresh review. For new generalization claims use another reserved cohort.
