# Phase 18 · Python discovery on 20 new releases

**Coverage reached 51.5% and recall reached 58.0% on the automatic path benchmark.** The biggest change is a new class of possible entry points. Treat these as review leads. A complete type signature cannot prove an API is exported or used.

## Paired results

Both scanners used the same [20 pinned releases](data/phase18/projects), original source roots and labels. These repositories were excluded from earlier evaluation cohorts by repository identity. The selection includes related ecosystems and vendored code, so source independence is imperfect. Retire this sample to regression use. No generator tuning followed source inspection.

| Python measure | [Baseline](evidence/phase18-python-old.json) | [Phase 18](evidence/phase18-python-hold.json) |
|---|---:|---:|
| Attributed operations / all inventoried | 1,720 / 3,998 (43.0%) | 2,099 / 4,078 (51.5%) |
| First-party operations with first-party witnesses | 1,197 / 2,395 (50.0%) | 1,554 / 2,452 (63.4%) |
| Automatic positive paths | 188 / 500 (37.6%) | 290 / 500 (58.0%) |
| Direct | 101 / 236 | 145 / 236 |
| One local helper | 87 / 264 | 145 / 264 |
| Automatic precision | 188 / 188 | 290 / 290 |
| Negative controls rejected | 97 / 97 | 97 / 97 |
| Separately source-checked positives | 4 / 13 | 7 / 13 |
| Separately source-checked negatives rejected | 13 / 13 | 13 / 13 |
| Unique positive paths across both sets | 191 / 508 (37.6%) | 294 / 508 (57.9%) |
| Unique negative controls rejected | 108 / 108 | 108 / 108 |

The [combined result](evidence/phase18-paired.json) deduplicates seven shared coordinates and includes APScheduler, which had no eligible automatic cases. Its manually selected pause log and competing resume log are distinct. All 20 projects contribute coverage and at least one positive to the combined score. The two sets have different selection methods. The combined score is supplementary.

[Operation changes](evidence/phase18-impact.json) show 340 newly linked sites among the 3,998 shared sites, zero lost links, 80 new sites (39 linked) and zero removed sites. Thirteen repositories improved on the automatic positive paths. All 188 prior matches survived. Of the 210 remaining misses, 183 lack entries, 12 lack a connecting path, nine lack a unique definition and six lack a unique operation site.

### Per release

Coverage counts distinct attributed Python operations. Precision and recall below use the unique pairs from both frozen sets. A dash means no predicted positives. The precision column includes the number of predictions so small samples are visible.

