# Software Evidence · Deterministic component and flow discovery

Review of [mfat/software-evidence at d082af1](https://github.com/mfat/software-evidence/tree/d082af1ded502153c0e04e63591aad7f6ef02acf) · 31 December 2026

## Decision

Keep the existing release scanner, evidence checks, offline reader and editable profiles. Build a reusable graph between the scanner and the reader. Ship the first version when a reviewer can select a control, follow supported calls across files, inspect possible effects, reverse the search and see exactly where the evidence stops. Keep author intent, possible paths and observed outcomes separately inspectable.

The first release can support Python and a narrower C subset. For other languages show the unsupported scope. A parser alone does not establish call targets. No model is needed for any milestone.

## What already exists

| Capability | Verified implementation | Remaining work |
|---|---|---|
| Source identity and replay | [Project scan](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/project_scan.py#L76-L158) reads pinned source, binds selected operations to blobs and spans and records skips. [Review validation](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review.py#L153-L269) checks derived data. | Extend replay to graph, adapter settings and derived views. |
| Symbols and calls | [Python AST and C tokens](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review_scan.py#L100-L260) yield functions, calls and duplicate-body candidates. [Linker](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review_scan.py#L261-L298) suggests unique same-file spellings. | Add scope-aware bindings, cross-file references, explicit uncertainties and stable occurrence IDs. |
| Components | [Architecture](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/architecture.py#L22-L104) uses project-specific path rules. [Review areas](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review.py#L90-L115) group operations by category. | Discover portable structural components. A category such as network can span several components. |
| Entry points | [Python events](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review_scan.py#L72-L99) recognize selected GTK/Qt-style registrations, actions and simple lambdas. [C events](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review_scan.py#L179-L243) recognize selected GLib signal patterns. | Distinguish syntax matches from confirmed framework registrations. Add startup, CLI, scheduled activity, plugins and other frameworks incrementally. |
| Workflows | [Profiles](https://github.com/mfat/software-evidence/tree/d082af1ded502153c0e04e63591aad7f6ef02acf/data/reviews/) supply goals, steps, criteria and design rules. [Derivation](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review.py#L90-L151) checks each step falls within one named definition. [Reader](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review.js#L99-L112) lists calls by line. | A valid step location does not establish an edge to the next step. Generate possible routes separately and compare each transition to the profile. |
| Value tracing | [Python tracer](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/py_paths.py#L131-L188) follows a selected parameter to an argument across supported calls. [Endpoint list](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/py_paths.py#L13) includes open, logging.info, os.replace and urllib.parse.urlsplit. | Reuse the bounded engine. Generate questions from effects and expand branch handling. General control flow, dependence analysis and slicing remain open. |
| Independent operation inventory | [Python](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/py_inventory.py#L107-L169), [C](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/c_inventory.py) and [portable facts](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/project_scan.py#L12-L55) identify selected operations, including files, processes, networking, credentials and plugins. Some rules rely on receiver names. | Attach operations to exact scopes. Provide reverse paths, unmatched operations and a distinction between syntactic candidates and supported API matches. |
| Test evidence | [Review scanner](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review_scan.py#L299-L340) indexes test call names. [Artifact importer](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review_artifacts.py#L26-L127) reads coverage.py contexts and SARIF. | Name overlap can be accidental. A shared context does not show ordering, a passing assertion or a user action. Import test outcomes and job completion separately. |
| Runtime behavior | [Isolated function selection](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/behavior_extract.py) and [AppImage exercises](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/desktop.py#L1-L63) already support selected behaviors. | Connect one real interaction, handler, operation and independent assertion to a single run. Broader runtime observation is optional. |
| Evidence presentation | [Offline reader](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review_page.py), [editable criteria](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review.js#L113-L132) and [site publishing](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/project_site.py#L148-L170) exist. | Add source-linked components, both search directions, explicit gaps and per-flow evidence. Keep current pages and exports. |

### Baseline for comparisons

The [repository’s recorded scan](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/ROADMAP.md#L13-L21) gives the following baseline. These figures were not regenerated for this review.

| Pinned release | Definitions | Control matches | Unresolved targets | Profile workflows |
|---|---:|---:|---:|---:|
| SSH Pilot v6.6.10 | 15,008 | 649 | 174 | 4 |
| Flickterm v0.1.16 | 1,033 | 28 | 4 | 2 |
| TVHplayer v4.9.1 | 3,284 | 237 | 72 | 3 |
| Total | 19,325 | 914 | 250 | 9 |

250 of 914 matched registrations lacked a target (27.4%). The other 664 are candidate links. Their accuracy and the number of missed controls are unknown. Nine workflows are supplied in profiles. Dividing nine by 914 would give a misleading coverage measure. No coverage.py or SARIF inputs were supplied for these three recorded builds.

## Two defects reproduced in the checked-out scanner

### 1. Local imports can link to the wrong function

Pass this source as bytes to review_scan._parse and then call _link with empty function and event lists.

```python
def send(): pass
def bind(widget):
    from other import send
    widget.connect('clicked', send)
    send()
```

Both targets pointed to definition 0, the file-level send. The binding inside bind comes from other. The [visitor](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review_scan.py#L125-L177) tracks parameters and some writes but misses this import binding. Extend [the shadowing regression tests](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/tests/test_review.py#L223-L245). With no source for other, both targets must remain unresolved. With a unique supported import, both must point to the other module. Include a control that removes the import and restores the local link.

### 2. A profile can hide a second control on the same line

```python
def save(): pass
def delete(): pass
def bind(a, b):
    a.connect('clicked', save); b.connect('clicked', delete)
```

The scanner found both events. Calling [review._derive](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/review.py#L136-L151) with a single step for bind at line 4 describing save returned an empty unassigned list. The join uses only file and line. Use exact event IDs. For old profiles with several matches, report ambiguity and leave both unassigned until explicitly selected. A new profile selecting save must leave delete visible.

## Implementation sequence

The filenames below for new modules are proposals. Keep the [existing roadmap](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/ROADMAP.md#L3-L11) open through the real interaction trial. Treat the two attribution errors as regressions. Do not make every later research item a prerequisite for the existing release decision.

### PR 1 · Repair attribution and freeze a benchmark

- In review_scan.py collect Python lexical bindings before resolving references. Handle aliases, imports, parameters, reassignment, nested scopes and shadowing. Stop on unsupported global, nonlocal, wildcard or dynamic binding patterns. Add exact columns and end positions for calls and registrations, including C token offsets.
- In review.py version the event reference format and validate target, revision and occurrence. Reject stale or mismatched IDs. Preserve old reports with their original verifier. Only migrate unambiguous single-event anchors and expose the migration.
- Add tests for both examples, an unrelated object with a connect method, repeated handlers, duplicate definitions and two operations on one line. Keep target-code execution sentinels.
- Create a versioned sample of manually enumerated controls from whole GTK, Qt and C screens, including missed registrations. Split by screen into development and held-out examples before tuning. Record exact locations and expected targets or ambiguity.

**Exit check** Both reproductions pass through the public build/check path. The historical fixture still replays. Publish the initial false links, misses and unresolved results separately by framework.

### PR 2 · Verify one workflow end to end

Use the [SSH Pilot single-file upload profile](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/data/reviews/sshpilot.json#L5-L31). It already identifies the dynamic action choice, callbacks and daemon boundary. The [review guide](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/REVIEW.md#what-to-verify-next) makes one interaction the next product milestone.

- Extend the isolated runner infrastructure with an explicitly selected scenario. Use a disposable desktop, generated file, isolated local SFTP peer, temporary state and no outside network. Keep the scanner source-only. Record whether the subject is a source build or an independently pinned binary.
- Drive the actual transfer arrow with one selected file. Record action, handler entry, accepted transfer, completion and independently observed destination path and byte digest. Correlate with a run ID and operation ID across the daemon. A toast or accepted request cannot prove completion.
- Run a controlled failure such as a denied write. Assert the displayed outcome and unchanged destination. In a separate negative control disconnect the arrow while keeping the handler callable. A handler-only test may pass. The interaction assertion must fail. Record the mutation and its digest separately from the original release.
- Add a versioned receipt in a proposed workflow_receipts.py. Include source revision, build identity, runner and test digests, environment, ordered events, expected and actual results, assertion evidence and control variant. Reject mixed runs, invalid order, missing observations and altered inputs. Publish only redacted fields.
- In review_artifacts.py and review_page.py display references, line hits, test results and verified scenarios independently. Missing infrastructure means unavailable. A failed application test remains visible even if the verifier correctly detects it.

**Exit check** Replay the receipt validation for all variants. Repeat in isolation, including the negative control. A mock, direct handler call, mixed context or broken binding never earns interaction credit. If instrumentation is necessary, describe the modified build and limit the claim to that build.

### PR 3 · Build the common graph from existing records

Introduce portal/review_graph.py and tests/test_review_graph.py. Start with sorted records and in-memory adjacency indexes. Keep the published format portable JSON. Consider a local SQLite cache only if measured build time or memory warrants it.

| Record | Minimum fields |
|---|---|
| Snapshot | Repository, commit, roots, file inventory, adapter versions, rule and settings digests, skipped scope |
| Node | ID, kind, language, path, blob, exact span, qualified name where available |
| Edge | Source and target IDs, kind, call site, rule, evidence class, supporting source locations |
| Gap | Source occurrence, reason, candidate IDs where known, missing scope or budget |
| Scenario | Trigger, related operations, profile references, run evidence and limits |

- Include modules, classes, definitions, call sites, registrations, selected operations and tests. Distinguish containment, imports, calls, registrations, callback dispatch, argument flow and test references. A registration does not invoke its callback immediately.
- Reuse project_scan operation IDs. Match by normalized source offsets and enclosing scope, never just by line. Handle Unicode, nested functions, module initialization, decorators and default arguments. Keep ambiguous owners explicit. Do not lose operations when the review parser skips a file.
- Derive IDs from canonical release identity, blob, relative path, node kind and exact span with a deterministic discriminator. Document offset units. Preserve separate cross-version comparisons without borrowing old evidence.
- Validate and rebuild the graph in the existing check/replay path. Keep raw values, credentials, snippets and private test context strings out of published records.

**Exit check** Shuffled file order yields identical serialized graph bytes. Tests reject dangling edges, altered spans and wrong revisions. Every inventoried operation has exactly one owner or an explicit ownership gap. A repository with no profile still produces a graph.

### PR 4 · Resolve calls and discover entry points across files

- Add portal/review_bindings.py. Index Python packages under configured roots before binding explicit relative imports, import aliases, module-qualified calls and simple local constructors. Reuse the supported import cases in [py_paths.py](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/portal/py_paths.py#L48-L124) with shared fixtures. Preserve stricter rules where value tracing requires them.
- Resolve methods only when the receiver and dispatch assumptions are supported. Keep inheritance, conditional aliases, runtime replacements and unknown factories as candidates or gaps. Never choose by a unique project-wide spelling alone.
- For C, retain token hints and distinguish file-local definitions. Defer cross-unit claims needing macros, function pointers or build flags until a semantic adapter has the necessary configuration. Never execute repository build commands during discovery.
- Separate event adapters from generic language extraction. Start with GTK, Qt, GLib, Python main guards, declared console scripts and C main. Add jobs, plugin activation, HTTP routing and public library APIs as separately tested adapters. Label public API roots as possible external calls.
- Name triggers from supported action IDs, safe UI metadata or qualified handlers, with source citations. Keep arbitrary runtime strings private. Extend each adapter with a positive fixture, a misleading lookalike and a negative control.

**Exit check** An unrelated tagged fixture with no owner profile links a button to an imported handler and helper. Changing the import changes the destination. An ambiguous receiver ends the path with a reason. Measure control detection and target accuracy separately.

### PR 5 · Generate possible flows and reverse operation lookups

- Add portal/review_flows.py. Build forward and reverse indexes over the same edge set. From each entry point follow supported dispatch and call edges to selected operations. From each operation show matching triggers and a source-linked witness path for each. Keep alternative callers available.
- Collapse recursive groups for traversal while retaining their members. Use deterministic traversal order and configurable depth, node and witness limits. Expose truncation and the last supported location. Do not enumerate every possible execution sequence.
- Separate supported paths from speculative edges. Stop at dynamic lookup, unresolved callbacks, unknown IPC and external dependencies. Never connect a daemon request to a server handler solely by matching a string. Keep explicit contracts as separate evidence.
- Partition operation IDs into those with a supported trigger path and those without one. For the latter, show unknown owner, no discovered trigger, unresolved boundary or analysis limit as applicable. Preserve partial gaps even when a different trigger is known. Keep unassigned controls as a separate list.
- Compare authored steps pairwise with graph paths. Display supported, candidate, missing evidence or conflicting evidence. Do not let a profile create a resolved edge. Preserve owner changes and allow local export of a proposed profile with blank criteria awaiting review.

**Exit check** Use fixtures for two buttons sharing a helper, recursion, a branch, a dead helper, an unknown callback and a background task. Every supported forward association is present in reverse. No operation disappears. With a deliberately low traversal budget the UI displays incomplete analysis.

### PR 6 · Expose reviewer questions in the offline site

Extend review_page.py, review.js, review.css and [tools/check_review.py](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/tools/check_review.py). Keep the searchable definition index and current workflow editor.

| Reviewer question | First screen | Drill-down |
|---|---|---|
| What starts this behavior? | Controls, startup and background entry points | Binding, possible handlers and unresolved alternatives |
| What can this action change? | Possible effects grouped by kind | Source path, conditions, uncertainty and tests |
| What can launch a process? | Process operation inventory | Callers, triggers, argument origins and unattributed sites |
| Which parts are unverified? | Separate lists of missing links, skipped files and missing observations | Reason, location and next check |
| Does it work as intended? | Owner criteria alongside observed outcomes | Test identity, independent assertion and negative control |

**Exit check** At 360 and 1280 pixels, with and without JavaScript, a reviewer can reach a source citation, inspect a gap and navigate back to the trigger offline. Test escaping, privacy, stable links and draft export. Measure page size and load time on SSH Pilot. Split large views into static pages if required.

### PR 7 · Add portable component discovery and naming

- Start with declared packages, build targets, plugins and directories. Preserve existing project-specific areas as an optional view. Assign each file a primary structural group or explicit ungrouped status. Allow shared helpers and flows spanning multiple groups.
- Show inbound and outbound dependencies, cycles, high fan-in helpers, triggers, sensitive effects and evidence gaps per component. Use package names and identifier tokens for labels. Do not assert business intent from keywords.
- Compare this baseline against optional dependency clustering on the held-out sample. Separate import, call and event edges. Exclude test edges from production clustering. Normalize repeated calls so generated wrappers cannot dominate. Pin versions, ordering and seed and test repeatability. Keep inferred groups optional unless they improve reviewer navigation.
- Use manually reviewed file pairs and tasks such as locating credential storage to compare grouping quality. Check stability after unrelated edits. Keep labels and grouping rules inspectable.

**Exit check** All selected files are accounted for, including skipped and zero-match files. A new project produces useful groups without a project-name condition. Changing a label cannot change any flow, finding or test result.

### PR 8 · Extend value tracing and evidence imports

- Generate bounded value questions from exact operation arguments. Begin with file destinations and process arguments. Retain the existing reaches, does_not_reach and unresolved outcomes. Keep control reachability distinct from value propagation.
- Build per-function control-flow blocks for branches, returns, exceptions and loops in supported Python. Add def-use links and backward slices. Track guards and alternative values. Unsupported paths must prevent an unconditional negative conclusion. Add C support separately.
- Extend the operation catalog with environment access, native loading, database operations, dynamic execution, privilege changes and background task registration where missing. Use versioned API rules and explicit precision tests. Distinguish deletes from generic file writes.
- Import test outcomes, scanner completion, scope, suppressions and dependency manifests with matching revision and artifact digests. Expose unavailable, partial, completed-empty and completed-with-results separately. Distinguish reported findings from confirmed defects. Keep external results labelled as supplied unless replayed.
- Evaluate optional isolated runtime traces only for unanswered questions. Bind observations to the process tree and scenario. Keep unobserved paths and uninstrumented processes visible. Avoid capturing raw secrets.

**Exit check** A value overwritten before use, one forwarded unchanged and one passed through an unknown transformation produce distinct results. A failed test with full line hits remains failed. A partial scan with zero results offers no assurance of absence.

### Phase 9 · Resolve calls and measure attribution

Follow [the nine priorities and validation procedure](PHASE9.md). Compare unchanged tagged operations before and after, inspect a reproducible sample of new links, and score exact call decisions separately from registrations. Keep source-only discovery portable. Use optional compiler evidence to quantify agreement and missing sites. Preserve unresolved boundaries and disclose all changes to reference labels.

### Phase 10 · Explain and reduce attribution gaps

Use [the boundary classifier and comparison protocol](PHASE10.md) to partition every missing path, then prioritize disconnected callers and missing registration evidence. Add deterministic dispatch and argument analysis with ambiguity controls. Check the same operations across both snapshots, inspect new witnesses and compare unchanged reference samples. Keep unknown owners, limits and possible spelling matches explicit.

### Phase 11 · Portable analysis by default

[Implementation and independent results](PHASE11.md). Isolate sample rules, register trusted language adapters, infer frameworks from evidence and identify wrappers through their operations. Compare arbitrary registries without project branches. Reserve a diverse evaluation cohort, freeze scoring before inspection and enforce portability in CI. Generalization is a continuing acceptance requirement for every later phase.

### Phase 12 · Entry points and flow recall

[Implemented and evaluated](PHASE12.md). Separate source roles, discover public APIs, handle server and loop callbacks, resolve additional method dispatch, add Tree-sitter JavaScript and TypeScript, and score independent positive and negative entry-to-operation pairs. Track missed sites and audit predicted paths for feasibility. Preserve previously unseen cohorts as regression inputs.

### Phase 13 · Conditional paths and receiver evidence

[Implementation and fresh measurements](PHASE13.md). Distinguish accessors, follow imported async wrappers, constrain literal branches, recognize typed transports and classify standalone tests and tooling. Compare the same labels and sampled witnesses on both versions. Preserve missed sites and failed parses in the results.

### Phase 14 · Compiler evidence and callbacks

[Research, implementation and evaluation](PHASE14.md). Validate partial parses with TypeScript, consume restricted Clang compilation records, follow inherited and registered handlers, identify injected providers and separate local methods from file effects. Keep build-specific results separate and measure public paths independently of candidate coverage.

### Phase 15 · Python discovery

[Implementation and evaluation](PHASE15.md). Separate documented candidates from exports, follow bounded re-exports and conventional source layouts, parse nullable transport annotations and validate source labels with Parso. Keep the 20 measured projects for regression only.

### Phase 16 · Python project inference and source evaluation

[Research, implementation and fresh measurements](PHASE16.md). Project unambiguous factory and class declarations into Jedi, follow injected and inherited receivers, add framework hooks and standard-library metadata operations. Measure shared-site attribution separately from inventory expansion. Use source sampling and Parso checks before scoring. The blind queue is ready for independent review.

### Phase 17 · Python analyzer evaluation

[Paired comparisons and decisions](PHASE17.md) cover external graph and site providers, runtime traces, native GUI probes and commercial trial requirements. Retain the graph and prioritize independent entry review and a LibCST pilot. Licensed evaluations remain open.

### Phase 18 · Python entries and independent checks

[Implementation, benchmarks and replay](PHASE18.md) cover prior exclusions, LibCST operation discovery, optional Pyan3 checks, framework callbacks, typed candidates, source controls and external scoring. Licensed evaluations remain pending. Prioritize independent review of candidate starts before widening them.

### Phase 19 · External access to Python definitions

[Implementation and fresh measurements](PHASE19.md) distinguish source layout and registration hints from matching wheel files, published targets and qualified consumer calls. Use importlib.metadata on explicitly supplied metadata only. Preserve unconfirmed starts for review. Improve nested distribution boundaries and argument guards next.

## Acceptance and release discipline

For each revision publish counts and denominators per framework, with supported scope and excluded files. Do not use a single trust score.

| Measure | Definition |
|---|---|
| Control precision | Correct detected registrations divided by all detected registrations on sampled screens |
| Control recall | Correct detected registrations divided by independently enumerated registrations |
| Target precision | Correct specific target links divided by all specific links checked |
| Flow precision and recall | Compare predicted trigger–operation pairs against independently reviewed pairs in bounded fixtures |
| Operation accounting | Distinct attributed plus unattributed IDs must exactly equal the scanned operation set, with no overlap |
| Evidence integrity | No false verification on disconnected controls, altered inputs, mixed revisions, skipped jobs or handler-only tests |
| Reproducibility | Identical canonical analysis output for pinned inputs and settings, with volatile run metadata separated |

Require exact agreement on supported deterministic fixtures. Publish disagreements on held-out projects, revise overconfident rules and retain previous baselines. Do not set a percentage target until the sample and cost of false links are understood.

**Existing release decision.** Follow the [5C checklist](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/ROADMAP.md#L323) for the actual candidate, including the review guide’s control comparison, scanner completion evidence and hosted rehearsal. If targeting the existing preview first, pull the completion-record work from PR 8 forward. Keep general clustering, new languages and full data-flow research separate from that decision. Re-run the [documented three-project checks](https://github.com/mfat/software-evidence/blob/d082af1ded502153c0e04e63591aad7f6ef02acf/REVIEW.md#replay-and-acceptance-checks), privacy checks, browser tests and recovery rehearsal after generator changes.

## Verification performed for this review

Checked out the GitHub main revision above and confirmed its SHA against the GitHub connector. Ran `python3 -m unittest discover` with Python 3.12.16. All 599 tests passed in 38.170 seconds. Ran both additional in-memory scanner reproductions described above. No project source was modified. The three release builds, hosted site, browser checks and desktop application scenarios were not independently rerun.
