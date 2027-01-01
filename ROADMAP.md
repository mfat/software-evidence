# Software evidence v1 roadmap

**Decision on 30 December 2026 · Public preview. Hold the v1 announcement.**

A maintainer of a supported GitHub project should be able to publish a versioned answer to a question about their code. A reader or an agent should be able to trace it to the source, repeat the relevant check and see what remains unknown. The answer must stay verifiable after the next release.

**Core release requirement · Generalization.** A reviewer must be able to analyze a previously unseen supported repository with the standard CLI and no application code changes, helper lists or authored workflows. Prove this with unrelated pinned repositories and publish the weak results as well as the strong ones. Separate application evidence from bundled dependencies and tooling. Reference-only scores cannot establish readiness. Keep testable [architecture constraints](AGENTS.md) in CI.

**First open item · 1 January 2027 · Independent review quality and human timing.** Hold publication, new scanner phases and daily-agent changes. Keep the existing site and schedules intact. [Complete investigation assignments](QA-ASSIGNMENTS.md) and the [second source benchmark](QA-BENCHMARK.md) are implemented. The human comparison remains open.
- [Bounded dual-reader trial](QA-DUAL-TRIAL.md) on generator 75dcc96 recovered 31/40 jointly pooled and 27/40 shared. Zero natural contradictions. Score replay matched twice. Keep this cohort for regression. A [second reader from a different model family](QA-DUAL-TRIAL.md#a-second-reader-from-a-different-model-family) with the original instructions raised the pooled count to 35/40 against a bar of 34 fixed beforehand, adding 5 facts where the same-family reader added 1. A guided run reached 38/40 and is not a fair comparison. Model scoring, one run each, no human labels. The sensitive-candidate flag now needs a hint on a cited line, and a missing parser is reported instead of raising. The full suite ran 753 tests on Python 3.12.3. Next, repeat on fresh repositories with a human scorer, measure independently labelled real disagreements and time human reviews.

- The [first claim trial](QA-TRIAL.md) ran on six pilot and twenty additional releases. A reader flagged 545/546 questions. Readers both found evidence on 41 of the 101 questions where either found something. Preserve this as historical regression evidence.
- The [second trial](QA-BENCHMARK.md#scope-and-replay) used baseline `54d832b729b3120b5411dce75d68d7284b400364` and frozen generator commit `de358c17ff54e180608f7a8135203279e7994dc8`. Two independent readers completed 301 groups and 420 question decisions each on 20 new releases. Replay matched twice. The full suite passed 710 tests. All 20 offline pages passed layout checks. Manual inspection cleared two privacy warnings for a variable name.
- Both readers recovered 27/40 reference facts and together recovered 32/40. Five relevance disputes exposed no confirmed contradiction. Next, measure disagreement on actual outcomes and misses outside the inventory on fresh source, then obtain independent human assessments and timed reviews. No safety, completeness or time-saving verdict.

**Reported call sites · 1 January 2027.** At the owner's request there is a way to close a gap when no scanner found a call site, and every way is documented in one place: [When a scanner misses something](SCANNERS.md#when-a-scanner-misses-something). The three existing paths are adding a static scanner, running another AI scanner or asking a person, and running the program. The new fourth path is `portal qa report-site`: an AI scanner or a person points at one line, the tool copies its text from the pinned commit, and `qa build --reported` shows it. The tool confirms that the line exists and reads as quoted. It does not confirm what the line does, so a reported call site keeps its reporter's label, has its own section and counts, and never changes the static scanners' numbers. `qa audit` checks each reported line again. `portal qa auto` reads a committed `.github/software-evidence/reported-NAME.json` from the owner's own agent and always labels it as an AI scanner. Run `python3 -m unittest tests.test_reported`. The tool files changed and no new official release was listed. Not yet done: reported call sites from a launched AI scanner's reply, from a person in a hosted build and in `qa diff`; and the new command has not been run by a real agent.

**Runtime scanners · 1 January 2027.** The owner decided that running the reviewed code must be allowed and that runtime evidence is required. [Runtime scanners](SCANNERS.md#runtime-scanners) are a third kind of scanner and the only place where target code runs. `portal qa runtime` runs the pinned version in a Docker or Podman container with the network cut off, no host folder, no credential and an unprivileged user, and records with strace what the install step and a short start of the program try to do: programs started, connections and name lookups, ports, file changes outside its folders, and reads of planted decoy secrets. The same tooling on an empty project is the control. `qa build --runtime` shows the observations on the review page, labelled as seen on one run. Run `python3 -m unittest tests.test_runtime` and, with a container program, `python3 -m tools.check_runtime`. The published site shows them too: a read-only job runs them on every selected review and the build admits a report only when it names the reviewed version. Not yet done: a screen for window programs; the project's own tests as a third runtime scanner; languages other than Python and Node; an allowed and recorded network; and a comparison of two runtime reports in the audit.
**Setup without a terminal · 1 January 2027.** At the owner's request a project owner who does not program can add their repository. [The setup page](portal/setup_page.py) (`setup.html`, built with the review section) asks for the project, the static scanners and optional AI scanners, then opens GitHub's new-file screen with one workflow file filled in. The file pins this tool to one commit and runs [`portal qa auto`](SCANNERS.md#one-command-for-a-hosted-build). Two AI scanner choices: the owner's own agent, recommended, whose checked reply is committed under `.github/software-evidence/`, and an AI service with the owner's key as a repository secret (Groq or OpenRouter with a free allowance, OpenAI or Anthropic paid). The second uses the [`api` program](SCANNERS.md#an-ai-scanner-over-the-network): one small request per question with excerpts the tool picks, and quotes copied from the line numbers the model names. A review with no AI scanner is labelled as static scanners only. A configured AI scanner that gave nothing is listed as not used with the reason. Run `python3 -m unittest tests.test_qa_auto tests.test_setup_page`.

First real run, same day: [the trial workflow](.github/workflows/trial-review.yml) reviewed mfat/tvhplayer on GitHub Actions at `8a27eb8c3de3`. The pinned checkout, parser install and static scan worked: 376 Python files and 2 JavaScript files read. GitHub Models, the key-free choice in the first version, answered every request with the text `OK`. It was retired on 30 July 2026, so that choice was removed. TVHplayer already publishes a GitHub Pages site, which the setup file would replace, so the file was not added there. Not yet done and not verified: a real answer from any AI service, the GitHub Pages step, the prefilled new-file link on github.com, the suggested model names, and a person trying the page. Open: publish the review into a subfolder of an existing Pages site. A GitHub App with repository selection and a settings screen, and a browser extension for readers, were evaluated and are not built.

**Call sites · 1 January 2027.** At the owner's request what a static scanner reports is called a call site, previously a place. A call site is a line where the code writes a call of one of the fixed kinds. The word says where a call is written, not that it ran. Pages, [SCANNERS.md](SCANNERS.md), [QA.md](QA.md) and the instructions for AI agents use the new word. In `report.json`, `brief.json`, `catalog.json` and the audit output the keys `places`, `scanner_places` and `scanner_places_on_cited_lines` became `call_sites`, `scanner_call_sites` and `scanner_call_sites_on_cited_lines`. The tool files changed and no new official release was listed. Run `python3 -m unittest tests.test_qa tests.test_sources`. Not yet done: the older `static_sites`, `outside_sites` and `outside_own_sites` keys keep their names.

**Tool identity · 1 January 2027.** At the owner's request it must be possible to establish whether the tool's own code was changed, because any developer can host the tool and publish reviews. Every review report, short JSON and catalog entry now carries a [`tool` entry](SCANNERS.md#which-tool-made-a-review): a fingerprint over every file in `portal/` and `handbook/`, the official release with those files and the unmodified commit. `portal tool show` prints it. Official releases are listed in `data/tool/releases.json` and tagged `tool-VERSION`. `portal qa audit` checks the entry from the reviewer's own copy and reports a changed or unknown tool as a difference. Pages present the entry as the publisher's statement and never as verified. Run `python3 -m unittest tests.test_tool`. Not yet done: hosting without a fork through a reusable workflow, a signed build statement that binds a site to a tool version, the same entry in the older project and behavior reports, and labels for evidence a developer supplies from outside.

**Resistance to selective disclosure · 1 January 2027.** At the owner's request a reviewer can check a published review without trusting the publisher's choices. `portal qa audit` repeats it from the reviewer's own installation and clone with every built-in static scanner on, reads no settings file and lists each difference: a static scanner switched off, lowered call site counts, a quote missing from that version, a changed question list and, with the original reply, statements left out. Every review page now lists each scanner as on or off and shows the counts behind the review. It cannot detect AI scans that were run and never published. Run `python3 -m unittest tests.test_sources`.

**Scanners · 1 January 2027.** At the owner's request everything that inspects code is called a scanner. A static scanner is a program with no AI that finds call sites. An AI scanner is an AI model that writes statements and is always labelled as AI. [All are optional](SCANNERS.md) and chosen in `evidence.toml` or on the command line. `portal qa scanners` lists them. `portal qa scan` prepares each AI scanner's request and exact command, and with `--launch` starts an installed agent program on a throwaway copy of the pinned commit with read-only tools. The tool writes the label of an AI scanner it started. Further static scanners register by module name, are validated row by row and are refused when stored in the scanned repository. An example Go static scanner is included. Reports list which static scanners ran. Run `python3 -m unittest tests.test_sources`. Not yet done: a run against real Claude Code or Codex, static scanners for tests and documentation, scanner choice outside the review commands, and the old word "reader" in JSON field names, the dual-review guide and older documents.

**Source labels · 1 January 2027.** At the owner's request every statement on a review, comparison and list page names where it comes from: an AI scanner, a person who declared themselves, a static scanner or a tool check. Whoever declares nothing is labelled as an AI scanner. Several AI scanners can be shown side by side with `--second` repeated, and static scanner call sites appear under the statement that quotes the same lines. Nothing is merged into one statement. `brief.json` and `llms.txt` carry the same labels. Run `python3 -m unittest tests.test_qa`. Not yet done: a person checking the pages on a phone.

**Site redesign · 1 January 2027.** At the owner's request every page now shares one top bar, a light and dark palette and a footer ([portal/shell.py](portal/shell.py)). The front page explains the site and lists reviewed projects. A [page for AI agents](portal/assistants.py) and a root `llms.txt` point assistants to the review data. Review, comparison and list pages were rebuilt with charts and help text. Other generators keep their layout and receive the shared colours. The three retained release pages keep their recorded bytes. The fixed output moved to [evidence/frozen.sha256](evidence/frozen.sha256) with 84 files and SHA-256 `f6f5c7e689c84fdff46ef84629cc48309b1404e6aaff76661af2ca0b3b6331cd`. The 5B manifest is unchanged. All 743 tests passed on Python 3.12.3, the frozen build reproduced and a local build with reviews verified. Not yet checked: the hosted publication, and sections that only build on GitHub (desktop, probes, repository reports) beyond their unit tests. No person has reviewed the pages on a phone. Run `python3 -m unittest tests.test_shell`.

**Product trial · 1 January 2027.** [Four repositories in three languages](QA-PRODUCT-TRIAL.md) ran through the summary page, a second reader, separate reviews, the release comparison and the short JSON. All 448 altered citations were withheld. A re-read corrected 17 of 152 statements that had passed the quote check. Human timing and human judgments remain open, so the review workflow stays experimental. Run `python3 -m unittest tests.test_qa`. At the owner's request the combined site now carries these pages as a [Source reviews section](QA.md#publish-reviews), rebuilt from Git on every publication and labelled as AI readings without human review.

**Single-reader page · 1 January 2027.** Starting at `ba04168bbbd930a79a12c7bde15a7a9df42d335f`, [review navigation](QA.md#read-the-overview) now separates extra evidence from rejected or uncertain answers and links shared excerpts and branch context. Regression replay of [datasette-publish-fly 1.4](https://github.com/simonw/datasette-publish-fly/tree/a14b34ade8965ffeb2afc25026ce77bd9b76f640) used the same private 15-question response and assessment. All 89 citation uses mapped to 72 distinct excerpts. Seven questions had extra matches across ten patterns and nine static calls. Both JSON outputs were byte-identical to baseline. Run `python3 -m unittest tests.test_qa` and [the offline check](QA.md#reproduction-and-limits) on both builds. This is a display regression only. No new accuracy or timing estimate.

**Deferred release work · 5C remains open.** Rehearse the current generator through hosted publication and recovery, then reassess the release checklist. The component trial below does not verify a production deployment.

### Deterministic discovery · 31 December 2026

[Implementation plan and acceptance checks](Software-Evidence-Implementation-Plan.md) · [Frozen control sample](REVIEW.md#registration-benchmark-v1)

- [x] 1. Repair attribution and freeze the benchmark. See the run below.
The checked phases describe the bounded implementations in [the discovery guide](DISCOVERY.md). They do not imply complete recovery of arbitrary program behavior.

- [x] 2. Run an instrumented upload, denied write and disconnected-arrow control twice. [First run](evidence/upload-verified/sshpilot.workflow.json) · [repeat](evidence/upload-repeat/sshpilot.workflow.json). The application UI and transfer runtime are real. The harness replaces production transport and conflict handling.
- [x] 3. Assemble and replay the common source graph with pinned identities, exact locations, owners and gaps.
- [x] 4. Add selected Python imports, relative and qualified names, local constructors, timers, main guards, scripts, entry points, literal public exports and C main. Preserve unresolved dispatch.
- [x] 5. Generate bounded forward paths, reverse lookups, cycle groups and per-transition comparisons without filling gaps from authored profiles.
- [x] 6. Expose both navigation directions, unknowns, source links and locally editable path drafts.
- [x] 7. Group files structurally and compare optional dependency pairs. Keep the structural view primary.
- [x] 8. Add bounded local Python argument analysis and control regions, additional Python and C operation patterns, dependency names, job status records, suppression counts and component evidence. General slicing and additional platform tracers remain outside this scope.

- [x] 9. Implement the nine [bounded resolution priorities](PHASE9.md) and measure the same three releases.

- [x] 10. [Classify attribution gaps and recover disconnected paths](PHASE10.md) on the same releases.

- [x] 11. Implement [eight portability priorities](PHASE11.md), enforce the architecture boundary in CI and publish an independent five-repository benchmark.
- [x] 12. Implement [six discovery and evaluation priorities](PHASE12.md). On five new releases, 114/171 operations had a trigger. The scanner recovered 18/25 expected flows and 23/24 sampled paths had source support.
- [x] 13. [Implement and evaluate five fixes](PHASE13.md) for accessors, async wrappers, conditional paths, transports and scope. Prior labels improved to 25/25. Fresh recall stayed at 6/25 with 10/11 sampled predictions supported. Attribution dropped from 57/283 to 57/295.
- [x] 14. [Reuse compiler evidence](PHASE14.md) for partial parsing, C build contexts, callbacks, receiver injection and operation classification. Fresh coverage rose from 131/689 to 138/689 through internal header candidates. Recall stayed at 6/25 with 6/6 pair precision. Previous cohort recall reached 15/25.
- [x] 15. [Python-only discovery and 20-repository evaluation](PHASE15.md). Candidate coverage reached 674/1,343 with 94 operations linked only through documented candidates. Precision was 46/46 and recall 46/73.
- [x] 16. [Python discovery and benchmark tooling](PHASE16.md). Jedi factory resolution, injection, inherited methods, framework hooks, metadata operations and blind source review tooling. On 20 fresh releases coverage reached 42.9%, with 216/500 positive paths recovered and 87 easy negatives rejected.
- [x] 17. [Compare Python analyzers](PHASE17.md). Static replay increased simulated recovery from 216 to 244 of 500 with existing entries. Runtime and GUI fixtures evaluated separately.
- [x] 18. [Python entry and operation discovery](PHASE18.md). On 20 unseen releases, attribution reached 51.5% and automatic path recall reached 290/500. Excluding typed candidates gives 43.3% attribution and 213/500. Baseline 36038e0 and the frozen generator are recorded with the report.
- [x] 19. [Python external access evidence](PHASE19.md). Baseline 8c78b6a with a shared sorting repair. On 20 fresh releases 2,621/2,622 inferred definitions shipped, 78 had registration or consumer evidence and source registration recall reached 8/91. Path recall stayed at 306/500.
- [ ] Evaluate external calls from independently selected downstream distributions, increase non-shipping controls, separate nested manifests and test argument-sensitive path feasibility on a fresh cohort.
- [ ] Independently adjudicate the Phase 16 sample, private-module evidence, Phase 18 entry eligibility and competing calls, including the 183 remaining no-entry cases. Require real callers or framework evidence for stronger claims. Use another cohort for new rules.
- [ ] Licensed CAST Imaging, Understand and Squish trials remain pending. Compare complete static exports separately from state exploration and Windows TESTAR runs.
- [ ] Resolve cross-file JavaScript and TypeScript wrappers in a restricted compiler host, distinguish public C entries from internal declarations across build configurations and track inherited server entry points. Measure missing sites and entries on another frozen cohort.

#### Review/6 evidence

Base [95c6c11](https://github.com/mfat/software-evidence/tree/95c6c11d1118790c0eb1c427cf89ae6195a24511). Generator SHA-256 `13c9cb58da4c3f8f8767280663d6228d1b31b35664f564b143ab174c35dcae52`. The [five-repository run](PHASE11.md) went from 467 to 477 of 2,663 operations. Mean per-project coverage went from 9.33% to 9.44%. The same samples in both versions had 24 of 25 supported links and 15 of 15 supported paths. Bottle and Requests had zero paths. The original three-app run lost 103 project-specific matches from the portable inventory with no change to attribution on common operations. All 636 tests, eight source replays, both privacy checks and 32 offline browser checks passed locally. A repeat independent build produced identical benchmark JSON. The corpus is now regression data. Generalization remains an open release criterion, alongside 5C.

#### Review/5 evidence

Base [c0ff24b](https://github.com/mfat/software-evidence/tree/c0ff24be4b27f81936f7bc5816e1bed1f7c2b86b). Generator SHA-256 `08c0a22baff6cac319127345706c52023a1637d2d2f2d7d4aa157645a323e567`. Manifest `eeebd97e2e937b22b80c47383fb00ff82b9538423f4fe8ebcab80414ba777587`. All 628 tests, three Git replays, the 19-file privacy screen and 12 offline Chromium checks passed. The [comparison](evidence/phase10-comparison.json) shows 492 additional operations with triggers, zero losses and [3,302 remaining gaps](evidence/gaps-v5.json). Correct local links rose from 17 to 26 across 34 registrations. The 24 fixed call decisions held. Next check deferred callbacks, interface injection and ambiguous ownership against independent data. Hosted rehearsal 5C remains open.

#### Review/4 evidence

Base [edd705b](https://github.com/mfat/software-evidence/tree/edd705b2168f29a4aacfefe319d854c5d029c648). Generator SHA-256 `e177b360974da90ac3871a7764d38cdb6b9390f71df1a8fd27b6bda8548d6000`. Manifest `a04a08ef6170a589ddd2bc9dc1d5eeccf21ff8494056f305d4db63b2b86c164d`. All 622 tests, three source replays, the 19-file privacy screen and 12 offline Chromium checks passed. [Attribution](evidence/discovery-v4.json) grew from 1,090 to 1,985 of 5,779 operations. Correct callback targets grew from 14 to 17 of 34 on the [existing sample](evidence/control-sample-v4.json). The [separate call-site benchmark](PHASE9.md#accuracy-checks) improved from 11 to 24 correct decisions out of 24. General accuracy and runtime behavior remain unverified. Next measure dynamic receivers and Clang-only sites on independent examples. Keep 5C open.

#### Review/3 evidence

Base [36f9433](https://github.com/mfat/software-evidence/tree/36f9433fb6fc259676c188e8dfaf03fd0314b780). Tested generator SHA-256 `fd40679f8c901becb39ffde8af90e368e05ca70e8a0ecfa4e3ee7e39c070fab3`. [Replay commands and limitations](DISCOVERY.md#repeat-the-checks) · [measurements](evidence/discovery-v3.json) · [acceptance tests](tests/test_discovery.py).

All 613 tests, three Git source replays, the 19-file privacy screen and 12 offline Chromium checks passed. Browser checks followed both navigation directions at 360 and 1280 pixels with scripting enabled and disabled. The three-project manifest with the first supplied component receipt is `7ead051272562aef3c260607c3cac2b9fce07476f18d5f5338652b619602a48c`. The updated sample matched 19 of 34 registrations. The independent graph check counted 1,583 candidate paths, with 4,689 of 5,779 operation candidates still lacking a trigger. The main accuracy backlog is unresolved dispatch, especially dynamic receivers and service boundaries. The prior 5B rehearsal cannot attest this new generator.

#### Phase 1 record

Base [d082af1](https://github.com/mfat/software-evidence/tree/d082af1ded502153c0e04e63591aad7f6ef02acf), tested generator SHA-256 `97628b3cf5122e1a23ba73af4fbc996865e7f96bd21567599ec690e78f1f5029`. The [public CLI regressions](tests/test_review.py) cover local imports and multiple controls on one line. Review/2 drafts identify individual occurrences. [Benchmark replay](tools/benchmark_controls.py) on the six pinned files matched the original sample exactly, with 10 correct target links, 4 unresolved, 20 missed and no wrong or extra links detected.

Follow [the reproduction commands](REVIEW.md#replay-and-acceptance-checks) with each generator in a separate checkout. All 603 unit tests and 12 offline Chromium checks passed at 360 and 1280 pixels with scripting enabled and disabled. The three release reports passed full source replay and privacy screening under both versions. The original manifest was `aee9cbf764cd27d5865c53670059d7c8761fa5e7b4b94d1eb4d0b96cf91e410c` and review/2 produced `cee2db9178b53535ef55dede08fed14b45129e9f7d645108f457351dac70ed11`. SSH Pilot now has 207 unresolved registrations out of 649, up from 174. Conservative binding rules can lose links to conditionally defined handlers. Measure those before relaxing the rules. Flickterm and TVHplayer remain at 4 and 72 unresolved. Application workflows remain unverified.

### Review preview · 31 December 2026

The [review guide](REVIEW.md) covers the implementation on top of [c254807](https://github.com/mfat/software-evidence/commit/c2548075462b0d8cde87e61d055f1c36bfaed1d1). The first unrelated tagged fixture had no review index. The [regression suite](tests/test_review.py) now exercises a Python and C fixture, unresolved actions, tampering, edited criteria, deleted tests, coverage contexts and SARIF. It checks that discovery never executes the target.

Tested generator SHA-256 `1e5a5033bc1f6e2c651dc231a24389f63f8c68eff382e052c2729017cbbaeb95` on Linux x86-64 with Python 3.12.16. All 599 generator tests passed. The 80 frozen files and validator passed with the locked dependencies. The [three-project build](REVIEW.md#replay-and-acceptance-checks) matched its saved manifest, profiles and full Git replay. Local HEAD was the selected release in each clone. All twelve offline Chromium checks passed using the [browser check](tools/check_review.py) at 360 and 1280 pixels with scripting on and off. These are automated checks of the reader. No reference application ran during the scan.

| Pinned release | Definitions | Control matches | Unresolved targets | Test files read | Duplicate groups | Profile workflows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SSH Pilot v6.6.10 | 15,008 | 649 | 174 | 1,054 | 39 | 4 |
| Flickterm v0.1.16 | 1,033 | 28 | 4 | 73 | 1 | 2 |
| TVHplayer v4.9.1 | 3,284 | 237 | 72 | 88 | 2 | 3 |

These are syntax and profile counts. The proposed criteria, design checks and ordered steps still need owner review. No coverage.py or SARIF inputs were supplied for these releases. A separate synthetic pytest-cov example associated one named context with two lines. Neither a click nor a security assessment follows from those hits. The expanded generator has no hosted release rehearsal yet. The earlier 5B evidence belongs to its original candidate.

## Release decision

| Order | Required outcome | Status | Evidence needed to close |
| --- | --- | --- | --- |
| 1 | A reader can verify a specific answer | Passed · [1C evidence](evidence/milestone-1c.json) | One portable record reproduced from a clean clone, with negative tests |
| 2 | A reader can follow data across files | Passed · [2C evidence](evidence/milestone-2c.json) | Expected and observed paths for a fixed set of examples, including explicit gaps |
| 3 | A maintainer can preserve and correct answers across releases | Passed · [3A](evidence/milestone-3a.json), [3B](evidence/milestone-3b.json), [3C](evidence/milestone-3c.json) | A two-release publication, a correction, stale data and a recovery drill |
| 4 | Another project can use the product unaided | Passed · [4A](evidence/milestone-4a.json), [4B](evidence/milestone-4b.json), [4C](evidence/milestone-4c.json) | Two unrelated repositories onboarded from the guide, plus reader and agent checks |
| 5 | A release candidate is ready to distribute | [5A](evidence/milestone-5a.json) passed · [5B](evidence/milestone-5b.json) passed · 5C pending | A versioned release report with replay results, distribution terms and a recovery record |

Announce **v1 complete for the scope below** only after all five rows pass on the release candidate. A row passes when every listed check has a dated result, the tested revision, a reproducible command or workflow and a durable link to its evidence. Missing, skipped, inconclusive or contradictory evidence keeps the affected row open. A change that invalidates earlier evidence reopens that row. The first open row determines the next work.

A deliberately failing application example can be a successful test of the portal. A perfectly reproduced application failure must still be displayed as a failure. A count of passing examples, a green deployment or the fraction of explained calls cannot decide the release.

## Baseline before 1A

Baseline [4550784](https://github.com/mfat/software-evidence/tree/45507843226111bcadb1d081ad29e0eb0f4ba4a3) · [Publication 52455049397](https://github.com/mfat/software-evidence/actions/runs/52455049397) · [Repository reports](https://mfat.github.io/software-evidence/projects/)

| Registered release | Files read | Detected calls | Calls with a specific source observation | Unresolved |
| --- | ---: | ---: | ---: | ---: |
| SSH Pilot v6.6.10 | 564 | 4,336 | 67 | 4,269 |
| Flickterm v0.1.16 | 79 | 470 | 13 | 457 |
| TVHplayer v4.9.1 | 106 | 357 | 9 | 348 |

These are counts from the portable scanner at the recorded revisions. A source observation can explain just one argument. An unresolved call has no such observation. Neither category establishes what happened at runtime. The three projects share an owner.

- **Portable today.** [Registration and replay](PROJECTS.md) work from configuration. The tool reads pinned Python and C source, compares a second revision, renders a static site and exports JSON. Readers can replay a report or an individual source call. The [agent interface](BEHAVIOR.md#ask-any-agent-for-new-cases) accepts bounded test suggestions. Approved Python functions run in isolated workers. Agents cannot grant themselves permission to run code.
- **Demonstrated.** Two jobs produced identical [TVHplayer results](https://mfat.github.io/software-evidence/projects/tvhplayer/behavior.html) for 94 cases on eight extracted functions. The 94 include 40 controls. Of the 94, 62 came from fixed templates and 32 from adopted proposals. The [deliberately incorrect fixture](tests/test_behavior_agent_flow.py) produced the expected control failure.
- **Curated today.** SSH Pilot and Flickterm have six authored questions between them, 20 cited spans, selected architecture diagrams, release history, additional application checks and [unassessed TRUST.md exports](TRUST-SUPPORT.md). Registration alone does not create those records. Their diagrams use authored relationships. The [history archive](ARCHITECTURE.md#preserve-releases-and-corrections) preserves selected publications while daily inventories are rebuilt separately.
- **Verified baseline.** All 365 generator tests passed from a clean tree. Two offline builds using the same publisher profiles and frozen inputs produced identical files. The local manifest digest was `37cd862a49dc2d1a00d3ba789e857873551fe125a4ff279514af98140d5ad47b`. The reference validator passed. Adding one newline to a copy of the catalog failed verification. The offline check ran no application tests. Separately, all 42 files listed by the hosted deployment matched its recorded hashes. All 17 files in the repository section regenerated from the published records. Both workers and the site are controlled by the same publisher.
- **Still missing.** The generic source [report](portal/projects.py) lacks the generator revision needed for exact replay. The [standalone workflows](examples/) stop at deployment. Cross-file explanations, a release upgrade with retained portable reports and use outside the three reference apps still need demonstrations. The generator has no selected distribution license.

## Scope for v1

Support public GitHub repositories with a tagged release, a full Git commit and selected Python or C source. Use a CLI and a static Pages site. Offer source inspection in both languages, limited cross-file tracing and opt-in behavior tests for supported Python functions, and optional unassessed TRUST.md export from a configured publisher. C runtime tests and automatic C data-flow analysis are outside the portable v1 promise. Show existing curated checks separately.

The product must work without a hosted AI account or a human security audit. Readers should always know who publishes the evidence. Distinguish observations, predictions, measurements and unsupported paths. Never imply application-wide safety, vulnerability discovery, independent audit or a match between source and an installed binary.

## 1. Make individual answers reproducible

- [x] **1A · First deliverable.** Use the [stream path example](https://mfat.github.io/software-evidence/projects/tvhplayer/behavior.html#fn-db740e9efe2c383879c4) to answer “Does this function keep the query string when it returns a stream path?” Link the exact release, source span, a query-bearing case, its control, measured results and what callers might do elsewhere. Use one stable record ID in HTML, JSON and CLI output. Generate the same kind of record for an unrelated fixture without adding project names to the implementation.
- [x] **1B · Record identity and verdicts.** Include the generator revision or immutable local build identity, scanner and schema versions, project, tag, commit, source scope, test plan when present, environment and observation time. Report internal consistency, independently supplied digest, source replay, behavioral replay and expectation outcome separately. An unavailable check is explicit. Never silently substitute another release, platform or attempt.
- [x] **1C · Prove rejection.** Reproduce one good record from an independent clone. Change the file, tag, control, project, platform and generator identity one at a time. Check that each substitution is rejected or marked unavailable. Recompute internal hashes after an edit and confirm a separately retained digest still detects it. Show a matching replay of a failed expectation, a missing case and a run error in HTML, JSON and CLI output.

### 1A evidence · 29 December 2026

[Implementation b415a2c](https://github.com/mfat/software-evidence/commit/b415a2c91f3bea71b9498261640a14df9d57f82c) · [Stream path answer](https://mfat.github.io/software-evidence/projects/tvhplayer/answer-0a20d6dd78411447295ea24f4f2413c46fdb84a13a88d0221ed091f83942cff1.html) · [Download and replay](PROJECTS.md#reproduce-one-answer) · [Unrelated tagged fixture](tests/test_project_answer.py)

The acceptance test initially found zero portable answers. The implemented check reproduced a standalone JSON answer using a separate bare clone after the original site and behavior report were removed from the expected paths. All 380 tests passed on a clean export of the implementation. The local fixture uses a synthetic runner. The [publication workflow](.github/workflows/pages.yml) runs that fixture with Docker and requires a separate clean-clone replay of every published answer. Use the GitHub run linked on the answer page and check its final replay job. A failed or missing replay reopens 1A.

Run `python3 -B -m unittest -v tests.test_project_answer` in the generator checkout. Set `PORTAL_DOCKER_TEST=1` on a disposable Docker runner for the container test. The answer ID remains the same across runs. The JSON digest can change. No cases or release versions were added. Full source-report identity and wider rejection checks remain under 1B and 1C.

### 1B evidence · 29 December 2026

[Implementation cf1e1e3](https://github.com/mfat/software-evidence/commit/cf1e1e39f1b1216e8cc42e928650a07fdea6ca6d) · [Source identity tests](tests/test_project_identity.py) · [Reader checks](tests/test_verification_page.py) · [CLI replay](tests/test_behavior_cli.py) · [Five verification fields](PROJECTS.md#read-the-five-checks) · [Publication runs](https://github.com/mfat/software-evidence/actions/workflows/pages.yml)

The initial fixture produced a version 1 source report and could not attach the publishing attempt. A clean export of the implementation passed all 388 tests. The offline publisher build and reference validator passed with the same manifest hash as the baseline. The focused suite below passed 19 tests without third-party packages.

```sh
python3 -B -S -m unittest tests.test_project_identity tests.test_behavior_plan tests.test_behavior_cli tests.test_project_answer tests.test_verification_page
python3 -B -m unittest discover
```

The three portable records now carry the generator and scanner digests, record versions, environment, observation time, release, scope and applicable plan. The source-only fixture checked a matching digest, a missing digest, a wrong attempt and an unavailable platform. A synthetic project reproduced four failed controls with a matching replay. Simulating a missing container runner retained the successful source check and marked behavioral replay unavailable. The public answer IDs retain their original namespace. Two program hashes changed in the TVHplayer plan. Its targets, cases and release did not change.

The offline tests use synthetic workers. The [publication workflow](.github/workflows/pages.yml) requires a real container run, agreement between workers, fresh source scans and a separate replay of deployed answers for the same attempt. Check its result for the publishing revision linked from each page. A mismatch reopens 1B. The publisher controls these jobs. The broader substitution tests and demonstrations of negative outcomes remain open under 1C.

### 1C evidence · 29 December 2026

[Implementation c3f1c21](https://github.com/mfat/software-evidence/commit/c3f1c217dafb91aff8d15093d3d403a7d275ec17) · [Saved results](evidence/milestone-1c.json) · [Published trials](https://mfat.github.io/software-evidence/verification/) · [Run 52477074886](https://github.com/mfat/software-evidence/actions/runs/52477074886) · [First worker](https://github.com/mfat/software-evidence/actions/runs/52477074886/job/162342312822) · [Second worker](https://github.com/mfat/software-evidence/actions/runs/52477074886/job/162342313240) · [Repeat locally](PROJECTS.md#check-the-verifier-itself)

The initial tests found that the verifier offered no HTML receipt and treated a missing outcome as a generic mismatch. The implementation now reports a missing case and writes a receipt on request. All 405 tests passed on a clean export. The offline manifest matched the baseline and the declaration validator passed. Both hosted workers independently ran all 13 trials with Docker. They agreed on every input hash, result, exit code, generator, release and workflow attempt. The comparison omits only the suite completion time.

| Trial | Result |
| --- | --- |
| Original synthetic answer | A new bare clone reproduced the release, file, function and both cases. |
| Six independent edits | The file hash, tag, control prediction, project ID, worker platform and generator hash each triggered a distinct rejection before execution. No external digest was supplied. |
| Moved tag | The original digest matched. The verifier refused to run against the different commit. |
| Changed time and rebuilt site | The edited record passed structural checks and behavioral replay. The independently retained digest rejected the same bytes. |
| Wrong prediction, missing case and run error | The wrong prediction and the exception each reproduced, with expectations still failed and unknown respectively. The missing control stopped replay. HTML, JSON and command results agreed. |

The [CLI tests](tests/test_verification_trials.py) separately substituted actual release bytes outside the function and returned an incomplete worker result. Neither received replay credit. The application release pins, behavior plan and two public answer IDs stayed unchanged. [Final replay job](https://github.com/mfat/software-evidence/actions/runs/52477074886/job/162344058121) checked both public answers from fresh clones after deployment.

To repeat on disposable x86-64 Linux with Python 3.12, Git and Docker, use the implementation revision above. Compare the resulting `trials` array with [the saved JSON](evidence/milestone-1c.json). A local run has a different origin and time.

```sh
python3 -B -S -m unittest tests.test_verification_trials tests.test_trial_page tests.test_replay_receipt tests.test_project_answer
python3 -B -m tools.verification_trials --out trial-results
```

The SHA-256 of the complete saved report from attempt 1 is `cacb2080022c9085a509c72cf13f56d9210f73f95c6449ba3b2f8297a697d48d`. The [published-file comparison](https://github.com/mfat/software-evidence/actions/runs/52477074886/job/162343941138) checked the served copy. Preserve a digest outside the publisher’s control when independent confirmation matters. Both workers and this repository share a publisher. These checks cover the listed scenarios only. Stage 1 passes for this revision. Stages 2 through 5 remain open.

## 2. Follow data across files, with explicit boundaries

- [x] **2A · Set the expected answers first.** Commit a versioned set of at least 12 small Python fixtures with four directly traceable paths, four lookalikes where data does not reach the indicated use, and four unsupported or ambiguous paths. Include a cross-module import, a returned value, reassignment, same-name functions and a dynamic callback. Document the supported subset before measuring it.
- [x] **2B · Reproduce the paths.** Match every expected result. Require correct, commit-pinned source lines for each supported step, zero invented links on the lookalikes and explicit stopping points on every ambiguous path. Two clean scans must agree. A source path never implies execution, disclosure or absence of other paths.
- [x] **2C · Test real reuse.** Demonstrate one cross-file route each in two registered Python projects without project-specific rules. Present how data enters, which functions receive it, what operation uses it and where inference ends. A reader and an agent must recover the same steps and limits. Changing a caller or helper must flag dependent explanations for review even when the last line stays unchanged.

### 2A evidence · 29 December 2026

[Fixture revision 94f8b15](https://github.com/mfat/software-evidence/commit/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4) · [Supported subset and worked examples](https://github.com/mfat/software-evidence/tree/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1) · [Questions](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/queries.json) · [Expected answers](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/expected.json) · [Specification tests](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/tests/test_python_paths.py)

Version 1 sets the expected answers for 12 questions across 32 Python files in separate directories. Four answers give an ordered route, four identify a specific reason the original value cannot reach the selected argument, and four mark where inference must stop. The unknowns involve a callback, a conditional return, a dynamic function name and a variable index. Examples 10 and 11 differ only in argument order. A value can reach the right call and still miss the requested argument.

The initial check failed because there was no question set. On a clean export of the fixture revision, all 409 repository tests passed, including the four new specification tests. The offline publisher manifest matched the baseline and the reference declaration validator passed. Separate edits to disposable copies changed a helper column, downgraded an unknown to a negative, selected the wrong argument and changed a competing call. Each edit failed a check.

```sh
git checkout --detach 94f8b151cf61fbe8ef7050c7c0d786c25289e2e4
python3 -B -S -m unittest -v tests.test_python_paths
python3 -B -m unittest discover
```

The [frozen digest](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/tests/test_python_paths.py#L10) covers the source bytes, scope, questions and answers. The tests parse the examples and verify citations without running them. Tracing accuracy is unmeasured. In 2B, isolate each root, keep the key outside the scanner, pin cited lines to this revision and compare both scans with the unchanged key. Stage 2 stays open through the two real project demonstrations in 2C. No release pins changed.

### 2B evidence · 29 December 2026

[Implementation 215eb33](https://github.com/mfat/software-evidence/commit/215eb33c25ab7fc11833264dc7ea928552289e38) · [Guide and results](https://github.com/mfat/software-evidence/blob/215eb33c25ab7fc11833264dc7ea928552289e38/PYTHON-PATHS.md) · [Frozen answers](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/expected.json) · [Observed JSON](https://github.com/mfat/software-evidence/blob/215eb33c25ab7fc11833264dc7ea928552289e38/evidence/milestone-2b.json) · [Scoring code](https://github.com/mfat/software-evidence/blob/215eb33c25ab7fc11833264dc7ea928552289e38/tools/path_trials.py)

The acceptance check started with no tracer. The first implementation matched the frozen answers. Additional examples caught an unimported sibling being treated as available and a second call to one helper being labeled as a different function. [Regression tests](https://github.com/mfat/software-evidence/blob/215eb33c25ab7fc11833264dc7ea928552289e38/tests/test_path_scan.py) cover both corrections.

Two fresh processes scanned the original fixture commit in opposite orders before the scorer opened the key. All 12 answers matched. Four complete paths contained 21 ordered steps. All four lookalikes had empty paths. Each of the four unresolved cases stopped at its expected expression or statement. The comparison checked all 70 citations, including imports, question endpoints and boundaries. A second local clone reproduced the complete saved report. A clean export passed 429 tests, matched the offline publisher manifest and passed the reference declaration validator.

```sh
git checkout --detach 215eb33c25ab7fc11833264dc7ea928552289e38
python3 -B -S -m tools.path_trials --check evidence/milestone-2b.json
python3 -B -S -m unittest tests.test_python_paths tests.test_path_scan tests.test_trace_edges tests.test_path_report tests.test_path_trials
python3 -B -m unittest discover
```

Both scan outputs have SHA-256 `daf9438301d35a8ecd8c95181efffbca31bbe10f934d7e8bd62ec54115082597`. The complete JSON report has SHA-256 `11e2cad338f7fa48776fe57deeea5ffa2184c0027f0216b16e9b7eb7aa5310c9`. The [publication workflow](.github/workflows/pages.yml) repeats the comparison before deployment. These are synthetic source checks using the same tracer. They say nothing about actual execution, disclosure, safety or other paths. Stage 2 remains open for real reuse in 2C. No reference application, release pin or frozen answer changed.

### 2C evidence · 29 December 2026

[Implementation a8cc13d](https://github.com/mfat/software-evidence/commit/a8cc13d23d4a5b1024505c227637cb6555a664a2) · [Saved release details](https://github.com/mfat/software-evidence/blob/a8cc13d23d4a5b1024505c227637cb6555a664a2/evidence/milestone-2c.json) · [Two selections](data/paths/) · [Steps and limits](PYTHON-PATHS.md#two-release-examples) · [Repeat one path](PROJECTS.md#follow-a-value-across-files) · [Edit tests](tests/test_project_paths.py)

The starting reports had no cross-file page or branch check for an individual path. Two release-specific questions now use the same Python tracer. Neither application nor its release pin changed.

| Release and source page | Value followed | Last supported inference |
| --- | --- | --- |
| [SSH Pilot v6.6.10](https://mfat.github.io/software-evidence/projects/sshpilot/path.html) | `_finish_downloaded_file` passes `local_dst` to `replace_local_file` as `destination` | Second argument of `os.replace` |
| [TVHplayer v4.9.1](https://mfat.github.io/software-evidence/projects/tvhplayer/path.html) | `_reads_hls` passes `url` to `is_hls` | First argument of `urllib.parse.urlsplit` |

An HTML reader recovered four ordered steps per release and the operation, argument, citations and limits from visible text and links. The downloads and local Git replays agreed. A separate agent reading just the two local JSON files identified both routes, limits and local HEAD comparisons. The published format now spells out zero-based argument numbering. The saved release comparison has SHA-256 `e61263da658425111dfe129982b95fabeb7a61b08e60ffa6adcb1a1cd20b9586`.

In disposable copies, adding a comment to just the caller or just the helper definition flagged review in all four trials. The final operation line stayed byte-identical. The automated three-file example separately changes the forwarded value in each upstream file, removes or breaks a helper and edits an unrelated file. Only the unrelated edit leaves the comparison unchanged. Altering a step, limit, operation, review state or dependency failed verification even with a recomputed file digest.

The clean export passed 447 tests. Both scan orders matched all 12 frozen answers. The offline manifest matched the baseline and the reference declaration validator passed. Use Python 3.12 and Git in a full clone. The first commands exercise the fixtures. The last three use public GitHub data and compare the fixed release details while allowing the observed branch to advance.

```sh
git checkout --detach a8cc13d23d4a5b1024505c227637cb6555a664a2
python3 -B -m unittest discover
python3 -B -S -m tools.path_trials
python3 -B -S -m portal projects build --registry data/projects --paths data/paths --fetch --out path-site
python3 -B -S -m portal projects check --registry data/projects --paths data/paths --site path-site --replay
python3 -B -S -m tools.check_paths --site path-site --check evidence/milestone-2c.json
```

For each publication, use the GitHub run on the two pages. The [final job](.github/workflows/pages.yml) checks downloaded HTML and JSON against the build digests and [replays both paths](tools/replay_paths.py) in fresh repositories. A missing or failed replay reopens 2C. The branch comparison covers whole modules and package initializers. An unrelated edit inside one of them can trigger review. The trace assumes imports resolve as written. It establishes no execution, successful file replacement or network activity. See 3A for the subsequent release preservation exercise.

## 3. Preserve evidence across upgrades

- [x] **3A · Publish twice and correct once.** In a disposable nested Pages site, publish release A, then B, then correct a statement about B. Retrieve every immutable A and original B record, test definition, result and supporting link by its old URL. Compare bytes with a separately saved manifest. Show the correction and both versions. Keep a missing release visibly unavailable.
- [x] **3B · Explain change.** Compare releases by question and component. Show one already-public issue, the change addressing it, evidence of the first release containing the change and the regression check or its absence. A closed issue alone cannot prove a release contains a fix. A changed dependency opens a review item. Old observations retain their original date.
- [x] **3C · Fail safely.** Exercise an unavailable provider, moved tag, mismatched worker results and a changed public file. Confirm the last good publication stays recoverable. Show its last successful check and a visible stale or unknown state. Verify deployed bytes for both standalone workflows. Demonstrate restoring a known-good artifact and rechecking the original hashes after a bad deployment.

### 3A evidence · 29 December 2026

[Live history](https://mfat.github.io/software-evidence/releases/) · [Catalog](https://mfat.github.io/software-evidence/releases/catalog.json) · [Three publication checks](evidence/milestone-3a.json) · [Guide](RELEASES.md) · [Original measurement run](https://github.com/mfat/software-evidence/actions/runs/52511406300) · [Two worker records](evidence/3a/measurements.json)

The portable site originally replaced its current answer on rebuild. A separate archive at `releases/` now retains each published version. The rehearsal used TVHplayer’s `stream_path` at two real tags without changing the app or its registration. Both tags have identical bytes for the selected file. Each release still has its own commit, test plan, source report and answer. Two read-only workers ran the same synthetic RTSP example and control in opposite orders.

| Published page | Tested revision | Pages run | Immutable URLs checked | Retained checks |
| --- | --- | --- | --- | --- |
| [A · v4.9.0](https://mfat.github.io/software-evidence/releases/versions/e8dfd3d3b4cfd969a05b941a732f828d2742d3552a4892e3f04916e76f06e4ca/index.html) | [456fe72](https://github.com/mfat/software-evidence/commit/456fe7226862e5f3ef2b19fd4ca7a12ea4489d67) | [52512142206](https://github.com/mfat/software-evidence/actions/runs/52512142206) | [9 of 9](https://github.com/mfat/software-evidence/actions/runs/52512142206/job/162462205039) | [Hashes](evidence/3a/manifest-a.json) · [URL check](evidence/3a/published-a.json) |
| [B · v4.9.1](https://mfat.github.io/software-evidence/releases/versions/b32b31debc5d1cdc8e19d0286472d84146fe43aaf265493e875adf0ebdd15158/index.html) | [786e821](https://github.com/mfat/software-evidence/commit/786e82189de18963ee02807db298b4b3d09577d8) | [52512813728](https://github.com/mfat/software-evidence/actions/runs/52512813728) | [18 of 18](https://github.com/mfat/software-evidence/actions/runs/52512813728/job/162464274457) | [Hashes](evidence/3a/manifest-b.json) · [URL check](evidence/3a/published-b.json) |
| [Correction to B](https://mfat.github.io/software-evidence/releases/versions/5296d8261b9d8da810f8041ddeaad08f1b54d29d3a768c85161f2aafc9e80892/index.html) | [c4c7b47](https://github.com/mfat/software-evidence/commit/c4c7b4701bcbbac083674173442612ef8186174d) | [52513495344](https://github.com/mfat/software-evidence/actions/runs/52513495344) | [27 of 27](https://github.com/mfat/software-evidence/actions/runs/52513495344/job/162467028192) | [Hashes](evidence/3a/manifest-c.json) · [URL check](evidence/3a/published-c.json) |

Each publication had a separately retained manifest before deployment. Each saved URL check fetched the immutable HTTPS paths without redirects or query parameters. After the correction all 18 original files were still byte-identical, including both original pages. The nine additional files are the correction. Its statement and page changed. All seven supporting JSON documents and the original observation time stayed identical to B. The corrected statement describes what the helper returned. The check did not observe a network stream or a server log. The history and catalog both report no archived answer for v4.8.0.

The final job repeated both original source reports and isolated tests from the public files, fresh release tags and the [original generator](https://github.com/mfat/software-evidence/commit/4b012cdab31b2194da982625900a7d0cb1fb9997). All 470 tests passed on a clean export of the correction revision. The offline baseline and TRUST.md reference checks passed. Negative tests cover missing files, stale correction targets, changed plans, mismatched outcomes and a rewritten page. Verification now also compares the outcomes with each worker and checks the retained index and catalog hashes.

Use Python 3.12 in the repository checkout containing the three receipts. The first two commands work offline. The third reads the public files. [Full measurement replay](RELEASES.md#reproduce-the-archived-measurements) also needs Git and Docker.

```sh
python3 -B -S -m portal releases build --archive data/releases --out history-check
python3 -B -S -m tools.verify_release_trial --site history-check
python3 -B -S -m tools.check_release_urls --base https://mfat.github.io/software-evidence/releases/ --manifest evidence/3a/manifest-a.json --manifest evidence/3a/manifest-b.json --manifest evidence/3a/manifest-c.json
```

The exercise covers one question and two tags. The archive is opt-in and currently accepts paired Python answers. The publisher controls the site, workers and example manifests. Keep a copy of the hashes under separate control to detect a simultaneous rewrite. See 3B for the subsequent comparison.

### 3B evidence · 29 December 2026

[Compare releases](https://mfat.github.io/software-evidence/releases/compare.html) · [Report JSON](https://mfat.github.io/software-evidence/releases/compare.json) · [Retained result](evidence/milestone-3b.json) · [Reproduction guide](RELEASES.md#compare-two-releases)

Tested [3aedbb4](https://github.com/mfat/software-evidence/commit/3aedbb439074a5329b226e59adcbaf2c32d2d03b) in [publication 52517620311](https://github.com/mfat/software-evidence/actions/runs/52517620311). The [build](https://github.com/mfat/software-evidence/actions/runs/52517620311/job/162479349827) passed all 495 tests and the TRUST.md validator, and replayed the public inventory from fresh Git tags. The [public check](https://github.com/mfat/software-evidence/actions/runs/52517620311/job/162480452872) matched the comparison page, comparison JSON and issue trace to the build. The [archive replay](https://github.com/mfat/software-evidence/actions/runs/52517620311/job/162480584262) retained all 27 original URLs and reproduced both prior measurements. A second direct download matched all five files in the retained result, including the two current indexes. The retained result also lists the expected hashes after a spacing and screen reader adjustment to the comparison page. Only its HTML and the catalog that pins it changed.

- **Recording indicator.** [TVHplayer #52](https://github.com/mfat/tvhplayer/issues/52) → [fix 610ae74](https://github.com/mfat/tvhplayer/commit/610ae743916470366739d5542a9226807c09dc60) → [v4.6.0](https://github.com/mfat/tvhplayer/releases/tag/v4.6.0) → [regression test](https://github.com/mfat/tvhplayer/blob/f8efbeafea677fec7267e647336f0ade1651c6b1/tests/test_pyqt6_ui.py#L3783-L3831). All 19 earlier public stable GitHub releases through [v4.5.0](https://github.com/mfat/tvhplayer/releases/tag/v4.5.0) lack this commit. The signal connection, new handler and complete test definition match the fix at the release. The test was present. The source verifier did not execute it.
- **Open reviews.** The source, test module and accessibility dependency changed. The badge [uses the helper](https://github.com/mfat/tvhplayer/blob/f8efbeafea677fec7267e647336f0ade1651c6b1/tvhplayer/player_bar.py#L707-L723). The helper file changed only in its keyboard help. The review records flag whole-file changes and link both revisions. No source edit automatically establishes a failure.
- **Stream path.** The separate [archived comparison](https://mfat.github.io/software-evidence/releases/compare.html#tests) shows matching example and control outcomes in v4.9.0 and v4.9.1. The original observations remain 11:31:51 and 11:31:52 UTC on 29 December. The correction has its own publication time. Changing a test input or component makes the pair incomparable. A changed dependency can open a review even when both checks pass.
- **Negative checks.** [Git fixtures](tests/test_issue_trace.py) reject changed tags, a similar issue number, an omitted intervening release, ambiguous publication order, a reverted edit and a partial test. [Comparison tests](tests/test_release_pair.py) cover missing evidence, errors, changed expectations and supporting inputs. [Publication tests](tests/test_release_changes.py) cover wrong projects, altered records and a mismatched independent digest.

From the tested revision, use Python 3.12 and Git. The first command contacts GitHub. The other two work offline.

```sh
python3 -B -S -m portal releases verify-trace --record data/releases/trace.json --expected ef9d0b29aa5f34f9695b2e5180599fbfb5ced8c24f8b67dc65c54e3f172c4dd5 --fetch
python3 -B -S -m portal releases compare --archive data/releases --before v4.9.0 --after v4.9.1 --trace data/releases/trace.json
python3 -B -S -m unittest tests.test_issue_trace tests.test_release_pair tests.test_change_page tests.test_release_changes
```

The [first publication of the presentation update](https://github.com/mfat/software-evidence/actions/runs/52518481846/job/162481606810) stopped during the existing SSH Pilot Git fetch for generated combinations. It did not reach the site build or replace the verified publication. A fresh full run is required because the worker receipts bind the run and attempt. [How to check a retry](RELEASES.md#repeat-a-publication).

The publisher selects the issue and supporting files. This proof covers the exact commit, selected lines and currently listed stable releases. It cannot exclude an earlier equivalent change or a deleted release. Capturing another test definition currently requires a top-level Python test with an assertion.

### 3C evidence · 29 December 2026

[Recovery drill](https://mfat.github.io/software-evidence/recovery/) · [Saved hashes and receipts](evidence/milestone-3c.json) · [Recovery procedure](RECOVERY.md) · [Tested revision 6486a1d](https://github.com/mfat/software-evidence/commit/6486a1da36a355b92bb7bf2ae133bcff7cc15819) · [Publication 52526892971](https://github.com/mfat/software-evidence/actions/runs/52526892971)

The [build](https://github.com/mfat/software-evidence/actions/runs/52526892971/job/162511613732) passed 523 tests, the source replays, the TRUST.md checks and all 27 retained release files. The [failure trials](tools/recovery_failures.py) accepted valid inputs first. They then rejected a provider outage during branch lookup, a moved tag with identical file contents and a disagreement between two individually valid worker receipts. Both previously served test sites still matched their original hashes.

The [HTTP drill](tools/recovery_drill.py) changed each test copy’s home page on a private server. Each check rejected that specific file, kept the last verified copy and restored it to the same address. All public file hashes matched again. The [report directory](https://mfat.github.io/software-evidence/projects/) and each source page show the last successful source check and mark present freshness unknown. The catalog records the same state.

| Standalone site on Pages | Successful public check (UTC) | Files matched, including the manifest | Second download and restore (UTC) |
| --- | --- | ---: | --- |
| [Source only](https://mfat.github.io/software-evidence/recovery/source/) | [13:11:39](https://github.com/mfat/software-evidence/actions/runs/52526892971/job/162513465679) | 12 of 12 | 13:12:06 |
| [Source and behavior](https://mfat.github.io/software-evidence/recovery/behavior/) | [13:11:43](https://github.com/mfat/software-evidence/actions/runs/52526892971/job/162513465755) | 26 of 26 | 13:12:29 |

A [fresh runner](https://github.com/mfat/software-evidence/actions/runs/52526892971/job/162513607600) downloaded the two verified Actions artifacts, restored each against the digest saved before upload and rechecked every manifest entry. A second download outside Actions reproduced both receipt hashes using the logged check times. Repeating the private drill with those public downloads reproduced the original, altered and restored hashes. The [public site check](https://github.com/mfat/software-evidence/actions/runs/52526892971/job/162513465688) and [independent answer replay](https://github.com/mfat/software-evidence/actions/runs/52526892971/job/162513604517) also passed.

Run these checks in the checkout containing the saved receipts. The first reconstructs both original manifest digests offline. The second runs the failure and restore checks on disposable data.

```sh
python3 -B -S -m unittest tests.test_recovery_record -v
python3 -B -S -m unittest tests.test_recovery_failures tests.test_deployed tests.test_recovery tests.test_recovery_drill tests.test_recovery_page -v
```

The combined publisher hosted both formats under separate paths and used the standalone verifier. Only private copies served the deliberately changed bytes. The manual standalone restore workflow was tested through its components and workflow checks. It was never dispatched against the combined portal. A failed live check requires operator action. Backups request 30 days of retention. The saved receipts describe this run only. Later deployments have their own hashes. Keep the original digest and a backup under separate control.

## 4. Prove another project can adopt it

- [x] **4A · Fresh onboarding.** Use two established public projects outside the reference owner’s repositories, one Python and one C. Record the selection and pinned tags before the trial. Start with an empty registry and a clean checkout. Use documented commands and configuration only, without modifying either application, the generator or the scanner. Keep the trial on controlled staging and avoid implying upstream endorsement. Any required workaround becomes a product or documentation fix followed by a fresh trial.
- [x] **4B · Test the published result.** Publish both reports with no sample records or borrowed publisher details. From an independent checkout reproduce each complete report and at least one observation per project. Demonstrate an opt-in Python test with a contrasting control on an eligible project or a separate unrelated fixture. The C report must show the actual runtime scope. A default source scan must execute no target code.
- [x] **4C · Test the reader experience.** From a question page, reach its answer, exact source, test or explicit gap, release history and replay instructions within two links each. Check keyboard navigation, a 360-pixel viewport and JavaScript disabled. A separate agent using JSON and the CLI must identify the same revision, outcome and limitation for both trials. Record failures and retries. No private inputs or provider credentials may appear in public output or diagnostics.

### 4A evidence · 29 December 2026

[Selection recorded before both trials](https://github.com/mfat/software-evidence/commit/f37306dd41be0be2de061f7970936418bd58391c) · [Tested generator and guide](https://github.com/mfat/software-evidence/blob/4e6c4fe44f0f8faa9675d273013f9fae9884e1e4/PROJECTS.md) · [Online job](https://github.com/mfat/software-evidence/actions/runs/52533281839/job/162531982224) · [Both receipts](evidence/milestone-4a.json) · [Repeat the trial](evidence/4a/README.md)

Starting from two clean checkouts of `4e6c4fe` and empty registries, the public GitHub and local Git instructions each produced a standalone site containing only the selected projects. Both passed on the first attempt. The online check fetched and replayed both reports. The local check reconstructed the site without network access. All four inventory digests agreed across routes. A separate Git tree and byte comparison matched all 776 file records. The application repositories, scanner, generator, onboarding guide and public registry were unchanged. Only the trial records are public. Neither upstream project participated.

| Selected release and root | Files read | Skipped | Calls | Specific observations | Unresolved |
| --- | ---: | ---: | ---: | ---: | ---: |
| [pip 26.3.1](https://github.com/pypa/pip/tree/b95c41a579e8dd1cbe06fd2ecd290599acd77d08/src/pip/_internal) · `src/pip/_internal` | 161 | 0 | 488 | 3 | 485 |
| [Redis 8.12.2](https://github.com/redis/redis/tree/048c952b2e2625af56ed152431a18556804a322d/src) · `src` | 227 | 0 | 606 | 0 | 606 |

Run `python3 -B -S -m unittest tests.test_onboarding_record -v` in the checkout with these receipts to recheck the recorded digests. Both routes used explicit tags. The online lookup returned no latest GitHub release for pip. Both sites stayed in disposable staging, with no application execution or declarations. The 4A scanner could not explain a specific Redis call. This left the per-project observation requirement open for 4B. The original results and pins are retained.

#### Production check after 4A

The [first routine publication](https://github.com/mfat/software-evidence/actions/runs/52533960785/job/162534297352) after the trial stopped while fetching the pinned Flickterm commit for the existing release investigations. The Git error did not establish a cause. No candidate was deployed. The live recovery record still named [the previous successful publication](https://github.com/mfat/software-evidence/actions/runs/52528282090). A separate shallow fetch confirmed that [the unchanged release commit](https://github.com/mfat/flickterm/commit/c929f518856c4e64c796c62dd1f15f86a2a18e50) was available. A [full publication retry](RELEASES.md#repeat-a-publication) keeps each worker's results tied to one attempt. This interruption was outside both 4A onboarding runs.

### 4B evidence · 29 December 2026

[Publication at d1160a0](https://github.com/mfat/software-evidence/tree/d1160a03bfa367b34fa5913c32ad401030d1a96a) · [All 14 jobs](https://github.com/mfat/software-evidence/actions/runs/52541188623) · [Fresh reader job](https://github.com/mfat/software-evidence/actions/runs/52541188623/job/162561830855) · [Retained checks and digests](evidence/milestone-4b.json) · [Reproduce the dated site](evidence/4b/README.md) · [Live trial reports](https://mfat.github.io/software-evidence/onboarding/)

The first run published a separate two-project site with the unchanged 4A inputs. No sample records, borrowed declarations or upstream participation. The build passed 542 tests and retained the SHA-256 of the trial manifest before deployment. A fresh read-only runner downloaded the published files, checked the manifest, cloned both tags and fetched the recorded branch commits. Both full reports and the two selected release observations matched. A separate checkout also rebuilt all 15 public files byte for byte from Git, the saved snapshot metadata and the original Python measurement.

| Release | Files read | Calls | Specific observations | Unresolved | Individual replay |
| --- | ---: | ---: | ---: | ---: | --- |
| pip 26.3.1 | 161 | 488 | 3 | 485 | [Editor invocation explicitly sets `shell=True`](https://github.com/pypa/pip/blob/b95c41a579e8dd1cbe06fd2ecd290599acd77d08/src/pip/_internal/commands/configuration.py#L269) |
| Redis 8.12.2 | 227 | 606 | 34 | 572 | [Configuration loader requests read access](https://github.com/redis/redis/blob/048c952b2e2625af56ed152431a18556804a322d/src/config.c#L867) |

The default scan reads Git objects without running application code. A [tagged fixture](tests/test_portable_fopen.py) checks for unintended execution. The new portable rule explains literal `fopen` modes. Redis was never compiled or run. Neither source observation establishes what happened at runtime.

For a separate question, [two isolated workers](https://github.com/mfat/software-evidence/actions/runs/52541188623/job/162559134189) ran the [approved pip plan](data/onboarding/behavior/pip.json) in [opposite orders](https://github.com/mfat/software-evidence/actions/runs/52541188623/job/162559134252) with identical receipts. The deployed behavior report and individual answer both reproduced. The helper returned true for `https://example.invalid` and false for `example.invalid`. This covers only those two inputs to one isolated function. It does not exercise the editor or install a package.

Run `python3 -B -S -m unittest tests.test_onboarding_publication -v` for offline receipt checks. The dated site includes a generic custom-path hint on the answer page. The displayed command works with the supplied paths. The follow-up clarifies that the collection requires those paths. The live site refreshes, so use the dated reconstruction for historical hashes. The reader and independent agent checks follow in 4C.

**4B recheck after the declaration changes · 29 December 2026.** At [ff504d0](https://github.com/mfat/software-evidence/tree/ff504d069578d5f88ce4a421d6db17ec1419fbd1), the [fresh reader](https://github.com/mfat/software-evidence/actions/runs/52559365227/job/162626229340) reproduced both reports and both selected observations. Their call digests matched the original 4B checkpoint. The separate pip test and control passed. Neither source scan executed target code. Redis remains source-only. [Compare a new publication against its saved manifest and replay the two observations](evidence/4b/README.md#check-a-new-publication).

### 4C evidence · 29 December 2026

[Tested revision cffe613](https://github.com/mfat/software-evidence/tree/cffe613352bd26306d6fd0639f0631ba1773f6c0) · [Publication](https://github.com/mfat/software-evidence/actions/runs/52545874377) · [Fresh replay](https://github.com/mfat/software-evidence/actions/runs/52545874377/job/162578178157) · [Dated receipt](evidence/milestone-4c.json) · [Independent agent](evidence/4c/agent.json) · [Repeat the trial](evidence/4c/README.md)

On the [previous revision](https://github.com/mfat/software-evidence/tree/57b4750d07d63a5c849c53f2743db5a0af2f35c6), the selected details stayed closed without JavaScript, the answer lacked a history link and the agent requests selected different calls. Synthetic probes also surfaced private input and paths in error messages. We added direct question pages, aligned the requests, fixed the tested disclosures and screened the staged files before upload. The first browser installation failed with HTTP 403. The trial used a local Chromium 149 executable instead. The receipt records the failures and retries.

All 19 served files matched the manifest retained before deployment. Chromium passed 12 keyboard journeys across three questions, two widths (360 and 1280 pixels) and both JavaScript settings. The answer, limitations and gaps were visible on the question page. Each source, test, release history and verification command took at most one link. Browser navigation checked the precise destination offline. A separate GitHub read confirmed all three source spans.

| Live question | Outcome recovered by the browser and the independent JSON reader | Boundary |
| --- | --- | --- |
| [pip 26.3.1 · shell request](https://mfat.github.io/software-evidence/onboarding/pip/question-3409c930b8c44de1ae81c4daeee9bf85b1c11ee20e35ae39e5eb546060b0ca83.html) | The editor invocation specifies `shell=True`. | No runtime test of this call. |
| [pip 26.3.1 · URL prefix](https://mfat.github.io/software-evidence/onboarding/pip/answer-e8ef15029618289b3ae4510df1d00c23ee13eb3a81c525cb305adfbd3c15a66c.html) | The isolated helper returned true for `https://example.invalid` and false for `example.invalid`. | Only two synthetic strings, with no installation or caller behavior covered. |
| [Redis 8.12.2 · file access](https://mfat.github.io/software-evidence/onboarding/redis/question-8588e5bb5c11977acf6f22d203b2d2cab180871caa8809c1538c659ff3a19723.html) | The configuration loader requests read access. | No compilation, C execution or evidence that the file opened. |

The agent used only JSON and the CLI, replayed both release observations and read the reported Python outcomes. The workflow independently reran the approved pair. The [offline receipt tests](tests/test_reader_receipt.py) bind the three records to the browser and publication. Both histories cover one tag with an earlier measurement of that tag. No other release, browser, assistive technology or human study was tested here. The [privacy checks](tests/test_reader_privacy.py) cover synthetic markers and recognizable patterns, with no claim to detect every possible secret.

## 5. Decide whether to ship

- [x] **5A · Distribution and declarations.** Record the owner’s choice of license for the original generator and preserve third-party notices. Keep declaration licensing separate. Demonstrate optional export for a newly configured publisher. Pass both the pinned TRUST.md reference validator and local identity, URL and digest checks. Reject placeholders, altered records and unsupported formats. Publish no assessment or declaration by default.
- [x] **5B · Run a release rehearsal.** Freeze a candidate revision and dependency versions. From two clean environments rebuild the same frozen inputs, compare manifests and replay the earlier checks. Require successful push, scheduled and manual publications of that candidate, including post-deployment verification. Retain a manifest digest separately from the served site. Demonstrate that hostile text, synthetic secret markers in private fields and malformed paths cannot cause execution or unintended disclosure.
- [ ] **5C · Write the release decision.** Publish a versioned checklist with commit, inputs, commands, results, failed attempts, limitations, URLs, digests and recovery instructions. Link each row above to its evidence. Require zero open defects that misstate a result, attribute evidence to the wrong revision, expose private data, execute unapproved code, lose history or prevent documented onboarding or replay. Record other known issues. Only then propose the release and its exact supported scope. The checklist does not publish a release or send an announcement.

### 5A evidence · 29 December 2026

[Tested revision 76cd2c3](https://github.com/mfat/software-evidence/tree/76cd2c3630de086df852afc3c15b41cfd6ff591b) · [Publication](https://github.com/mfat/software-evidence/actions/runs/52558074379) · [Publisher trial](https://github.com/mfat/software-evidence/actions/runs/52558074379/job/162618699269) · [Dated results](evidence/milestone-5a.json) · [Export guide](TRUST-SUPPORT.md) · [Third-party notices](THIRD-PARTY.md)

**5A passed on 29 December 2026.** The owner chose the [MIT License](https://github.com/mfat/software-evidence/blob/49e8c4c5339023cc4bcf6c4af8ab424d4aadb270/LICENSE) for the original generator. The [distribution record](evidence/milestone-5a.json) identifies the license revision and SHA-256 separately from the earlier declaration trial. The reference validator and schemas retain their original notices. Application excerpts keep their upstream terms. Each publisher chooses the license for its own declarations.

Run `python3 -B -S -m unittest tests.test_distribution_notices -v` in the checkout containing this decision to check the generator license, bundled notices and site copies.

Before 5A the default curated preview emitted placeholder declarations, and a new standalone publisher had no export option. Both builds now omit declarations by default. The standalone trial opted in for one fictional publisher on a disposable two-commit repository. Its only subject was the source report. The reference validator, independent profile and URL comparisons, report digest, site digest and Git replay passed. The sample stayed local with zero assessments and no application execution.

The original trial passed all 564 generator tests and all 14 publication jobs. It rejected an example host in the publisher configuration and eight altered sites, covering publisher identity, governance, URLs, digest, version, added assessment, placeholder text and a replaced report. Each site had an updated catalog and manifest. The negative checks ran without a separate manifest pin. The [public file comparison](https://github.com/mfat/software-evidence/actions/runs/52558074379/job/162621276053) and direct downloads confirmed the existing declarations. All six referenced JSON records matched their digests. Both declarations still use `NOASSERTION`.

Use Python 3.12 and Git in the checkout that first added the dated results. Install the [validator dependencies](requirements-publish.txt) in a virtual environment, then run the following commands.

```sh
python3 -B -m unittest discover
python3 -B -m tools.declaration_trial
python3 -B -m evidence.replay_5a
```

The first trial takes a fresh observation. The [dated replay](evidence/replay_5a.py) rebuilds a separate positive example from both Git commits using the saved observation time and environment metadata. All eight file hashes matched, including the manifest digest `c3a178ad9b6a1f8c03ef8658c710105869329587a07c208289fb7a2007e39447`. These checks establish consistency with supplied inputs. They cannot authenticate a publisher, prove that a policy was followed or assess application safety.

### 5B rehearsal · 29–30 December 2026

[Procedure](evidence/5b/README.md) · [Frozen manifest](evidence/5b/frozen.sha256) · [Validator dependencies](requirements-rehearsal.txt) · [Publication runs](https://github.com/mfat/software-evidence/actions/workflows/pages.yml)

The [first candidate](https://github.com/mfat/software-evidence/tree/055a5502a5b637152b644b81dce34b0b661bcc1f) passed its [push](https://github.com/mfat/software-evidence/actions/runs/52583133262). Its [manual publication](https://github.com/mfat/software-evidence/actions/runs/52584430428/job/162712518791) failed the combined check and skipped recovery. The [parallel comparison](https://github.com/mfat/software-evidence/actions/runs/52584430428/job/162712518608) saw five mismatches for `architecture/probes.json` before it matched. The combined verifier did not identify which file failed. It exhausted its three attempts in about 13 seconds.

The revised candidate starts the full check after the live comparison, uses a distinct refresh ID and allows six complete attempts over a longer interval. The delayed-publication test requires a fresh complete pass. The permanent-mismatch test still fails closed. We restarted all three events at [29534e2](https://github.com/mfat/software-evidence/tree/29534e24cb97bf4729f04ea1b369956edd3ead50).

| Event | Live verification date (UTC) | Jobs passed | Public files checked | Retained inventory |
| --- | --- | --- | --- | --- |
| [Push #70](https://github.com/mfat/software-evidence/actions/runs/52585956182) | 29 December | 15/15 | 199 | [Push](evidence/5b/push.sha256) |
| [Manual #71](https://github.com/mfat/software-evidence/actions/runs/52589973999) | 29 December | 15/15 | 199 | [Manual](evidence/5b/workflow_dispatch.sha256) |
| [Scheduled #72](https://github.com/mfat/software-evidence/actions/runs/52640814421) | 30 December | 15/15 | 199 | [Scheduled](evidence/5b/schedule.sha256) |

All three runs passed on attempt 1. All six clean rebuilds agreed on 80 frozen files. Each downloaded archive matched its upload digest, the committed wheel lock and the frozen inventory. Each live check matched its own pre-deployment inventory. Both fresh replays and recovery passed in every run. All 577 candidate tests passed locally with the locked dependencies. The local frozen rebuild, path trials, declaration trial and dated 5A replay also passed.

Run `python3 -B -S -m evidence.replay_5b` from the checkout containing the [three records](evidence/milestone-5b.json). It reports 199 public files per event and no pending events. This checks consistency of the saved evidence. All runs share the same publisher. The [procedure](evidence/5b/README.md) explains how to check the candidate independently. The regular daily publication remains at 04:23 UTC. The temporary rehearsal schedule has been removed.

### Documentation before 5C · 30 December 2026

The project owner requested a [unified guide](https://mfat.github.io/software-evidence/guide/) before the release decision. It covers a first source report, the limits of a result, replay, tests, agents, publication and recovery. The [publication workflow](.github/workflows/pages.yml) builds the guide with the site and checks its files against the manifest. The [guide tests](tests/test_handbook.py) check navigation and reject a modified page even after its checksum is updated.

To repeat the local check, run `python3 -m portal build --with-guide` followed by `python3 -m portal verify`. Open `dist/guide/index.html`. The earlier [5B record](evidence/milestone-5b.json) applies to its original candidate. This change adds a build option and changes the generator identity. Use the exact generator named on each report. In 5C, check the revision proposed for distribution against the dated evidence before making a release decision.

## How to keep this plan stable

Work in order, one numbered item at a time. At handoff, update the relevant checkbox, evidence link, next item and unresolved blockers here. Keep passed rows closed unless new evidence invalidates them. If blocked, work on independent checks within the same row and document the blocker. Fix regressions affecting existing publications immediately. Record deliberate scope changes with their date and effect on the release decision. Do not lower a requirement after a failed test.

The original acceptance scenarios remain useful. Rows 1 and 5 cover T01–T07, T11–T12 and T16. Rows 2 and 3 cover T08, T13–T14 and T18. Row 4 covers T15. For T09, T10 and T17, v1 supports empty assessments, provenance for the publisher, retained corrections and explicit rejection of unsupported declarations. Importing assessments, reconciling reviewers and migrating unknown extensions are deferred.

**After v1.** Hosted URL-only onboarding, additional languages, general C flow tracing, broader runtime drivers, automatic generation of new executable test logic, signed external witnesses and branding remain separate decisions. Additional app-specific coverage belongs in this roadmap only when it demonstrates a missing reusable capability or fixes a regression. The product has no target percentage for “all code understood.”