| Repository | Baseline coverage | New coverage | Baseline recall | New recall | New precision | Negatives rejected |
|---|---:|---:|---:|---:|---:|---:|
| apscheduler | 17/37 (45.9%) | 17/37 (45.9%) | 1/1 (100.0%) | 1/1 (100.0%) | 1/1 (100.0%) | 1 |
| asgiref | 2/2 (100.0%) | 5/6 (83.3%) | 2/3 (66.7%) | 3/3 (100.0%) | 3/3 (100.0%) | 1 |
| babel | 14/69 (20.3%) | 14/70 (20.0%) | 12/45 (26.7%) | 12/45 (26.7%) | 12/12 (100.0%) | 3 |
| bandersnatch | 167/297 (56.2%) | 255/299 (85.3%) | 29/34 (85.3%) | 34/34 (100.0%) | 34/34 (100.0%) | 4 |
| channels | 1/4 (25.0%) | 4/7 (57.1%) | 1/2 (50.0%) | 1/2 (50.0%) | 1/1 (100.0%) | 1 |
| cibuildwheel | 74/264 (28.0%) | 145/277 (52.3%) | 15/45 (33.3%) | 31/45 (68.9%) | 31/31 (100.0%) | 9 |
| daphne | 40/59 (67.8%) | 45/62 (72.6%) | 12/12 (100.0%) | 12/12 (100.0%) | 12/12 (100.0%) | 2 |
| distlib | 199/267 (74.5%) | 199/269 (74.0%) | 24/46 (52.2%) | 24/46 (52.2%) | 24/24 (100.0%) | 13 |
| django-rest-framework | 0/13 (0.0%) | 1/13 (7.7%) | 0/4 (0.0%) | 1/4 (25.0%) | 1/1 (100.0%) | 6 |
| flake8 | 40/42 (95.2%) | 40/42 (95.2%) | 7/7 (100.0%) | 7/7 (100.0%) | 7/7 (100.0%) | 1 |
| hatch | 84/219 (38.4%) | 163/221 (73.8%) | 14/45 (31.1%) | 32/45 (71.1%) | 32/32 (100.0%) | 15 |
| kombu | 18/121 (14.9%) | 20/127 (15.7%) | 1/22 (4.5%) | 2/22 (9.1%) | 2/2 (100.0%) | 6 |
| mitmproxy | 107/522 (20.5%) | 156/526 (29.7%) | 27/45 (60.0%) | 33/45 (73.3%) | 33/33 (100.0%) | 15 |
| packaging | 9/31 (29.0%) | 9/31 (29.0%) | 2/16 (12.5%) | 2/16 (12.5%) | 2/2 (100.0%) | 0 |
| pipenv | 758/1681 (45.1%) | 788/1697 (46.4%) | 4/46 (8.7%) | 7/46 (15.2%) | 7/7 (100.0%) | 16 |
| poetry-core | 55/85 (64.7%) | 67/92 (72.8%) | 3/36 (8.3%) | 19/36 (52.8%) | 19/19 (100.0%) | 5 |
| pytest-cov | 5/20 (25.0%) | 9/30 (30.0%) | 5/27 (18.5%) | 9/27 (33.3%) | 9/9 (100.0%) | 1 |
| redis-py | 31/63 (49.2%) | 39/70 (55.7%) | 15/35 (42.9%) | 35/35 (100.0%) | 35/35 (100.0%) | 5 |
| setuptools-scm | 71/155 (45.8%) | 78/155 (50.3%) | 12/21 (57.1%) | 13/21 (61.9%) | 13/13 (100.0%) | 3 |
| twine | 28/47 (59.6%) | 45/47 (95.7%) | 5/16 (31.2%) | 16/16 (100.0%) | 16/16 (100.0%) | 1 |

## Six priorities

