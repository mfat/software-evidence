# Phase 15 · Python behavioral discovery

**On 20 unseen repositories, Python operation attribution rose from 577/1,343 (43.0%) to 674/1,343 (50.2%). The scanner recovered 46/73 expected paths (63.0%), up from 33/73 (45.2%).** Keep the product in preview. An entry candidate shows where a path could start. It does not show that a user or an external caller can reach that entry.

## Research and implementation

- [PEP 8](https://peps.python.org/pep-0008/#public-and-internal-interfaces) describes documentation and export conventions. A docstring alone is weaker evidence than a documented public contract. [The new candidate finder](portal/review_python_api.py) uses [Python AST](https://docs.python.org/3/library/ast.html) and the existing [symbol table](https://docs.python.org/3/library/symtable.html) pipeline. It labels named, documented functions and methods in conventional module paths separately, including functions under simple hasattr guards. It skips private names, duplicate bindings, wildcard imports, internal docstring prefixes, non-product path groups and modules mentioning __all__. Explicit API discovery still runs independently. Decorators and runtime rebinding can change availability.
- [PyPA layouts](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/) and [Python imports](https://docs.python.org/3/tutorial/modules.html) informed [module resolution](portal/review_semantics.py). Index the conventional src root and follow up to eight unambiguous direct from-import re-exports. Stop on conflicts and cycles. This models a subset of imports without executing modules or inferring the installed environment.
- [Transport detection](portal/review_transport.py) parses short forward annotations as syntax. It recognizes imported network protocols in Optional and nullable unions. A possible network operation still depends on the receiver at runtime.
- [Parso](https://parso.readthedocs.io/en/latest/docs/parser-tree.html) independently [checks source coordinates](tools/check_python_labels.py) and separates lexical from cross-function pairs. It cannot certify reachability. [Jedi inference](https://jedi.readthedocs.io/en/latest/docs/api.html) can return multiple targets. [LibCST metadata](https://libcst.readthedocs.io/en/latest/metadata.html) supports project-wide name resolution. Both merit a controlled comparison for the remaining misses. [Pyright JSON](https://github.com/microsoft/pyright/blob/main/docs/command-line.md) supplies diagnostics and [CodeQL](https://codeql.github.com/docs/codeql-language-guides/analyzing-data-flow-in-python/) supports interprocedural queries. Neither directly supplies the portal's entry and operation evidence. These alternatives were researched only. The scanner requires no new third-party Python runtime package.

## Holdout results

[Protocol](data/phase15/PROTOCOL.md) · [Revisions](data/phase15/projects) · [Frozen generator](data/phase15/generator.txt) · [Source labels](data/phase15/labels.json) · [Parso classifications](data/phase15/kinds.json)

The same default scanner and full portable roots ran twice per release for Git replay, with no repository profiles. I selected the 73 expected and 40 forbidden pairs from source before running either version. This is a purposive sample of source paths including backend methods and test utilities. It is not representative of all possible workflows. The implementer labeled and audited the sample without a second reviewer. The earlier proposed target of 500 independently reviewed flows remains open.

Coverage counts operations in Python files with at least one candidate entry. Precision is TP/(TP+FP) and recall is TP/(TP+FN) on exact entry and operation pairs. A missing definition, site or path counts as a miss for a positive. Missing negatives can make precision look better. A dash indicates no prediction.

| Repository | Phase 14 coverage | Phase 15 coverage | First-party paths | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| [aiohttp v3.11.11](https://github.com/aio-libs/aiohttp/tree/8aaaba3ec798327ab5ab52c977fb7395b56c54a4) | 33/57 | 33/57 | 27/38 | 1/1 | 1/5 |
| [anyio 4.7.0](https://github.com/agronholm/anyio/tree/c967f5c644b4e535af4cb230d9bcb8be06e2559f) | 10/57 | 10/57 | 10/57 | — | 0/3 |
| [black 24.10.0](https://github.com/psf/black/tree/1b2427a2b785cc4aac97c19bb4b9a0de063f9547) | 28/61 | 36/61 | 36/57 | 4/4 | 4/5 |
| [build 1.2.2.post1](https://github.com/pypa/build/tree/2f667024a90718da24c5bdfdb264944436adf82e) | 6/16 | 6/16 | 0/0 | 1/1 | 1/3 |
| [filelock 3.16.1](https://github.com/tox-dev/filelock/tree/c2c43e456b4369ecac8c932115e41b3addc5c3d6) | 14/20 | 14/20 | 14/20 | 1/1 | 1/3 |
| [gunicorn 23.0.0](https://github.com/benoitc/gunicorn/tree/411986d6191114dd1d1bbb9c72c948dbf0ef0425) | 67/204 | 91/204 | 89/168 | 2/2 | 2/4 |
| [httpcore 1.0.7](https://github.com/encode/httpcore/tree/a1735520e3826ccc861cdadf3e692abfbb19ac6a) | 3/11 | 3/11 | 3/11 | 2/2 | 2/3 |
| [httpx 0.28.1](https://github.com/encode/httpx/tree/26d48e0634e6ee9cdc0533996db289ce4b430177) | 4/4 | 4/4 | 4/4 | 3/3 | 3/3 |
| [installer 0.7.0](https://github.com/pypa/installer/tree/b1d39180f8548820d09ce992dfadff0a42242c48) | 1/5 | 4/5 | 4/4 | 5/5 | 5/5 |
| [jinja 3.1.5](https://github.com/pallets/jinja/tree/877f6e51be8e1765b06d911cfaa9033775f051d1) | 21/26 | 23/26 | 23/26 | 3/3 | 3/3 |
| [paramiko 3.5.0](https://github.com/paramiko/paramiko/tree/23f92003898b060df0e2b8b1d889455264e63a3e) | 54/113 | 75/113 | 64/72 | 4/4 | 4/4 |
| [pipx 1.7.1](https://github.com/pypa/pipx/tree/4462299fa391b7349074facc39c73767853c9d02) | 159/189 | 160/189 | 160/181 | 3/3 | 3/4 |
| [platformdirs 4.3.6](https://github.com/tox-dev/platformdirs/tree/bc0405cb9c9439e6923b2dc090f91ad5daaf7dec) | 7/17 | 7/17 | 7/17 | 3/3 | 3/3 |
| [psutil release-6.1.1](https://github.com/giampaolo/psutil/tree/58552f6aa9f7dfb964596e28519ad77b8374defd) | 2/54 | 2/54 | 2/44 | 1/1 | 1/3 |
| [starlette 0.41.3](https://github.com/encode/starlette/tree/1a8efba9c802c0631c827ce431af9b0546e34ccd) | 0/1 | 0/1 | 0/1 | — | 0/3 |
| [trio v0.28.0](https://github.com/python-trio/trio/tree/e5e17efe2066fde366b31872d876cc9b7e4a0581) | 16/206 | 19/206 | 18/74 | 3/3 | 3/3 |
| [virtualenv 20.28.0](https://github.com/pypa/virtualenv/tree/bfc04e3616d66edc55a31b9627bc5ef35efdf62a) | 129/161 | 133/161 | 131/156 | 4/4 | 4/4 |
| [watchdog v6.0.0](https://github.com/gorakhargosh/watchdog/tree/76c091dc8841de1d1a1cd6511bb509fe4f058de6) | 4/46 | 21/46 | 19/38 | 3/3 | 3/3 |
| [werkzeug 3.1.3](https://github.com/pallets/werkzeug/tree/6389612fd1ee1bd93579eed5026e8fd471d04abd) | 15/50 | 25/50 | 23/39 | 3/3 | 3/4 |
| [wheel 0.45.1](https://github.com/pypa/wheel/tree/7855525de4093257e7bfb434877265e227356566) | 4/45 | 8/45 | 8/38 | — | 0/5 |
| **Pooled** | **577/1,343** | **674/1,343** | **642/1,045** | **46/46** | **46/73** |

- **97 gains across 11 repositories** with no losses, additions or removals in the Python inventory. Of these, 94 depend exclusively on documented candidates. Excluding those leaves 580/1,343 (43.2%) attributed. First-party candidate coverage rose from 545/1,045 (52.2%) to 642/1,045 (61.4%).
- **46 TP, 0 FP, 27 FN, 40 TN**, compared with 33 TP, 0 FP, 40 FN, 40 TN. Direct recall rose from 25/52 to 34/52 and indirect recall from 8/21 to 12/21. The sample found no false positives. Precision is undefined for AnyIO, Starlette and wheel. The [before](data/phase15/audit-old.json) and [after](data/phase15/audit-hold.json) source audits supported 18/18 sampled witnesses each. Build and Starlette had no first-party witness. Several samples were auxiliary, including Black's gallery, a psutil workflow and virtualenv maintenance code.
- **27 misses** include 19 absent entries, three missing or ambiguous definitions, three missing or ambiguous operations and two disconnected paths. Examples include an async backend in a private module, Starlette's stat calls and a file lock subclass reached through a base method. The tool still needs better evidence for exported backend classes and runtime dispatch.
- **941 Python files** include one skipped non-regular entry in aiohttp. Five files lacked semantic enrichment across HTTPX, Paramiko and Trio. Scope estimates include 127 test, 113 example, 36 utility, 16 generated and six dependency operations. The default scanner excludes directories such as tests and scripts. Path categories are heuristic. Across all file types there were 1,065 files, 110 unresolved entries out of 5,548 and four limited traversals in Jinja. The [full inventory](evidence/phase15-summary.json) includes 37 non-Python operations excluded above.

[Python baseline](evidence/phase15-python-old.json) · [Python results](evidence/phase15-python-hold.json) · [Baseline pooled](evidence/phase15-python-old-pooled.json) · [Current pooled](evidence/phase15-python-hold-pooled.json) · [All files before](evidence/phase15-old.json) · [All files after](evidence/phase15-hold.json)

## Regression checks

The [previous cohort](evidence/phase15-retest.json) recovered all five Tornado labels, up from zero. Flask retained five. On the [desktop references](evidence/phase15-reference.json), SSH Pilot reached 3,487/4,859 from 2,408/4,857 and TVHplayer reached 267/404 from 150/404. Documented candidates alone account for 1,042 and 117 current links respectively. The strict comparison rejected SSH Pilot's changed inventory. The site comparison records one changed mkdir category as removal and addition, plus two new network operations. [Call controls](evidence/phase15-calls.json) remained 24/24. [Registration controls](evidence/control-sample-v10.json) retained 26 correct, eight unresolved, one extra and zero wrong or missed.

## Reproduce

Use Python 3.12, Git and the [same trusted scanner dependencies](PHASE14.md#reproduce) for both worktrees. Clone the registered tags to ../hold15/ID and verify each commit. Install Parso 0.8.7 only for source label verification. Run these commands from the Phase 15 checkout with a sibling baseline checkout. Do not execute target code.

```bash
sha256sum -c data/phase15/pins.sha256
sha256sum -c data/phase15/labels.sha256
python3 -m tools.check_python_labels ../hold15 data/phase15/labels.json > ../verified-kinds.json
diff data/phase15/kinds.json ../verified-kinds.json
registry="$PWD/data/phase15/projects"
(cd ../parent15 && python3 -m tools.benchmark ../oldsite15 --registry "$registry" --clones ../hold15 --sample 0)
python3 -m tools.benchmark ../holdsite15 --registry "$registry" --clones ../hold15 --baseline ../oldsite15 --sample 0
python3 -m tools.python_benchmark ../oldsite15 data/phase15/labels.json --kinds data/phase15/kinds.json
python3 -m tools.python_benchmark ../holdsite15 data/phase15/labels.json --baseline ../oldsite15 --kinds data/phase15/kinds.json
python3 -m tools.python_benchmark ../holdsite15 data/phase15/labels.json --audit data/phase15/audit-hold.json
python3 -m tools.check_reader_privacy --site ../holdsite15
python3 -m tools.check_review --site ../holdsite15 --chromium /path/to/chromium
```

The [baseline](https://github.com/mfat/software-evidence/tree/3496ee48e7b4a66102191b8ea89bb6d785bb23da) uses its own generator. A changed witness requires fresh review. Treat these releases as regression fixtures from now on.
