# Phase 19 · External access to Python definitions

**A function can ship without having any demonstrated external caller.** Of 2,622 unique typed or documented candidates, 2,621 were present in byte-identical Python files in the paired wheels. Only 78 had a direct published registration or a qualified call from a different distribution in this cohort. The other 2,544 remain unconfirmed for external use. No target code was imported, installed, built or executed.

## What the evidence establishes

| Strongest evidence for an inferred start | Count | Interpretation |
|---|---:|---|
| Qualified call from another distribution | 42 | 173 static call sites, targeting 38 definitions in Rich and four in Jupyter Core |
| Published module and attribute bound to a source definition | 36 | The wheel registers the target. An installed consumer may still never invoke it |
| Matching published definition alone | 2,543 | File and definition ship, with no stronger evidence in these checks |
| No matching module in the wheel | 1 | The nbconvert build hook CustomHook.initialize is outside the distribution |

These categories are disjoint here. A consumer's import does not establish version compatibility or successful execution. A method may need a receiver, an optional dependency or a platform-specific environment. A shipped name need not be a supported public API. The 78/2,622 rate is a lower bound on evidence found in this particular search, not an estimate of all real usage. Only the other 19 wheels per project were searched. The source-only report separately classifies 277 inferred starts with export or registration evidence, 2,344 with package layout evidence and one without either. Exported classes contribute methods to the first group.

**Example.** A direct qualified call to Rich's Align.center occurs in Textual's textual/command.py at line 872. The scanner records the consumer ID, file, line, column and provider definition index. See the [consumer sites](evidence/phase19-consumers.json) and [external evidence](evidence/phase19-external.json).

## Paired performance

Twenty [new repository releases](data/phase19/projects) were paired with [release wheels](data/phase19/wheels.json). The baseline and current versions used the same first-party and full denominators. All coverage percentages concern inventoried operations. The path benchmark measures whether a particular starting definition can reach a particular operation.

| Measure | Phase 18 baseline on this cohort | Phase 19 on this cohort |
|---|---:|---:|
| Python attribution | 653/1,370 (47.7%) | 653/1,370 (47.7%) |
| First-party attribution | 588/871 (67.5%) | 588/871 (67.5%) |
| Automatic path precision | 306/306 (100%) | 306/306 (100%) |
| Automatic path recall | 306/500 (61.2%) | 306/500 (61.2%) |
| Source registration precision | 4/4 (100%) | 8/9 (88.9%) |
| Source registration recall | 4/91 (4.4%) | 8/91 (8.8%) |

[No shared operations were lost or gained](evidence/phase19-impact.json). The additional entries reached operations already attributed to another start. Of 194 missed positives, 183 had no entry, ten had missing or ambiguous definitions and one had no path. The automatic labels include 244 direct positives, 256 one-helper positives, 34 easy negatives and 56 competing-operation controls. Both versions rejected all 90 negatives. These are source pairs. **No comprehensive precision or recall estimate for runtime accessibility is available.**