1. **Classify old misses.** [The classifier](tools/python_entry_gaps.py) assigns a single observable exclusion to each of the [247 Phase 17 positive starts](evidence/phase18-exclusions.json) that failed the entry check. There are 89 undocumented with a return annotation, 33 undocumented without one, 63 outside inferred first-party scope, 45 in private modules, 15 subject to export policy and two with non-importable paths. These counts describe pairs, including repeated starts. They do not prove all 247 ought to be entries.
2. **Use LibCST.** [Qualified names and positions](https://libcst.readthedocs.io/en/latest/metadata.html) supplement the AST at otherwise unmatched calls. [The adapter](portal/review_cst.py) requires a unique imported name for added rules covering process metadata, working directory changes, task scheduling, host names and temporary settings. These subtypes distinguish metadata from process creation. The tool is optional. Wrong or missing versions disable the fallback. Sources over 250,000 characters and certain parser failures return no fallback sites. The version field indicates availability, not success at every site. No target dependencies are imported.
3. **Corroborate links.** The optional [Pyan3 command](tools/python_corroborate.py) reads pinned, hash-checked blobs. It checks existing direct and same-class calls against Pyan3 function references. It accepts neither a bare reference nor an unresolved call as a new link. [Results](evidence/phase18-pyan.json) list function and call indices for 10,054 of 10,120 eligible links across 956 files. One file exceeded the 250,000-byte limit. Agreement at function-pair level cannot prove individual calls. Lack of agreement never deletes native edges.
4. **Discover entries.** [Signature candidates](portal/review_python_api.py) require a public-looking import path, no module export policy, unique visible definitions and annotations on returns and non-receiver parameters. Documentation and explicit exports remain separately labeled. Added [decorators and registrations](portal/frameworks.py) include Quart, [Django signals](https://docs.djangoproject.com/en/5.2/topics/signals/), [atexit](https://docs.python.org/3/library/atexit.html) and [signal](https://docs.python.org/3/library/signal.html). [Other hooks](portal/review_public.py) include thread and process overrides, Django commands, logging, Tornado and named callback slots. Static registration cannot prove invocation. Dynamic rebinding, implicit dispatch and third-party lookalikes remain risks.
5. **Lock labels before scoring.** The [protocol](data/phase18/protocol.md), [generator digest](data/phase18/generator.txt), [pair coordinates](data/phase18/labels.json) and [source review](data/phase18/source-review.json) were frozen before either scan. The [sampler](tools/python_contrasts.py) reuses the Phase 16 AST vocabulary, independently of scanner output, with Parso coordinate checks. Fifty controls have no explicit call. Forty-seven pair a real caller with a different function's operation in the same file. Twenty-eight of the latter were rejected at the entry check, leaving 19 that actually tested link rejection. The [additional source sample](evidence/phase18-reviewed-hold.json) checks 26 cases across 13 projects before prediction. I inspected the source separately. No independent human reviewer adjudicated these labels. A post-run [audit](data/phase18/audit.json) supported one sampled static path and operation category per project. This tests static attribution, not the public status of the entry or actual execution. Zero observed false positives does not establish perfect precision.
6. **Prepare commercial comparison.** Licensed runs are pending by agreement. No vendor accounts, uploads or simulated scores. [CAST Imaging](https://www.castsoftware.com/cast-imaging-trial) and [Understand](https://docs.scitools.com/help/licensing/open-source-license.html) require eligible access. [Squish](https://www.qt.io/quality-assurance/download) belongs on the separate state/action protocol in [Phase 17](PHASE17.md). [External scoring](tools/python_external.py) accepts normalized static exports for either frozen benchmark, with separate supplied-start and discovered-entry modes. Exporters must convert their own paths to repository-relative file names, one-based definition and call lines, qualified caller and short operation names. Missing projects, incomplete exports or mismatched revisions fail validation. This is a scoring interface, not a vendor-specific connector.

## Dependence on inferred entries

The [sensitivity check](evidence/phase18-entries.json) removes entry kinds from existing witnesses while keeping sites and graph links fixed. It cannot discover alternative paths beyond the original traversal limits.

| Entry kinds retained | Operations linked | Automatic recall |
|---|---:|---:|
| All | 2,099 (51.5%) | 290 (58.0%) |
| Exclude typed candidates | 1,766 (43.3%) | 213 (42.6%) |
| Exclude documented candidates | 1,530 (37.5%) | 154 (30.8%) |
| Exclude both | 1,064 (26.1%) | 77 (15.4%) |

There are 1,566 typed candidates. They account for 333 additional attributed operations and 77 additional automatic positives. Before expanding candidate rules, independently review actual entry eligibility including private helpers with complete type hints. The largest remaining question is which potential starts have callers outside their module.

### Inventory limits and regressions

The paired scans included 2,064 Python files with zero skipped files and 12 semantic analysis omissions. Of 4,078 operations, 2,452 are first-party candidates, 809 bundled dependency candidates, 440 utilities, 195 tests, 157 examples and 25 generated candidates. Some bin and release helpers still count as first party. The scanner left 1,979 operations unattributed and 435 Python entry records unresolved. Of 3,989 release call records, 3,866 lacked an additional argument-level observation. These are different denominators. Jedi linked four of eight queries and omitted four. Repository-level coverage is a share of discovered operations, not a share of all real behavior.

On the [three existing applications](evidence/phase18-reference.json), no shared attributed site was lost. [Call controls](evidence/phase18-calls.json) recovered 19 of 19 expected links. [Registration controls](evidence/phase18-controls.json) found 26 correct targets, eight unresolved, one extra, zero wrong links and zero missed registrations. The [discovery check](evidence/phase18-discovery.json) verifies both indexes. No runtime tests of target applications are implied.

Both full [repository builds](evidence/phase18-summary.json) passed replay. The full suite passed 685 tests. All 80 offline browser checks passed across the 20 current reports at two widths with scripts enabled and disabled. A separate Python-only diagnostic reproduced the pooled Python counts. Its restricted scope needs matching validation settings. Published results and browser checks use the standard all-language build filtered at scoring time.

## Reproduction

Use Python 3.12 with the [existing compiler and parser setup](PHASE14.md). Place the registered Git repositories checked out at their pinned tags in ../hold18/ID. Do not install target dependencies. Use the same scanner environment for both revisions. Only the optional corroboration command requires Pyan3. For the historical exclusion analysis, use the Phase 16 clones in ../hold16.

```bash
python3 -m pip install --only-binary=:all: -r requirements-parsers.txt -r requirements-python-analysis.txt
python3 -m pip install --only-binary=:all: -r requirements-python-corroboration.txt
sha256sum -c data/phase18/pins.sha256
sha256sum -c data/phase18/labels.sha256
python3 -m tools.python_entry_gaps ../hold16 >../exclusions18.json
cmp ../exclusions18.json evidence/phase18-exclusions.json
python3 -m tools.python_contrasts data/phase18/projects ../hold18 >../pairs18.json
cmp ../pairs18.json data/phase18/labels.json
python3 -m tools.check_python_labels ../hold18 data/phase18/labels.json >../kinds18.json
cmp ../kinds18.json data/phase18/kinds.json
python3 -m tools.check_python_labels ../hold18 data/phase18/source-review.json
git worktree add --detach ../parent18 36038e0738f5249345779946ab45cba313196048
npm ci --prefix ../parent18/portal/compiler --ignore-scripts --no-audit --no-fund
npm ci --prefix portal/compiler --ignore-scripts --no-audit --no-fund
registry="$PWD/data/phase18/projects"
(cd ../parent18 && python3 -m tools.benchmark ../oldsite18 --registry "$registry" --clones ../hold18 --sample 0)
python3 -m tools.benchmark ../holdsite18 --registry "$registry" --clones ../hold18 --baseline ../oldsite18 --sample 0
for v in old hold; do
  extra=()
  if [ "$v" = hold ]; then extra=(--baseline ../oldsite18); fi
  python3 -m tools.python_benchmark "../${v}site18" data/phase18/labels.json --kinds data/phase18/kinds.json "${extra[@]}" >"../check18-python-$v.json"
  python3 -m tools.python_benchmark "../${v}site18" data/phase18/source-review.json >"../check18-reviewed-$v.json"
done
python3 -m tools.python_paired data/phase18 ../check18
python3 -m tools.python_benchmark ../holdsite18 data/phase18/labels.json --audit data/phase18/audit.json
python3 -m tools.python_entry_impact ../holdsite18 data/phase18/labels.json
python3 -m tools.python_impact ../oldsite18 ../holdsite18
python3 -m tools.python_corroborate ../holdsite18 ../hold18
python3 -m tools.check_discovery ../holdsite18
python3 -m tools.check_reader_privacy --site ../holdsite18
python3 -m tools.check_review --site ../holdsite18 --chromium /path/to/chromium
python3 -m unittest discover
```

For authorized third-party exports run `python3 -m tools.python_external data/phase18/labels.json export.json`. Supply every project and the original full commit hash. The following illustrates a single project in the normalized input.

```json
{
  "provider": "example",
  "version": "1",
  "mode": "discovered",
  "projects": {
    "example": {
      "commit": "full git object id",
      "complete": true,
      "paths": [["src/file.py", 10, "Worker.save", "src/io.py", 42, "open"]]
    }
  }
}
```

Use mode `supplied` when the provider was given the starting functions. Only report complete exports. The scorer compares labeled pairs, ignoring unlabeled output. It does not certify the provenance or completeness of a provider's export.
