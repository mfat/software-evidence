# Phase 11 · Generalization and independent evaluation

**The portable engine can onboard unfamiliar repositories without application rules. It still misses most behavioral paths in this sample.** The same five releases went through the [Phase 10 generator](https://github.com/mfat/software-evidence/tree/95c6c11d1118790c0eb1c427cf89ae6195a24511) and review/6. The evaluation used the default source scope, no authored profiles and no execution of code from the target repositories.

## Results

| Repository and pinned release | Role | Before | After | Sampled call targets supported | Sampled paths supported |
|---|---|---:|---:|---:|---:|
| [Bottle 0.13.2](https://github.com/bottlepy/bottle/tree/ab49e0c22491f8acfcb02e4a7b8c648843268233) | Web framework | 0/22 | 0/22 (0%) | 4/5 | No paths |
| [HTTPie 3.2.4](https://github.com/httpie/cli/tree/2105caa49bae87c5809c274e407619a0de2639d1) | CLI | 12/59 | 12/59 (20.3%) | 5/5 | 5/5 |
| [Memcached 1.6.24](https://github.com/memcached/memcached/tree/1b3b8555734f9b7b8d979924c7f8d6cf82194ba8) | C server | 24/672 | 24/672 (3.6%) | 5/5 | 5/5 |
| [Requests 2.32.3](https://github.com/psf/requests/tree/0e322af87745eff34caffe4df68456ebc20d9068) | Library | 0/15 | 0/15 (0%) | 5/5 | No paths |
| [Warpinator 1.8.6](https://github.com/linuxmint/warpinator/tree/34413b665559c96f8ccc4bff5856d180e02777f6) | Desktop | 431/1,895 | 441/1,895 (23.3%) | 5/5 | 5/5 |
| Total | | 467/2,663 (17.5%) | 477/2,663 (17.9%) | 24/25 | 15/15 |

Mean per-repository attribution rose from 9.33% to 9.44%. The same 2,663 operations occurred in both reports and no attribution was lost. All ten gains came from Warpinator. The new source-root handling connects, for example, the [disk usage action](https://github.com/linuxmint/warpinator/blob/34413b665559c96f8ccc4bff5856d180e02777f6/src/warpinator.py#L870) to a [conditional process launch](https://github.com/linuxmint/warpinator/blob/34413b665559c96f8ccc4bff5856d180e02777f6/src/util.py#L430). No traversal hit its budget. Four Warpinator files were skipped. Counts describe indexed operations with a candidate trigger, not test coverage, executed behavior or a census of all real operations.

**Repository composition matters.** Warpinator's bundled grpcio tree accounts for 370 of its 441 attributed operations and 1,592 of the 1,895 candidates. All five sampled paths there are in bundled code. In HTTPie only two attributed operations are under httpie/, with ten in extras and documentation. Memcached's 24 are in timedrun.c, testapp.c and vendor code. None of the 251 candidates in memcached.c has a supported path. Requests exposes a library API that the current root rules largely miss. Bottle's two startup entries are unresolved. Zero paths cannot establish that an operation is unreachable.

## Accuracy and independence

The [protocol](data/evaluation/PROTOCOL.md) and [five pins](data/evaluation/projects/) were chosen before implementing the changes. The review/6 Python generator was frozen before examining the independent results. These repositories were outside the original development sample. They are now regression data. New generalization claims require new repositories selected before tuning.

[Before](evidence/phase11-before.json) and [after](evidence/phase11-after.json) contain the exact same sampled decisions, so measured sample accuracy was unchanged. For each repository the tool orders emitted links and attributed operations separately by SHA-256 of compact JSON containing path, line, spelling and ordinal. The ordinal is the caller's call index or the graph operation index. Each operation uses its first shortest witness. Source inspection checked the target definition or each intermediate call and operation. The [manual labels](evidence/phase11-labels.json) bind to the release and exact sample. [Scores](evidence/phase11-scores.json) count one ambiguous link against the denominator. Bottle's [base initializer](https://github.com/bottlepy/bottle/blob/ab49e0c22491f8acfcb02e4a7b8c648843268233/bottle.py#L4081) calls a [method that raises NotImplementedError](https://github.com/bottlepy/bottle/blob/ab49e0c22491f8acfcb02e4a7b8c648843268233/bottle.py#L4112). Subclass dispatch remains open.

These are small, manually reviewed samples of emitted predictions. They cannot measure missed paths, runtime dispatch, whole-program accuracy or branch feasibility. The deterministic scorer only verifies the match to supplied judgments. It does not generate ground truth.

## Eight implementation priorities

1. **Separate project knowledge.** [Portable Git selection](portal/inventory_git.py) and the portable inventories and facts use no sample project IDs. The historical publisher explicitly imports [curated Git scope](portal/curated_git.py), [C helpers](portal/curated_c.py), [Python helpers](portal/curated_py.py) and their separate fact catalogs. The portable CLI never activates these by repository name. Existing sample profiles are still available as review inputs.
2. **Register language adapters.** [The trusted registry](portal/language_adapters.py) supplies suffixes, inventory and fact checkers and review parser selection. Python uses ast and symtable. C uses the existing token parser and supports an optional [libclang cross-check](tools/clang_calls.py). Current semantic coverage is Python and C only. Adding another language requires parser, validation and graph work. No target-provided plugins are loaded.
3. **Detect frameworks.** [Framework adapters](portal/frameworks.py) collect fixed names from imports, C includes and supported dependency manifests. The reader shows evidence locations. Selected HTTP and CLI decorators require a matching import or recognized factory. A manifest entry alone never creates a trigger. GTK, Qt and GLib signal patterns remain heuristic. A framework name indicates evidence in the selected tree, possibly a vendored component.
4. **Discover wrappers.** [Wrapper discovery](portal/review_wrappers.py) follows single-indexed-call chains up to four definitions to a unique known API operation. The reader links each definition and original operation. Cycles, ambiguous endpoints and multiple calls stop inference. It found 35 candidates in the five releases. No extra operation or trigger is credited. A candidate may have other behavior and does not prove forwarding of arguments.
5. **General benchmarks.** [The runner](tools/benchmark.py) accepts any project registry and local clone directory, builds and replays reports, compares operation churn and selects samples. Matching uses release, project configuration, location, spelling, category and occurrence for repeated sites. [The scorer](tools/score_benchmark.py) rejects stale samples. [Registration and call fixtures](data/benchmarks/) are now data. The strict comparison commands discover matching projects from site contents.
6. **Independent corpus.** The same verification path ran on five unrelated releases with different roles and sizes. Optional project configuration is unnecessary beyond pinning the repository and selecting the scope.
7. **Prevent benchmark leakage.** Keep independent pins, human judgments and reference fixtures outside the engine. Record the generator digest and selection before inspection. Never retune and reclassify the same sample as unseen.
8. **CI enforcement.** [Portable checks](.github/workflows/portable-analysis.yml) run the [architecture and onboarding tests](tests/test_generalization.py), [benchmark integrity checks](tests/test_benchmark.py) and source scanner tests. Checks reject known repository identifiers, curated imports and literal revision pins in the selected portable modules. These checks complement review. They cannot detect every disguised application assumption.

## Regression evidence

In the [three historical applications](evidence/phase11-reference.json), the portable inventory dropped 56 Flickterm and 47 SSH Pilot helper matches, of which 34 previously had paths. All 5,676 common operations retained their previous attribution decisions. The new 2,443/5,676 (43.0%) versus the previous 2,477/5,779 (42.9%) is a denominator change. The [registration sample](evidence/control-sample-v6.json) and [24 call decisions](evidence/phase11-calls.json) retained their previous scores. Curated examples use the optional rules.

## Reproduce

Use Python 3.12 and Git. Place local clones at CLONES/PROJECT_ID with tags present and HEAD at each pin. For an independent project, use [normal onboarding](PROJECTS.md) and its own registry. No edits to Python sources are needed. To compare versions, build an old site from the old checkout with its own generator, the same registry, source roots and clones. Pass the site directory to the current tool. Omit --baseline for a first run.

```bash
python3 -m unittest discover
python3 -m tools.benchmark preview --registry data/evaluation/projects --clones ../unseen --baseline ../old-site > measured.json
python3 -m tools.score_benchmark measured.json evidence/phase11-labels.json
python3 -m tools.check_reader_privacy --site preview
python3 -m tools.check_review --site preview --chromium /path/to/chromium
```

The scorer requires independently reviewed labels for custom samples. Use the same structure as the example, with ordered supported, ambiguous or wrong decisions and the SHA-256 of the canonical sample as encoded by portal.core.encode. For a new corpus never reuse the example judgments. The browser check requires Playwright. The five-release manifest for this run was `0ac3d3f8f25a4edda2855b12ce87dac44e90d5331a6df1fe129d913f8b37e94e`. Snapshot timestamps can change manifest hashes. Compare measured results on pinned sources.
