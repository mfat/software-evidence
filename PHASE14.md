# Phase 14 · Reusing compiler evidence

**On five fresh releases the scanner attributed 138 of 689 operations (20.0%), up from 131 (19.0%). It recovered the same 6 of 25 expected flows (24% recall).** All seven gains came from distinguishing libuv platform implementations. Internal C header declarations are possible entry points. They do not prove that a public caller reaches the implementation. Keep the product in preview.

## Research and engineering decisions

I checked upstream documentation before choosing the adapters. This is a review of available capabilities, not a head-to-head benchmark of third-party tools.

| Problem | Existing capability | What the repository now does |
|---|---|---|
| Parser recovery | [Tree-sitter ERROR and MISSING nodes](https://tree-sitter.github.io/tree-sitter/using-parsers/queries/1-syntax.html) and [TypeScript compiler API](https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API) | Keep original byte positions. Accept TypeScript recovery only for missing commas or semicolons when the official compiler reports no syntax errors. Reject discarded syntax subtrees. Report recovery lines and compiler availability in the reader. |
| Build-specific C | [Clang JSON compilation database](https://clang.llvm.org/docs/JSONCompilationDatabase.html), [libclang cursors](https://clang.llvm.org/doxygen/structCXCursor.html) and [clangd indexing](https://clangd.llvm.org/design/indexing.html) | Extend the existing isolated libclang tool with explicit translation unit selection and filtered arguments. Keep compiler identities and diagnostics in a separate report. Default source discovery groups definitions by directly included header and recognizes C linkage blocks. |
| Inherited and dynamic callbacks | [Python asyncio protocol contract](https://docs.python.org/3/library/asyncio-protocol.html), [CPython streams](https://github.com/python/cpython/blob/main/Lib/asyncio/streams.py) and [symbol tables](https://docs.python.org/3/library/symtable.html) | Reuse the existing model for bounded single-base ancestry. Add candidate callbacks for a dictionary comprehension over dir(self) with a literal prefix, getattr, matching lookup and subsequent invocation. Arbitrary computed registrations remain unresolved. |
| Injected receivers | [TypeScript TypeChecker](https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API) and [Node declarations](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/node) | Resolve call signatures against pinned declarations. A matching contextual property with one observed Node implementation is labeled a possible provider. Python helper propagation now handles constructed arguments, typed variables and keywords. Conflicting evidence blocks inference. |
| Operation semantics | [Python pathlib](https://docs.python.org/3/library/pathlib.html) and existing declaration links | A file-like spelling resolved to a local Python method gets a separate unknown-effect category in the graph. Preserve the raw inventory and follow the implementation for actual effects. A local wrapper may still perform I/O. |

The [compiler host](portal/compiler/analyze.cjs) provides one in-memory source file and selected trusted declaration files. It does not read the target's tsconfig, install target packages, emit code or run a target plugin. The host and lockfile are included in generator identity. This is deliberately incomplete for cross-file imports. A resolved signature does not establish type correctness. Missing tools or compiler failure leave ordinary Tree-sitter results available for syntactically clean files.

### Alternatives considered

- [Pyright's command-line interface](https://github.com/microsoft/pyright/blob/main/docs/command-line.md) reports diagnostics. [LibCST's TypeInferenceProvider](https://libcst.readthedocs.io/en/latest/metadata.html) depends on Pyre. [Jedi](https://jedi.readthedocs.io/en/latest/docs/api.html) supports inference with environment and import-path controls. A separate project-aware Python worker would need an isolated, reproducible import environment. The current Python changes reuse the existing AST, symbol table and call graph. They are narrow rules, not a replacement Python type checker.
- [CodeQL's JavaScript models](https://codeql.github.com/docs/codeql-language-guides/customizing-library-models-for-javascript/) can express callback and library semantics. [GitHub describes separate availability for private repositories](https://docs.github.com/en/code-security/concepts/code-scanning/codeql/codeql-cli). Keep that route optional for eligible installations. A required database build and availability assumptions would limit the portable workflow.
- clangd provides a project index. The existing libclang worker already extracts declaration identities, so a second indexing service was unnecessary for this increment. For JavaScript module resolution and C build variants, evaluate the native project indexes before writing further source rules.

## Independent measurements

The [protocol](data/phase14/PROTOCOL.md), [pins](data/phase14/projects/) and [generator digest](data/phase14/generator.sha256) preceded source inspection. I traced [five positive and three negative pairs per project](data/phase14/labels.json) before either run. Both versions used the same releases and default roots with no profiles. The Phase 14 run included the TypeScript compiler. No external build database was supplied and the optional Clang results did not enter these scores. No applications ran. These are small purposive samples, reviewed by the implementer without a second reviewer. Retire this cohort to regression use.

| Repository | Phase 13 | Phase 14 | First-party paths | Pair recall | Audited precision |
|---|---:|---:|---:|---:|---:|
| [Flask 3.0.3](https://github.com/pallets/flask/tree/c12a5d874c5a014495eb2db8a73f40037bc813ac) | 20/23 | 20/23 | 18/21 | 5/5 | 5/5 |
| [libuv 1.48.0](https://github.com/libuv/libuv/tree/e9f29cb984231524e3931aa0ae2c5dae1a32884e) | 94/306 | 101/306 | 60/228 | 0/5 | 5/5 |
| [node-fs-extra 11.2.0](https://github.com/jprichardson/node-fs-extra/tree/5d4bf0b1b9886a2842949aded25c8a16b5d39452) | 0/266 | 0/266 | — | 0/5 | — |
| [rimraf 6.0.1](https://github.com/isaacs/rimraf/tree/21560c7cdb46c039fccfd3f5fb4218946489881a) | 1/4 | 1/4 | 1/1 | 1/5 | 1/1 |
| [Tornado 6.4.2](https://github.com/tornadoweb/tornado/tree/a5ecfab15e52202a46d34638aad93cddca86d87b) | 16/90 | 16/90 | 7/61 | 0/5 | 5/5 |
| **Pooled** | **131/689** | **138/689** | **86/311** | **6/25** | **16/16** |

- **Coverage** counts identified sites with any candidate trigger. All 689 sites survived, with seven gains and zero losses. First-party candidate coverage went from 79/311 (25.4%) to 86/311 (27.7%). The heuristic separated 266 test sites, 100 example sites and 12 utility sites. Three Tornado bootstrap witnesses are maintenance code still classified as first-party. All 384 inventory files were read. Of 477 entry candidates, 19 were unresolved. No traversals hit reported limits.
- **Precision and recall** require exact entry definition and operation location pairs. Both versions yielded 6 TP, 0 FP, 19 FN and 15 TN. Pair precision was 6/6, entirely from Flask and rimraf. It is undefined on the other three. Easy negatives include missing sites. The separate prediction audit checked up to five first-party witnesses per release by hash. All 16 sampled paths per version had source support, including conditional and platform-specific paths. Fifteen witnesses were shared. Neither audit establishes general precision. A dash means no denominator.
- **Misses** include eight missing entries (three libuv public routes and five Tornado paths), ten missing or ambiguous sites (two libuv operations, five node-fs-extra operations and three rimraf operations), and one disconnected rimraf path. All 266 node-fs-extra operations came from tests. The production wrapper delegates through local modules and graceful-fs. The default engine has no verified cross-file binding for this chain. These failures warrant attention before extending the operation vocabulary.

[Comparison](evidence/phase14-summary.json) · [Baseline totals](evidence/phase14-old-pooled.json) · [Current totals](evidence/phase14-hold-pooled.json) · [Before paths](evidence/phase14-old.json) · [After paths](evidence/phase14-hold.json) · [Before audit](data/phase14/audit-old.json) · [After audit](data/phase14/audit-hold.json)

## Regression evidence

On the [previous cohort](evidence/phase14-regression.json), coverage rose from 57/295 to 136/303. [Labeled recall](evidence/phase14-retest.json) rose from 6/25 to 15/25. The scanner recovered three additional SMTP paths, three Mongoose paths and three TypeScript paths. The parser recovered path-scurry at line 2361. Click's formatter no longer counts as a confirmed file operation in the graph. Category shifts count as removal and addition in the generic site comparison.

On the [three original projects](evidence/phase14-reference.json), attribution stayed at 2,845/5,676. The [category-aware comparison](evidence/phase14-reference-gaps.json) tracks four SSH Pilot local methods separately while requiring unchanged owned call spans. [Call controls](evidence/phase14-calls.json) remained 24/24. [Registration controls](evidence/control-sample-v9.json) retained 26 correct, eight unresolved, one extra, zero wrong and zero missed. [Discovery counts](evidence/discovery-v9.json) and [gap counts](evidence/gaps-v9.json) remain separate.

## Reproduce

Use Git, Python 3.12 and Node.js (tested with 24.24.0). Run the installation commands in the trusted scanner checkout. Keep release clones at ../hold14/PROJECT_ID with HEAD on the registered tag. Build ../oldsite14 from [the parent](https://github.com/mfat/software-evidence/tree/5fc67bff09fb48faad2bfe55d7654703cced06f1) using its own tools.benchmark, an absolute registry path and the same clones.

```bash
python3 -m pip install --only-binary=:all: -r requirements-parsers.txt
npm ci --prefix portal/compiler --ignore-scripts --no-audit --no-fund
sha256sum -c data/phase14/labels.sha256
python3 -m tools.benchmark ../holdsite14 --registry data/phase14/projects --clones ../hold14 --baseline ../oldsite14 --sample 0
python3 -m tools.flow_benchmark ../oldsite14 data/phase14/labels.json --audit data/phase14/audit-old.json
python3 -m tools.flow_benchmark ../holdsite14 data/phase14/labels.json --audit data/phase14/audit-hold.json
python3 -m tools.check_reader_privacy --site ../holdsite14
python3 -m tools.check_review --site ../holdsite14 --chromium /path/to/chromium
```

The benchmark performs Git replay. The browser check requires Playwright. A changed sample needs fresh review. For new independent claims use another reserved cohort.

### Optional Clang worker

Run in a disposable isolated environment with trusted include directories. Use a reviewed arguments-form database with one record per selected unit, relative to the clone or using its absolute checkout path. The adapter rejects shell commands without argument arrays, unsupported options, response files, outside include paths and duplicate configurations. It ignores the compiler executable and never launches it. It applies supported language modes, definitions and include paths to the existing filtered virtual-source worker. Header filtering, ignored flags and absent dependencies can change preprocessing. A clean diagnostic count cannot prove build parity. The output lists omitted units, diagnostics, database digest and cross-unit edges whose endpoints have no compiler errors. This separate evidence does not rewrite the portable graph.

```bash
python3 -m pip install --only-binary=:all: -r requirements-clang.txt
python3 -m unittest discover
python3 -m tools.clang_calls CLONE REPORT /absolute/trusted/includes --database compile_commands.json
```

The [fixture](tests/test_phase14.py) selects two units and a feature macro, omits a conflicting stub, and verifies the actual libclang call target. The fresh benchmark used no build flags or generated build files.
