# Automated evidence

[SSH Pilot](https://mfat.github.io/software-evidence/architecture/#sshpilot/release/evidence) · [Flickterm](https://mfat.github.io/software-evidence/architecture/#flickterm/release/evidence) · [Generated evidence](https://mfat.github.io/software-evidence/architecture/evidence.json) · [Test results](https://mfat.github.io/software-evidence/architecture/probes.json)

## Read a result

Select a **Matched** number to see calls with a specific source observation. Expand a row to inspect the assertion, how the rule checked it, its limits and its source link. **Awaiting explanation** lists calls the scanner recognizes but cannot explain with its current rules. The label alone does not indicate a security problem. A separate walkthrough or release test can still cover the call. For example, an indirect set of options can prevent the checker from deciding which shell argument was passed.

A source match describes syntax. The result can be true even if that branch never runs. A release test has its own outcome, scope and reproduction command. No call earns authored documentation or execution credit from an automatic source match. The six original evidence records, release archive and TRUST.md declarations are independent of these live observations.

For example, inspect the [SSH Pilot session helper](https://mfat.github.io/software-evidence/architecture/#sshpilot/release/9bb2069f0d2a324f5b8644539888eaae3ae0e10813335511517b7c63424e0882) and the [Flickterm plugin unload request](https://mfat.github.io/software-evidence/architecture/#flickterm/release/a102dd63e7066f65a76d056edf9488f8700d9e69cea4ecbfffdf02ae24c2dd7c). Each shows a direct link to the release and a command for checking it independently. Both IDs refer to the original checker and source revisions.

## What runs automatically

The [Pages workflow](.github/workflows/pages.yml) runs daily, on pushes to the evidence repository’s main branch and on manual dispatch. It performs two kinds of checks.

1. The [Python](portal/py_facts.py) and [C](portal/c_facts.py) rules inspect calls involving credentials, subprocesses, plugins, network sockets and local interprocess communication. The generator only emits fixed explanations for supported argument patterns. It reads both the release and the observed default branch at their exact commits. Other priority matches stay visible under **Awaiting explanation**. See [the inventory scope](ARCHITECTURE.md) for omissions.
2. A separate Ubuntu 24.04 job exercises pinned release functions. Its first step runs the five checks listed below. Its next steps run 56 release investigations, exercise all 37 daily check locations and run the generated combinations. The [runner](portal/probe_runner.py) verifies the Git objects and an explicit SHA-256 allowlist before exposing selected files to the test drivers. It uses a temporary home and state directory, synthetic input, fixed command arguments, time limits and a small environment. The tests have no deployment permissions. This is process isolation for known code, not a sandbox for arbitrary code. No GUI, real credential store, user SSH folder, remote server or installed plugin is used.

| Test | What is measured | Limits |
|---|---|---|
| SSH Pilot credential display | A known secret remains available as a field but does not appear in str or repr. A public control value must appear. | Does not test other logging paths. |
| SSH Pilot headless interaction | Default password, keyboard-interactive and unknown prompts respond differently to a synthetic stored secret. Interactive validation clears Remember. | Does not test credential retrieval or an actual login. |
| Flickterm normal plugin load | The marker is created during a simulated load and the next process sees a clean state after completion. | Tests the Linux guard, outside the GUI. |
| Flickterm interrupted load | Exiting without finishing leaves a marker that two later processes detect. | No plugin is loaded. |
| Flickterm reset | A reset after an interrupted load clears the guard for a subsequent process. | No assertion about plugin permissions. |

The build accepts only the expected case IDs, driver digests, app pins, workflow revision, run and attempt. A failed assertion is displayed as **Failed**. A missing prerequisite, timeout or malformed test output produces **Run error**. A wrong source digest stops the job before executing that unit. An incomplete workflow or stale report prevents publication, so check the displayed observation time. Rerun the entire workflow to generate a new set of results for a new attempt. No test output, secret or raw argument value is copied into the public report.

## Release investigations

[Read the questions](https://mfat.github.io/software-evidence/investigations/) · [Download the report](https://mfat.github.io/software-evidence/investigations/report.json) · [Read the runner](portal/investigations.py)

The first set came from the release queues in [this publication](https://github.com/mfat/software-evidence/actions/runs/52328457382). The original generated evidence file had SHA-256 4f4eaadddd28f7d5dead8079219ef38d53950eb7e17aa4eb5afd50507bb9b332. The expansion added 18 questions per app from the remaining queues in [run 52342964662](https://github.com/mfat/software-evidence/actions/runs/52342964662), with generated evidence SHA-256 f726c874e3edb835f0eed60f806c5b65b2aca0576e8a942cd08eea096d4e9747. The [fixture](tests/investigation_records.json) binds the 56 investigations to the current releases. The [earlier report](https://mfat.github.io/software-evidence/history/tests/37c11a0b899377d689256967969611c6173083a9660b45a4a4c6f95a38a66bd3.json) retains its own source identities. The v0.1.16 click test checks the new confirmation step, including cancellation and a pane closing while the dialog is open. The selection was deliberate and does not estimate whole-app coverage.

| Cases | Scope | Driver |
|---|---|---|
| [SSH Pilot passwords](data/investigations/ssh_credentials.json) | Consent, store selection, login order, password changes and profile backup | [Python](probes/ssh_credentials.py) |
| [SSH Pilot connections](data/investigations/ssh_connections.json) | Startup, plugin catalog, wake packets, command environment and restarts | [Python](probes/ssh_connections.py) |
| [SSH Pilot storage](data/investigations/ssh_storage.json) | Temporary files, passphrase lookup and deletion, cache misses and separate sudo accounts | [Python](probes/ssh_storage.py) |
| [SSH Pilot requests](data/investigations/ssh_requests.json) | Update redirects, plugin requests, Windows network information, port choice and wake packets | [Python](probes/ssh_requests.py) |
| [Flickterm](data/investigations/flickterm_pilot.json) | Window plugin events, installation, directories, session cleanup, link clicks and diagnostic reports | [Controller](probes/flickterm_pilot.py) and [C fixture](probes/flickterm_pilot.c) |
| [Flickterm plugin lifecycle](data/investigations/flick_lifecycle.json) | Loading, windows, timers, pause and resume, preferences and shutdown | [Controller](probes/flick_lifecycle.py) and [C fixture](probes/flick_lifecycle.c) |
| [Flickterm plugin controls](data/investigations/flick_preferences.json) | Rejected switches, removal order, list refresh and cancellation | [Controller](probes/flick_preferences.py) and [C fixture](probes/flick_preferences.c) |
| [Flickterm desktop integration](data/investigations/flick_desktop.json) | Autostart, shortcuts, instance handoff and foreground process selection | [Controller](probes/flick_desktop.py) and [C fixture](probes/flick_desktop.c) |

The runner reads exact Git blobs, compares every full-file SHA-256, reconstructs the original source IDs and checks the line ranges. The Python drivers extract named functions. The Flickterm drivers compile listed ranges with simulated dependencies and run each case in a separate process. The workflow passes only fixed result labels and execution metadata to the build. A pass means the measured decisions agreed with the expected outcomes for those inputs. The tests skip real keyrings, terminal contents, operating-system effects, other versions and third-party plugin behavior.

To check the report, read architecture.investigations in catalog.json and verify the SHA-256 of the referenced report. Its plan includes the source digests, driver digests and runner digest. Hash the plan using the canonical JSON encoding in portal/core.py and compare it to execution.plan_sha256. Match the execution origin to the workflow attempt. Each case links to its original call, the test driver and the cited lines. Compare the individual results with the job log or rerun them independently.

## Generated inputs

[Read the results](https://mfat.github.io/software-evidence/investigations/generated.html) or [inspect the JSON](https://mfat.github.io/software-evidence/investigations/generated.json). A [generator](portal/matrix.py) enumerates every combination in a [reviewed list of inputs](data/generated-tests.json). It binds the release commit, Git blob, full file digest, source record, line range and driver digest before executing a function. The driver receives only integers from the local plan. Each case gets a fresh process, temporary home, controlled environment and a timeout. Models cannot add executable code or select paths.

### Simulations

These 236 cases use controlled substitutes for external dependencies.

| App and driver | Inputs | Cases |
|---|---|---:|
| SSH Pilot [registry](probes/matrix_registry.py) | HEAD or GET, three response codes, headers present or absent | 12 |
| SSH Pilot [Bitwarden](probes/matrix_bitwarden.py) | Two launch routes and five command outcomes | 10 |
| SSH Pilot [connection sharing](probes/matrix_master.py) | Two timeout settings and eight simulated SSH results | 16 |
| SSH Pilot [password edits](probes/matrix_password.py) | Edit flag, password field and connection identity | 12 |
| SSH Pilot [message framing](probes/matrix_framing.py) | Two close policies and four input streams | 8 |
| SSH Pilot [keyring](probes/matrix_keyring.py) | Two accounts and four lookup results | 8 |
| SSH Pilot [credential commands](probes/matrix_subprocess.py) | Three helpers with simulated input, command results and file descriptors where supported | 48 |
| Flickterm [file links](probes/matrix_filelink.c) | Two classifications, three parent states and two file paths | 12 |
| Flickterm [plugin recovery](probes/matrix_guard.c) | Two marker states, four lock states and one or two resets | 16 |
| Flickterm [startup](probes/matrix_startup.c) | Three background settings and three instance modes | 9 |
| Flickterm [plugin dialog](probes/matrix_website.c) | Three actions and three plugin states | 9 |
| Flickterm [rescan](probes/matrix_rescan.c) | Engine present or absent, one or two requests | 4 |
| Flickterm [plugin lifecycle](probes/matrix_plugins.c) | Six locations spanning addin loading, shutdown, startup decisions and plugin listing | 72 |

The two shared drivers cover nine calls. SSH Pilot runs the same checks on the three approved password command helpers. Flickterm records the order and arguments of simulated plugin actions. A local binding selects the target, never an agent reply or the saved report. [The loader](portal/case_plans.py) checks the full plan digest. Every new location needs a pinned source match, a bounded input list, an expected result and an explicit limit. A new kind of operation may need another driver.

### Local integration tests

[Open the live results](https://mfat.github.io/software-evidence/investigations/generated.html#integration). These 102 cases call selected release functions with synthetic inputs on Linux. The harness runs a real system component and verifies the result at the other end. None starts the full app.

| Driver | Real component | What the test provides | Cases |
|---|---|---|---:|
| [SSH Pilot configuration](probes/integration_openssh.py) | Installed OpenSSH client in configuration mode | Temporary files, host block order, explicit port, invalid directives and cleanup checks | 28 |
| [SSH Pilot transport](probes/integration_ipc.py) | IPv4 loopback and Unix sockets, kernel peer identity and filesystem entries | Local listeners, fixed sample bytes, private paths and refused or missing peers | 46 |
| [Flickterm guard](probes/integration_guard.c) | GLib, processes, marker files and kernel locks | Completed and interrupted startup, competing locks and repeated resets | 16 |
| [Flickterm shortcuts](probes/integration_bus.c) | Private session bus and two GIO connections | A local portal stand-in that sends replies and signals, including unrelated responses | 12 |

To run only this group, append `--integration-only` to either matrix command below. SSH Pilot needs the OpenSSH client and permission for local sockets. Flickterm needs GLib and GIO development files, `pkg-config`, a C compiler and `dbus-run-session`. The [CI setup](tools/integration-deps.sh) installs distribution packages as needed on Ubuntu runners and prints versions. Each test has its own working directory, home and state. The runner discards inherited session, agent and proxy settings. It stops the process group on timeout. The tests use no actual keys or remote SSH servers and cannot establish desktop permission decisions, plugin compatibility or login behavior.

A suite with the `integration` field in [generated.json](https://mfat.github.io/software-evidence/investigations/generated.json) identifies the real component. Its source record and driver digest also appear in the daily check data. A passing group must agree with its independent per-input runs. If the group and the cases disagree on whether everything passed, the build stops. Missing tools or execution errors cannot earn a passing result.

### Replaying the generated tests

On each publication a second read-only GitHub runner fetches the same releases, regenerates every case and runs each group in reverse order. The build compares SHA-256 digests of the ordered results including the workflow identity and program digests. Missing or disagreeing reports block publication. When both jobs observe a failure or execution error, the page shows the result and withholds the group’s measured statements. Both runners use the same code, so they can share an incorrect expectation. The 338 combinations exercise 33 calls across 28 functions. SSH Pilot has 188 cases at 19 locations. Flickterm has 150 cases at 14 locations. Multiple cases can cover the same call. These tests leave the authored explanation count and daily queue unchanged.

Run each set locally with Linux, Git, Python 3.12, a C compiler and clones containing the pinned commits. Read the drivers first. The commands use Git objects and exit nonzero if any case fails or cannot run.

~~~sh
python3 -B -m portal.matrix --project sshpilot --git ../sshpilot
python3 -B -m portal.matrix --project flickterm --git ../flickterm
~~~

## Reproduce from Git

Use the evidence repository revision associated with the workflow and independently obtained clones containing the full application commits. From the evidence repository root, use Python 3.11 or newer. The source checks read committed Git objects. Local worktree edits are ignored.

1. Open a priority record and expand **Reproduce this source record**. Run the displayed command with the local clone path. It rescans the named revision and compares the full evidence ID. You can also reproduce a call marked **Awaiting explanation**. Its JSON state remains `unresolved` and its observation field remains null.
2. To exercise the five original behavioral cases on Linux, inspect [the Python driver](probes/sshpilot.py), [the C driver](probes/flickterm.c) and [the guard test controller](probes/flickterm.py) first. Install a C compiler, pkg-config and GLib development headers version 2.72 or newer for Flickterm. Run the following commands.

```sh
python3 -m portal.probe_runner --project sshpilot --git ../sshpilot
python3 -m portal.probe_runner --project flickterm --git ../flickterm
```

For the investigations, use Linux with Git, Python 3.12 and GCC. The following commands run 28 checks each. Output gives the app, release commit, case name, source ID and result. A nonzero exit indicates a failed check or a setup problem.

~~~sh
python3 -B -m portal.investigations --project sshpilot --git ../sshpilot
python3 -B -m portal.investigations --project flickterm --git ../flickterm
~~~

Add `--with-daily` to either investigation command to also run the full set of [fixed daily checks](AGENT.md#fixed-behavior-checks) for that app (21 SSH Pilot locations and 16 Flickterm locations). During each Pages refresh both jobs run them through the matrix command. The generated report stores each outcome and driver digest under `execution.daily`. The site uses the matching result to prepare each portable request without executing application code in the build job. These extra checks leave the investigation counts and rotating queue unchanged. They create no daily receipt. Only a paired daily run with independent replay can publish a measured daily finding.

These four commands explicitly run the allowlisted release units. They never use a moving branch. The ordinary build and verify commands do not run them. A verification report can contain recorded_cases from the public run while application_tests remains not_run for the local verifier. Comparing a downloaded report with its own checksums alone cannot establish that tests ran. Inspect the linked Actions attempt or reproduce the check independently.

## Agent interface

Read catalog.json, then architecture.generated.path and its sha256. In the referenced JSON, choose projects, the project ID and release or branch. Each record includes the exact Git link, blob, line range, column, function, scope, record ID and replay command. The span digest covers the raw full lines joined with LF, excluding the final LF. The ID covers the canonical source identity and the specific observation. Changed evidence receives a different ID. Queue IDs identify calls without a walkthrough note or passing investigation in these four areas. A failure or error keeps a call in the queue. The investigation field links a measured release result. The source state and rule counts describe syntax alone. The queue starts with differing files and prioritizes calls awaiting explanation within each group. All branch matches are independent of release notes.

The topics table contains proposed questions and test plans. Use the entry’s topic to look these up. The execution field contains per-case results independently of the source records. The site publishes the latest run. The [test archive](https://mfat.github.io/software-evidence/history/#tests) preserves selected reports, starting with the first successful execution for both releases. To retain a new observation, compare the exact bytes of architecture/probes.json for the original five checks or investigations/report.json for the release investigations with the corresponding SHA-256 in the post-deployment job. Check each case against the original job log and commit those unchanged bytes as data/probe-history/ followed by the digest and .json extension. Regenerate docs and verify the site. The publisher will reject modifications to older reports on push builds. Save the JSON with the workflow revision and run ID if you need to retain a specific daily observation. The live report and the authored release archive have different retention periods.

See [AGENTS.md](AGENTS.md) for instructions on extending coverage. No external model, new API key or write permission on either application is required.
