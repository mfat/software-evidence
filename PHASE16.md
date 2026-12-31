# Phase 16 · Python type inference and behavioral paths

**On 20 newly reserved Python repositories the analyzer found 216 of 500 reference paths (43.2%), up from 140 (28%).** Most misses involved entry discovery. Precision on the labeled pairs was 216/216, with easy negatives and substantial uncertainty outside the sample. This remains a preview.

The 500 positives were sampled automatically from source before scoring. A separate parser checked their locations and helper references. These checks do **not** meet the earlier goal of 500 independently human-reviewed paths. An implementer audit covered one predicted path per repository on each version. The blind review workflow below supports a separate reviewer.

## Comparing the same source revisions

| Measure | Phase 15 with shared crash fix | Phase 16 |
|---|---:|---:|
| Python attribution | 2,305/5,796 (39.8%) | 2,915/6,796 (42.9%) |
| Excluding links requiring documented candidates | 1,827/5,796 (31.5%) | 2,368/6,796 (34.8%) |
| First-party candidate attribution | 1,907/3,647 (52.3%) | 2,382/4,335 (54.9%) |
| Precision on labeled pairs | 140/140 | 216/216 |
| Direct recall | 37/112 (33.0%) | 57/112 (50.9%) |
| One-helper recall | 103/388 (26.5%) | 159/388 (41.0%) |
| Total recall | 140/500 (28.0%) | 216/500 (43.2%) |
| Supported source witnesses | 20/20 | 20/20 |

