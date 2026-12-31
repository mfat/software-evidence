# Phase 17 · Python analyzer comparison

**Keep the current graph. Pilot LibCST for missing operation sites first.** With the current entry policy the best simulated combination recovers 244 of 500 paths, up from 216. No production scanner or published inventory changed. This is a paired retrospective on [Phase 16](PHASE16.md), not a new holdout.

## 1. Static comparison

The [frozen labels](data/phase16/labels.json) cover 20 releases, 112 direct positives, 388 same-file one-helper positives and 87 easy negative controls without an explicit call. We read 282 Python files from pinned Git blobs without importing target projects. [Raw results](evidence/phase17-static.json) give zero-based pair indices per project, errors and pooled counts. A second run reproduced the JSON byte for byte.

| Method | Given start, direct + helper | Given start recall | Requiring current entry | Union with Phase 16 after entry check |
|---|---:|---:|---:|---:|
| Native local lookup / actual Phase 16 baseline | 102 + 320 | 84.4% | 216 (43.2%) actual | 216 |
| LibCST names alone | 112 + 208 | 64.0% | 144 (28.8%) | 233 |
| LibCST + Pyan3 | 112 + 379 | 98.2% | 244 (48.8%) | 244 |
| LibCST + code2flow | 112 + 379 | 98.2% | 244 (48.8%) | 244 |
| LibCST + Joern | 112 + 377 | 97.8% | 242 (48.4%) | 242 |

The native local diagnostic looks up existing sites and links given the start. The actual baseline comes from the original full pipeline. For alternatives we require a unique site owner at the endpoint line and API short name, either the start itself or one local link away. The entry check additionally requires a unique native definition and matching entry by file, line and name. Only 253 positive starts pass (50.6%). The JSON entry row measures eligibility only. It cannot classify a path.