The separate [source audit](data/phase19/audit.json) supported 18 of 19 sampled paths (94.7%). One project had no eligible sample. In Datasette the caller at [cli.py line 184](https://github.com/simonw/datasette/blob/0.65.1/datasette/cli.py#L184) omits config_dir, whose default is None. The [file read](https://github.com/simonw/datasette/blob/0.65.1/datasette/app.py#L230) requires a truthy value. The graph correctly connects the constructor but overstates this path's feasibility. The source check was performed after scoring, with no independent human adjudication.

### How much depends on inferred starts?

| Policy for typed and documented candidates | Python coverage | First-party coverage | Path recall |
|---|---:|---:|---:|
| Keep candidates | 653/1,370 | 588/871 | 306/500 |
| Require identical shipped file | 651/1,370 | 586/871 | 306/500 |
| Require direct consumer or published registration | 424/1,370 (30.9%) | 359/871 (41.2%) | 127/500 (25.4%) |

These filters retain all other entry types. Each rejected all 90 negative controls. The 78 corroborated inferred starts alone reach 149 distinct Python operations. Do not call all 424 operations externally verified. Existing framework, main-guard and export entries can still supply paths. The stricter policy and consumer search are supplementary analyses after the frozen comparison. They leave the source graph unchanged.

### Registration coverage

The [independent wheel reference](data/phase19/distributions.json) contains 91 module-and-attribute registrations and two module-only plugins excluded from this task. The source comparison requires a resolved function matching kind, registration name, module and attribute. It groups plugin kinds together for baseline comparability. Class targets and aliases still count against recall. Of 91, Bandit contributes 54 and nbconvert contributes 16. The extra prediction is Pluggy's documentation example, which defines its own package. Report it as a false positive against the main wheel. Do not remove the example or tune rules on this cohort.

A separate [lookup using the actual wheel registrations](evidence/phase19-targets.json) bound 64 targets to exact source functions, identified two class declarations, left 23 unresolved and lacked a unique matching source for two. This includes callbacks, decorators and plugins. The wheel supplied those targets, so 64/91 is a reconciliation rate, not blind recall. The eight registrations predicted from source and confirmed by metadata reach 73 operations.

Both the source layout test and the exact-file test matched the independent AST presence labels on 2,621 positives and one negative, yielding 100% measured precision and recall for that narrow task. Accepting every candidate would already achieve 99.96% precision. The single negative provides little evidence about rejection of unshipped code.

### Project breakdown

The [source results](evidence/phase19-python-hold.json) and [baseline](evidence/phase19-python-old.json) include per-case outcomes and failure reasons. Dashes indicate no denominator. Shipped is a count of byte-matched inferred definitions. Corroborated requires a registration or a direct cross-distribution call. Routes count predictions that matched the published module and attribute. Coverage and path metrics use the standard unfiltered graph.

| Release | Shipped / inferred | Corroborated | Routes / declared | Coverage | Path precision | Path recall |
|---|---:|---:|---:|---:|---:|---:|
| bandit | 105/105 | 32 | 0/54 | 102/333 (30.6%) | 27/27 (100.0%) | 27/29 (93.1%) |
| check-manifest | 33/33 | 1 | 2/2 | 35/118 (29.7%) | 23/23 (100.0%) | 23/86 (26.7%) |
| datasette | 51/51 | 1 | 0/1 | 45/88 (51.1%) | 27/27 (100.0%) | 27/45 (60.0%) |
| jupyter-client | 264/264 | 0 | 0/4 | 103/148 (69.6%) | 25/25 (100.0%) | 25/37 (67.6%) |
| jupyter-core | 42/42 | 6 | 2/3 | 56/67 (83.6%) | 41/41 (100.0%) | 41/41 (100.0%) |
| nbconvert | 105/106 | 0 | 0/16 | 90/132 (68.2%) | 54/54 (100.0%) | 54/65 (83.1%) |
| nbformat | 139/139 | 0 | 0/1 | 6/22 (27.3%) | 2/2 (100.0%) | 2/2 (100.0%) |
| pip-tools | 97/97 | 0 | 0/2 | 50/53 (94.3%) | 18/18 (100.0%) | 18/18 (100.0%) |
| pluggy | — | 0 | — | — | — | — |
| pycodestyle | 73/73 | 0 | 1/1 | 8/14 (57.1%) | 9/9 (100.0%) | 9/9 (100.0%) |
| pydocstyle | 17/17 | 0 | 1/1 | 40/41 (97.6%) | 4/4 (100.0%) | 4/4 (100.0%) |
| pyflakes | 18/18 | 0 | 0/1 | 4/9 (44.4%) | 7/7 (100.0%) | 7/10 (70.0%) |
| pyperf | — | 0 | 1/3 | 8/56 (14.3%) | 3/3 (100.0%) | 3/75 (4.0%) |
| pytest-xdist | 174/174 | 0 | — | 7/48 (14.6%) | 6/6 (100.0%) | 6/7 (85.7%) |
| readme-renderer | 5/5 | 0 | — | 2/2 (100.0%) | 1/1 (100.0%) | 1/1 (100.0%) |
| requests-html | 22/22 | 0 | — | 1/7 (14.3%) | — | 0/5 (0.0%) |
| rich | 384/384 | 38 | — | 15/61 (24.6%) | 6/6 (100.0%) | 6/6 (100.0%) |
| sqlite-utils | 159/159 | 0 | 0/1 | 17/23 (73.9%) | 34/34 (100.0%) | 34/37 (91.9%) |
| textual | 926/926 | 0 | — | 45/106 (42.5%) | 19/19 (100.0%) | 19/23 (82.6%) |
| tqdm | 7/7 | 0 | 1/1 | 19/42 (45.2%) | — | — |

## Implementation and replay

[Python's importlib.metadata documentation](https://docs.python.org/3/library/importlib.metadata.html) distinguishes distributions from import packages. Previously this API checked trusted dependency versions. The existing source parser also read selected pyproject.toml targets directly. [Phase 19](portal/review_access.py) uses EntryPoint to parse literal project, Poetry, setup.cfg and restricted setup.py declarations. It treats duplicate conflicting targets as unresolved and never executes setup.py. Manifest links point at the file rather than an exact declaration line. Dynamic build configuration, nonstandard package layouts, class re-exports, conditional registrations and inherited methods can defeat resolution.

The default report shows evidence by inferred entry. For stronger checks, pass a trusted, replayed report and explicitly selected local wheel. [The verifier](tools/python_wheel.py) checks SHA-256, distribution name and version, reads only fixed metadata filenames via Distribution.at and compares Python file hashes. It never uses EntryPoint.load, discovers packages from the host environment or extracts arbitrary archive paths. Supply trusted pins and run in the scanner environment. Byte identity is intentionally conservative about repackaged source.

```bash
python3 -m tools.python_wheel SITE/ID/report.json WHEEL --name NAME --version VERSION --sha256 SHA256
python3 -m tools.python_external_access SITE PINS.json WHEEL_DIRECTORY > external.json
```

The second command accepts a [pin map](data/phase19/wheels.json) keyed by site project ID. The output maps evidence to function indices, source files, lines and names. The [consumer check](tools/python_consumers.py) uses LibCST qualified names with import evidence. It excludes same-distribution references and ambiguous providers. Receiver inference, indirect aliases and re-export chains are outside this check. Files over 250,000 characters are omitted. No consumer file was listed as omitted in this run. Unsupported LibCST metadata can also leave a file without matches. Keep this explicit artifact analysis separate from normal source replay.

### Evaluation integrity

The [protocol](data/phase19/protocol.md), registry and parser reference cases were frozen before scoring. The first launch required normalizing three registry filenames and matching keys from underscores to hyphens. The original source scan then exposed an existing sort error comparing a missing import member with a string. Both versions received the [same ordering fix](data/phase19/baseline.patch). See the [preflight](data/phase19/preflight.txt) and [final](data/phase19/generator.txt) generator digests. Source pins, cases, outcomes expected by the labels and entry rules were unchanged. This is a paired rerun following a compatibility repair. Retire the cohort to regression use.

The scans enumerated 1,347 Python files with 12 skipped files and nine semantic omissions. The full inventory included 871 first-party candidates, 284 example, 129 test, 72 utility and 14 dependency operations. No operations were inventoried in Pluggy. Pluggy and tqdm supplied no automatic path cases. The denominator for inferred starts is empty in Pluggy and pyperf. The projects are distinct from earlier cohorts by repository, not guaranteed independent by ecosystem or shared source.

Use Python 3.12 and the trusted dependencies from [Phase 18](PHASE18.md#reproduction). Place each repository at its [pinned tag](data/phase19/projects) in ../hold19/ID and the wheels from wheels.json in ../w19 under their recorded filenames. Check hashes before processing. Do not install target wheels.

```bash
sha256sum -c data/phase19/pins.sha256
sha256sum -c data/phase19/labels.sha256
python3 -m tools.python_wheel_reference data/phase19/wheels.json ../w19 >../wheels19.json
cmp ../wheels19.json data/phase19/distributions.json
python3 -m tools.python_contrasts data/phase19/projects ../hold19 >../pairs19.json
cmp ../pairs19.json data/phase19/labels.json
python3 -m tools.check_python_labels ../hold19 data/phase19/labels.json >../kinds19.json
cmp ../kinds19.json data/phase19/kinds.json
git worktree add --detach ../parent19 8c78b6a014a8cc4a8e67b4a2c118249f03e738a6
git -C ../parent19 apply "$PWD/data/phase19/baseline.patch"
npm ci --prefix ../parent19/portal/compiler --ignore-scripts --no-audit --no-fund
npm ci --prefix portal/compiler --ignore-scripts --no-audit --no-fund
registry="$PWD/data/phase19/projects"
(cd ../parent19 && python3 -m tools.benchmark ../oldsite19 --registry "$registry" --clones ../hold19 --sample 0)
python3 -m tools.benchmark ../holdsite19 --registry "$registry" --clones ../hold19 --baseline ../oldsite19 --sample 0
python3 -m tools.python_benchmark ../oldsite19 data/phase19/labels.json --kinds data/phase19/kinds.json
python3 -m tools.python_benchmark ../holdsite19 data/phase19/labels.json --baseline ../oldsite19 --kinds data/phase19/kinds.json
python3 -m tools.python_benchmark ../holdsite19 data/phase19/labels.json --audit data/phase19/audit.json
python3 -m tools.python_access_benchmark data/phase19 ../oldsite19 ../holdsite19 ../w19
python3 -m tools.wheel_targets ../holdsite19 data/phase19/wheels.json ../w19
python3 -m tools.python_consumers ../holdsite19 data/phase19/wheels.json ../w19
python3 -m tools.python_external_access ../holdsite19 data/phase19/wheels.json ../w19 --labels data/phase19/labels.json
python3 -m tools.check_discovery ../holdsite19
python3 -m tools.check_reader_privacy --site ../holdsite19
python3 -m tools.check_review --site ../holdsite19 --chromium /path/to/chromium
python3 -m unittest discover
```

Both [site builds](evidence/phase19-summary.json) passed replay. The full suite passed 690 tests. All 80 offline browser checks passed across the 20 current reports. The [three prior applications](evidence/phase19-reference.json) lost no operation links. [Call controls](evidence/phase19-calls.json) retained 19/19 links. [Registration controls](evidence/phase19-controls.json) yielded 26 correct, eight unresolved, one extra, no wrong links and no missed registrations.

The next evaluation should include a separate, independently chosen downstream corpus, more non-shipping lookalikes and source checks for guard feasibility. Keep command discovery accuracy separate from lookup using supplied wheel metadata.