- Of 610 additional covered operations, 544 came from 1,000 newly detected sites. Of the 5,796 shared sites, 66 gained a candidate entry and none lost one. Coverage on this fixed inventory reached 2,371/5,796 (40.9%). The 66 gains were concentrated in setuptools (63) and Celery (3). Recall rose in 15 repositories and fell in none.
- Jedi linked two calls in pip. The [factory](https://github.com/pypa/pip/blob/05293b6b55eca86490b7c2944bcc558a56064f0d/src/pip/_internal/cli/cmdoptions.py#L653) returns a TargetPython object. Its [caller](https://github.com/pypa/pip/blob/05293b6b55eca86490b7c2944bcc558a56064f0d/src/pip/_internal/commands/debug.py#L114) uses get_sorted_tags and format_given. Neither link increased shared-site coverage in pip. The evidence supports narrow factory resolution. It gives little information about broader type inference.
- The 284 missed positives divide into 214 missing entries, 49 missing or ambiguous operations, 13 disconnected paths and eight missing or ambiguous definitions. These are mutually exclusive first failure reasons. A missing operation can mask an entry failure. The scanner still misses many internal-module callables and dynamic registrations.

[Python baseline](evidence/phase16-python-old.json) · [Python results](evidence/phase16-python-hold.json) · [Baseline pooled](evidence/phase16-python-old-pooled.json) · [Current pooled](evidence/phase16-python-hold-pooled.json) · [Impact by project](evidence/phase16-impact.json) · [Full inventory](evidence/phase16-summary.json)

## Per-repository scores

Coverage is linked Python operations over identified Python operations. Precision and recall score exact source definition and operation location pairs. A missing entry or site is a miss for a positive. No target execution was attempted.

| Repository | Previous coverage | Current coverage | First party | Precision | Previous recall | Current recall |
|---|---:|---:|---:|---:|---:|---:|
| [botocore 1.35.90](https://github.com/boto/botocore/tree/b6f01fbfb029c981447d59dcd27e5b6bc768525b) | 75/196 | 84/207 | 78/196 | 20/20 | 6/28 | 20/28 |
| [cachecontrol v0.14.2](https://github.com/psf/cachecontrol/tree/928422d240d1f63284c8149903540d916705c31d) | 38/39 | 38/39 | 38/39 | 1/1 | 1/1 | 1/1 |
| [celery v5.4.0](https://github.com/celery/celery/tree/92514ac88afc4ccdff31f3a1018b04499607ca1e) | 129/347 | 145/372 | 125/216 | 18/18 | 12/28 | 18/28 |
| [coveragepy 7.6.9](https://github.com/nedbat/coveragepy/tree/daac76dde1681d968f37095cacc551b464888753) | 65/114 | 76/127 | 76/110 | 11/11 | 9/28 | 11/28 |
| [falcon 4.0.2](https://github.com/falconry/falcon/tree/4ac5ec6ff6c7502873bdb3b4d79af5c960126028) | 32/78 | 33/82 | 6/17 | 2/2 | 2/5 | 2/5 |
| [invoke 2.2.0](https://github.com/pyinvoke/invoke/tree/07b836f2663bb073a7bcef3d6c454e1dc6b867ae) | 13/28 | 16/34 | 16/30 | 14/14 | 12/25 | 14/25 |
| [isort 5.13.2](https://github.com/PyCQA/isort/tree/c655831799765e9593989ee12faba13b6ca391a5) | 12/23 | 33/57 | 33/57 | 23/23 | 10/28 | 23/28 |
| [luigi v3.5.2](https://github.com/spotify/luigi/tree/74e6e632f06f9713da2a68c8067dd0bf6a2b8826) | 84/494 | 99/548 | 91/152 | 6/6 | 6/28 | 6/28 |
| [mkdocs 1.6.1](https://github.com/mkdocs/mkdocs/tree/bb7e8b62185b11d9f59bb7f50b13c15134f62f8a) | 87/140 | 101/161 | 76/133 | 18/18 | 13/28 | 18/28 |
| [pdm 2.22.0](https://github.com/pdm-project/pdm/tree/be649542cc8ad52f756d64886991ce91edd7f448) | 180/337 | 204/380 | 204/379 | 12/12 | 7/28 | 12/28 |
| [pip 24.3.1](https://github.com/pypa/pip/tree/05293b6b55eca86490b7c2944bcc558a56064f0d) | 314/908 | 406/1142 | 119/449 | 1/1 | 0/28 | 1/28 |
| [poetry 1.8.5](https://github.com/python-poetry/poetry/tree/19a2f7bddb9bdf931a229ea0913a84021f3f9b93) | 74/139 | 78/144 | 47/81 | 13/13 | 9/28 | 13/28 |
| [pre-commit v4.0.1](https://github.com/pre-commit/pre-commit/tree/cc4a52241565440ce200666799eef70626457488) | 69/149 | 105/197 | 105/185 | 3/3 | 2/28 | 3/28 |
| [pyinfra v3.2](https://github.com/pyinfra-dev/pyinfra/tree/935ce07b2e3138590ee0574a86c5be7269e889a1) | 111/177 | 131/205 | 131/199 | 11/11 | 7/27 | 11/27 |
| [pylint v3.3.3](https://github.com/pylint-dev/pylint/tree/c28580be76fe1ec55a6cac41833c0bd68070d2f7) | 56/142 | 83/173 | 81/154 | 18/18 | 11/27 | 18/27 |
| [pytest 8.3.4](https://github.com/pytest-dev/pytest/tree/53f8b4e634c5066c4f797a87b20060edbb086240) | 68/788 | 76/863 | 74/146 | 7/7 | 5/27 | 7/27 |
| [scrapy 2.12.0](https://github.com/scrapy/scrapy/tree/b1f9e56693cd2000ddcea922306f726f3e9339af) | 36/195 | 36/198 | 21/156 | 1/1 | 1/27 | 1/27 |
| [setuptools v75.6.0](https://github.com/pypa/setuptools/tree/bf2ced2a61833915a307c73405da99b6408154c7) | 280/647 | 526/922 | 427/753 | 15/15 | 6/27 | 15/27 |
| [sphinx v8.1.3](https://github.com/sphinx-doc/sphinx/tree/a1510de4777eaa2e569435f95b05f6f3293d7035) | 512/751 | 571/837 | 560/778 | 11/11 | 10/27 | 11/27 |
| [tox 4.23.2](https://github.com/tox-dev/tox/tree/0447036240f4fe48605124635553c5bbf0469651) | 70/104 | 74/108 | 74/105 | 11/11 | 11/27 | 11/27 |

## What the sample measures

[Protocol](data/phase16/PROTOCOL.md) · [Release pins](data/phase16/projects) · [Labels](data/phase16/labels.json) · [Kinds](data/phase16/kinds.json) · [Before audit](data/phase16/audit-old.json) · [After audit](data/phase16/audit-hold.json)

The sampler reads pinned Git blobs, excludes common test, dependency and auxiliary directories and selects named functions and methods with recognizable standard-library calls. It includes internal modules and prioritizes paths with a same-module helper. It uses stable hashes and a round-robin allocation. CacheControl supplied only one eligible positive. Paths may share endpoints. A callable boundary is not necessarily a supported external API. This tests static source discovery, including the decision to expose each callable as an entry. It does not estimate the percentage of real user workflows discovered.

The AST sampler runs separately from the scanner. Parso checks source coordinates, lexical ownership, and each intermediate helper spelling and line. The controls pair a callable with no explicit calls to an unrelated operation. All 87 were rejected. These controls do not stress ambiguous runtime dispatch. The separate audit checks the shortest first-party witness for the first hash-ranked operation per repository, including possible platform-specific paths. It includes auxiliary code, such as documentation builders. Source support is weaker than runtime verification.

Across 3,991 Python files, the inventory parser skipped one intentionally invalid Pylint example. Semantic enrichment was unavailable for 35 files. Of 6,796 Python operations, the path heuristic counted 4,335 first-party candidates, 841 tests, 800 utilities, 715 dependency candidates, 83 examples and 22 generated candidates. The complete portable inventory adds eight non-Python operations. It recorded 430 unresolved entries out of 12,732 and no truncated traversals.

Both initially frozen versions crashed during the first build on an expression with no recognized argument in Pylint. Before scoring, both received the [same fallback](data/phase16/baseline.patch) returning an unresolved argument with an empty source trail. The [preflight identity](data/phase16/preflight.txt) and [final identity](data/phase16/generator.txt) differ. No selection, entry, operation or attribution rules were changed after opening the cohort. The samples remained fixed. Treat the results as a paired rerun following a compatibility repair. Retire these repositories to regression use.

On the [previous 20 releases](evidence/phase16-regression.json) recall rose from 46/73 to 49/73. The current fresh set has many more indirect cases, so comparing its absolute recall to the previous set would be misleading. See also [desktop regressions](evidence/phase16-reference.json), [call controls](evidence/phase16-calls.json) and [registration controls](evidence/control-sample-v11.json).

## Tool selection and boundaries

I reviewed upstream documentation before writing the adapters. These are engineering choices, not a head-to-head comparison of inference engines.

| Priority | Research and implementation | Boundary |
|---|---|---|
| Project-wide inference | [Jedi Project and Script](https://jedi.readthedocs.io/en/latest/docs/api.html) and [inference results](https://jedi.readthedocs.io/en/latest/docs/api-classes.html). [The worker](portal/review_jedi.py) builds one synthetic declaration model from the repository's indexed modules, then asks Jedi for the method at each supported receiver. | This is bounded inference on a projection. Jedi sees synthetic identifiers, methods, constructors and inheritance. Original target expressions, imports, plugin paths and metadata stay out of the worker. |
| Factories and injection | [FastAPI dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/) and [Python AST](https://docs.python.org/3/library/ast.html). Follow local and imported providers returning one known constructor, directly or through one temporary. Support inline calls, single local bindings and named Depends defaults. | Branch-dependent providers, arbitrary containers, decorated factories, dynamic replacement and most async injection remain open. |
| Inheritance and dispatch | Use the existing bounded base-class resolution and Jedi method inference on projected class definitions. Map the unique definition back to the original source. | Dynamic monkey-patching, descriptor behavior and external bases can invalidate static assumptions. A candidate method is not a recorded runtime target. |
| Framework entries | [Celery tasks](https://docs.celeryq.dev/en/stable/userguide/tasks.html), [Flask lifecycle decorators](https://flask.palletsprojects.com/en/stable/api/), [Django views](https://docs.djangoproject.com/en/5.2/ref/class-based-views/base/), [setuptools commands](https://setuptools.pypa.io/en/latest/userguide/extension.html) and [asyncio protocols](https://docs.python.org/3/library/asyncio-protocol.html). See [decorator rules](portal/frameworks.py) and [overrides](portal/review_public.py). | Registration or inheritance evidence alone cannot prove application startup or user access. |
| Standard library | Extend the existing [operation inventory](portal/py_inventory.py) for [OS operations](https://docs.python.org/3/library/os.html), [path queries](https://docs.python.org/3/library/os.path.html), glob, shutil and socket lookups. Require import evidence for these additions. | Additional metadata operations expand the denominator. The inventory still omits some calls. Metadata access does not imply reading file contents. |
| Independent evaluation | [AST sampling](tools/python_reference.py), [Parso source checks](tools/check_python_labels.py) and a [blind review queue](tools/python_pair_review.py). | The second parser checks source structure. No independent human adjudication was available for the 500 generated positives. |

[LibCST metadata](https://libcst.readthedocs.io/en/latest/metadata.html) was also considered. The existing AST and symbol table models already provide lexical positions. Jedi was chosen for method inference. The trusted worker uses isolated Python, disables dynamic parameter search and smart project paths, omits unsupported hierarchies and limits inference to 256 provider-method combinations and 30 seconds per invocation. Missing tools or wrong versions leave a visible status and no Jedi links. Match versions for replay.
## Reproduction

Use Python 3.12 and the trusted scanner dependencies described in [Phase 14](PHASE14.md#reproduce). Install the pinned tools in the same interpreter used for replay. Check out the registered tags at ../hold16/ID. Use the same scanner environment in both worktrees. Never install the target projects.

```bash
python3 -m pip install --only-binary=:all: -r requirements-python-analysis.txt
sha256sum -c data/phase16/pins.sha256
sha256sum -c data/phase16/labels.sha256
python3 -m tools.python_reference data/phase16/projects ../hold16 > ../reference.json
diff data/phase16/labels.json ../reference.json
python3 -m tools.check_python_labels ../hold16 data/phase16/labels.json > ../kinds.json
diff data/phase16/kinds.json ../kinds.json
git worktree add --detach ../parent16 e6e45ca8aee89bccd6d94771f038cda08477e3e1
git -C ../parent16 apply "$PWD/data/phase16/baseline.patch"
npm ci --prefix ../parent16/portal/compiler --ignore-scripts --no-audit --no-fund
registry="$PWD/data/phase16/projects"
(cd ../parent16 && python3 -m tools.benchmark ../oldsite16 --registry "$registry" --clones ../hold16 --sample 0)
python3 -m tools.benchmark ../holdsite16 --registry "$registry" --clones ../hold16 --baseline ../oldsite16 --sample 0
python3 -m tools.python_benchmark ../oldsite16 data/phase16/labels.json --kinds data/phase16/kinds.json
python3 -m tools.python_benchmark ../holdsite16 data/phase16/labels.json --baseline ../oldsite16 --kinds data/phase16/kinds.json
python3 -m tools.python_impact ../oldsite16 ../holdsite16
python3 -m tools.python_benchmark ../holdsite16 data/phase16/labels.json --audit data/phase16/audit-hold.json
python3 -m tools.check_reader_privacy --site ../holdsite16
python3 -m tools.check_review --site ../holdsite16 --chromium /path/to/chromium
```

For separate human review, export the following queue before sharing any predictions or labels. Review both endpoints and each intermediate call against the pinned source. Record reachable, unreachable or uncertain, with a reviewer and rationale. The validator checks completion and source identity. It cannot certify independence. Preserve original scores and publish adjudicated results separately.

```bash
python3 -m tools.python_pair_review data/phase16 > ../queue.json
python3 -m tools.python_pair_review data/phase16 --check ../completed.json
```