[LibCST metadata](https://libcst.readthedocs.io/en/latest/metadata.html) supplies positions and qualified names. The operation vocabulary comes from the reference sampler. Extractors do not receive expected answers, but this shared vocabulary favors them. [Pyan3](https://github.com/Technologicat/pyan) uses references, [code2flow](https://github.com/scottrogowski/code2flow) uses its Python graph, and [Joern](https://github.com/joernio/joern/releases/tag/v4.0.722) uses same-file method-to-callee links. The first two process files separately. Joern processes renamed units together, limiting import resolution. One code2flow assertion in tox src/tox/tox_env/python/virtual_env/package/pyproject.py counted as empty edges. All nine shared misses involve coverage/sqldata.py rebinding os through isolate_module. Joern also missed two tox paths.

All path configurations rejected all 87 easy negatives (100% measured precision). These automatic labels cannot establish real-world precision, multi-hop performance, entry validity or whole-repository coverage. [Separate controls](experiments/phase17/decoys.py) show why. Of three intended paths and six decoys, the native lexical linker, Pyan3, code2flow and Joern each found three intended paths. All included a dead branch. Pyan3 also linked a bare reference, code2flow linked a shadowed name and Joern linked the shadow plus two wrong receivers. LibCST alone found one intended path and the dead branch. See [predictions](evidence/phase17-challenge.json). This diagnostic isolates link behavior, including syntactically valid but unreachable code.

## 2. Commercial static options

| Candidate | Evaluation and decision |
|---|---|
| [CAST Imaging Python](https://doc.castsoftware.com/technologies/python/com.castsoftware.python/1.6/) | Evaluate transaction entry discovery and framework links first. Require source-located exports. A [trial request](https://www.castsoftware.com/cast-imaging-trial) is needed. No measured score. |
| [SciTools Understand](https://docs.scitools.com/help/getting-started/download-and-account.html) | Compare call references, definitions and ambiguous targets against native edges. The [open-source license](https://docs.scitools.com/help/licensing/open-source-license.html) has eligibility and repository restrictions. No activated entitlement here. No measured score. |

No trial accounts created or source uploaded. On an authorized installation, import the 20 exact commits with default Python settings, freeze configuration before inspecting labels, export definition, caller, callee and effect locations plus entry evidence. Normalize paths and line numbers. Score native vendor paths separately from links paired with LibCST, both with supplied starts and independently discovered entries. Retain failures, run the decoys, record manual configuration, license scope, wall time and unique gains. Mark unsupported exports unavailable. Never count absent runs as zero.

## 3. Runtime evidence

[AppMap](https://github.com/getappmap/appmap-python) recorded select → cancel and select → save on a trusted specimen. Coverage.py contexts distinguished three versus four executed lines. The harness independently verified that only save created a file. The unused function was invisible. [Results](evidence/phase17-runtime.json) support an opt-in trace overlay with scenario provenance. Never infer absence from an unexecuted path.

## 4. Native GUI inventory

[Qt offscreen](evidence/phase17-qt.json) exposed four actions initially and five after expansion, including a shortcut. [GTK 3.24](evidence/phase17-gtk.json) exposed three then four using legacy GtkAction and Builder headlessly. Both retained disabled and hidden actions and observed activation of the late action. GTK4 and a working display were unavailable. These scripted fixtures do not establish application-wide discovery. [SSH Pilot template scan](evidence/phase17-templates.json) found 195 declarations, 98 explicit IDs and 10 XML signals in 22 UI files. Declarations include non-controls and omit Python-created objects and connections.

## 5. Automated exploration

[TESTAR](https://testar.org/download/) documents Windows desktop support and web-only Linux support. [Squish](https://www.qt.io/quality-assurance/download) requires trial access and its [GUI coverage feature](https://doc.qt.io/squish/qt-guicoverage.html) is experimental and unmaintained. Neither ran here. Compare Windows exploration and licensed Qt replay on resettable fixtures with fixed actions, time budgets and seeds. Count unique verified state/action pairs, repeatability, invalid actions and late controls versus scripted traversal. The 500 source paths lack runnable scenarios, input states and expected outputs, so runtime and GUI tools have no comparable 500-path score.

## 6. Incremental inventory

Adding sites with existing links reaches 238 (+22). Adding any of the three graph providers to native sites reaches 222 (+6). Gains are disjoint. Combining all reaches 244 (+28 across 11 projects, +5.6 percentage points). These are additional reference matches. The prior 42.9% inventory coverage metric has a different denominator and has not been remeasured.

| Project | Positive paths | Baseline | With sites | With all | Gain |
|---|---:|---:|---:|---:|---:|
| botocore | 28 | 20 | 20 | 20 | 0 |
| cachecontrol | 1 | 1 | 1 | 1 | 0 |
| celery | 28 | 18 | 22 | 22 | 4 |
| coveragepy | 28 | 11 | 12 | 13 | 2 |
| falcon | 5 | 2 | 2 | 2 | 0 |
| invoke | 25 | 14 | 15 | 15 | 1 |
| isort | 28 | 23 | 25 | 27 | 4 |
| luigi | 28 | 6 | 7 | 7 | 1 |
| mkdocs | 28 | 18 | 18 | 18 | 0 |
| pdm | 28 | 12 | 12 | 12 | 0 |
| pip | 28 | 1 | 1 | 1 | 0 |
| poetry | 28 | 13 | 20 | 20 | 7 |
| pre-commit | 28 | 3 | 4 | 4 | 1 |
| pyinfra | 27 | 11 | 11 | 11 | 0 |
| pylint | 27 | 18 | 18 | 18 | 0 |
| pytest | 27 | 7 | 7 | 7 | 0 |
| scrapy | 27 | 1 | 2 | 2 | 1 |
| setuptools | 27 | 15 | 17 | 17 | 2 |
| sphinx | 27 | 11 | 11 | 14 | 3 |
| tox | 27 | 11 | 13 | 13 | 2 |

## 7. Analyzer decisions

| Existing responsibility | Decision |
|---|---|
| Entry inference and framework registrations | Retain. Investigate the 247 excluded starts first. Independently distinguish real entries from internal helpers before expanding eligibility. |
| Alias resolution and operation identification | Supplement with LibCST behind a feature flag in a future pilot. Replace overlapping handwritten checks only after independent parity on aliases, shadowing and rebindings. Keep effect classification and provenance. |
| Call linking and semantic constraints | Retain. Trial Pyan3 as one optional corroborator with a mandatory call-expression check and receiver validation. Keep code2flow as a comparison. Neither adds unique gains over the other here. Joern adds no unique paths to justify a default JVM dependency. |
| Runtime and UI evidence | Supplement with explicit trusted AppMap scenarios and native state snapshots, keeping observed events separate from potential paths. |
| Audit and evidence graph | Retain stable IDs, typed operations, ambiguity and evidence trails. No wholesale replacement is justified. |

Before promotion freeze a new, independently adjudicated set including competing receivers, callbacks, cross-file paths, negative examples with real calls and entries outside public APIs. Compare precision, recall and actual inventory coverage separately with and without each provider. Require review of all regressions.

## Replay

Verify Phase 16 pins and labels and follow its replay instructions for ../hold16 and ../holdsite16. Use a separate trusted Python 3.12 environment. The GTK probe used system PyGObject. Use Java 21 and Joern CLI 4.0.722 on PATH. Use empty staging directories. Each Python probe prints JSON.

```sh
sha256sum -c data/phase16/{labels,pins}.sha256
python3 -m pip install libcst==1.10.0 pyan3==2.10.0 code2flow==2.5.1 appmap==4.0.0 coverage==7.18.1 PySide6-Essentials==6.12.1
python3 -m tools.joern_sources data/phase16/labels.json ../hold16 ../units17 >../index17.json
mkdir ../decoys17
cp experiments/phase17/decoys.py ../decoys17/
(
 cd ..
 export JAVA_TOOL_OPTIONS="-Xmx4g -XX:ActiveProcessorCount=4"
 joern-parse --language PYTHONSRC units17 -o graph17.bin
 joern-parse --language PYTHONSRC decoys17 -o decoy.bin
 for f in graph17 decoy; do
   joern --script software-evidence/experiments/phase17/edges.sc --param input="$PWD/$f.bin" --param output="$PWD/$f.tsv"
 done
)
python3 -W ignore -m tools.compare_python_graphs ../hold16 ../holdsite16 --joern ../graph17.tsv --index ../index17.json >../replay17.json
cmp ../replay17.json evidence/phase17-static.json
python3 -m experiments.phase17.challenge ../decoy.tsv
(cd experiments/phase17 && APPMAP=true python3 runtime.py)
QT_QPA_PLATFORM=offscreen python3 experiments/phase17/gui.py qt
/usr/bin/python3 -W ignore experiments/phase17/gui.py gtk
python3 experiments/phase17/ui_inventory.py ../sshpilot 82532a45b280146a6ce8b776a6fdc1264e6a3da6
python3 -m unittest tests.test_phase17
```
