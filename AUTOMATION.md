# Automated evidence

[SSH Pilot](https://mfat.github.io/software-evidence/architecture/#sshpilot/release/evidence) · [Flickterm](https://mfat.github.io/software-evidence/architecture/#flickterm/release/evidence) · [Generated evidence](https://mfat.github.io/software-evidence/architecture/evidence.json) · [Test results](https://mfat.github.io/software-evidence/architecture/probes.json)

## Read a result

Select a **Matched** number to see calls with a specific source observation. Expand a row to inspect the assertion, how the rule checked it, its limits and its source link. **Unresolved** lists recognized calls for which the generator cannot make a narrower assertion. For example, an indirect set of options can prevent the checker from deciding which shell argument was passed.

A source match describes syntax. The result can be true even if that branch never runs. A release test has its own outcome, scope and reproduction command. No call earns authored documentation or execution credit from an automatic source match. The six original evidence records, release archive and TRUST.md declarations are independent of these live observations.

For example, inspect the [SSH Pilot session helper](https://mfat.github.io/software-evidence/architecture/#sshpilot/release/9bb2069f0d2a324f5b8644539888eaae3ae0e10813335511517b7c63424e0882) and the [Flickterm plugin unload request](https://mfat.github.io/software-evidence/architecture/#flickterm/release/a102dd63e7066f65a76d056edf9488f8700d9e69cea4ecbfffdf02ae24c2dd7c). Each shows a direct link to the release and a command for checking it independently. Both IDs refer to the original checker and source revisions.

## What runs automatically

The [Pages workflow](.github/workflows/pages.yml) runs daily, on pushes to the evidence repository’s main branch and on manual dispatch. It performs two kinds of checks.

1. The [Python](portal/py_facts.py) and [C](portal/c_facts.py) rules inspect calls involving credentials, subprocesses, plugins, network sockets and local interprocess communication. The generator only emits fixed explanations for supported argument patterns. It reads both the release and the observed default branch at their exact commits. Every other priority match stays visible as unresolved. See [the inventory scope](ARCHITECTURE.md) for omissions.
2. A separate Ubuntu 24.04 job exercises two small pieces of the pinned releases. The [runner](portal/probe_runner.py) verifies the Git objects and an explicit SHA-256 allowlist before exposing selected files to the test drivers. It uses a temporary home and state directory, synthetic input, fixed command arguments, time limits and a small environment. The tests have no deployment permissions. This is process isolation for known code, not a sandbox for arbitrary code. No GUI, real credential store, user SSH folder, remote server or installed plugin is used.

| Test | What is measured | Limits |
|---|---|---|
| SSH Pilot credential display | A known secret remains available as a field but does not appear in str or repr. A public control value must appear. | Does not test other logging paths. |
| SSH Pilot headless interaction | Default password, keyboard-interactive and unknown prompts respond differently to a synthetic stored secret. Interactive validation clears Remember. | Does not test credential retrieval or an actual login. |
| Flickterm normal plugin load | The marker is created during a simulated load and the next process sees a clean state after completion. | Tests the Linux guard, outside the GUI. |
| Flickterm interrupted load | Exiting without finishing leaves a marker that two later processes detect. | No plugin is loaded. |
| Flickterm reset | A reset after an interrupted load clears the guard for a subsequent process. | No assertion about plugin permissions. |

The build accepts only the expected case IDs, driver digests, app pins, workflow revision, run and attempt. A failed assertion is displayed as **Failed**. A missing prerequisite, timeout or malformed test output produces **Run error**. A wrong source digest stops the job before executing that unit. An incomplete workflow or stale report prevents publication, so check the displayed observation time. Rerun the entire workflow to generate a new set of results for a new attempt. No test output, secret or raw argument value is copied into the public report.

## Reproduce from Git

Use the evidence repository revision associated with the workflow and independently obtained clones containing the full application commits. From the evidence repository root, use Python 3.11 or newer. The source checks read committed Git objects. Local worktree edits are ignored.

1. Open a priority record and expand **Reproduce this source record**. Run the displayed command with the local clone path. It rescans the named revision and compares the full evidence ID. An unresolved observation can be reproduced too. Its observation field remains null.
2. To exercise the five behavioral cases on Linux, inspect [the Python driver](probes/sshpilot.py), [the C driver](probes/flickterm.c) and [the guard test controller](probes/flickterm.py) first. Install a C compiler, pkg-config and GLib development headers version 2.72 or newer for Flickterm. Run the following commands.

```sh
python3 -m portal.probe_runner --project sshpilot --git ../sshpilot
python3 -m portal.probe_runner --project flickterm --git ../flickterm
```

These two commands explicitly run the allowlisted release units. They never use a moving branch. The ordinary build and verify commands do not run them. A verification report can contain recorded_cases from the public run while application_tests remains not_run for the local verifier. Comparing a downloaded report with its own checksums alone cannot establish that tests ran. Inspect the linked Actions attempt or reproduce the check independently.

## Agent interface

Read catalog.json, then architecture.generated.path and its sha256. In the referenced JSON, choose projects, the project ID and release or branch. Each record includes the exact Git link, blob, line range, column, function, scope, record ID and replay command. The span digest covers the raw full lines joined with LF, excluding the final LF. The ID covers the canonical source identity and the specific observation. Changed evidence receives a different ID. Queue IDs identify calls without authored notes in these four areas. The queue starts with differing files and prioritizes unresolved calls within each group. All branch matches are independent of release notes.

The topics table contains proposed questions and test plans. Use the entry’s topic to look these up. The execution field contains per-case results independently of the source records. The site publishes the latest run. The [test archive](https://mfat.github.io/software-evidence/history/#tests) preserves selected reports, starting with the first successful execution for both releases. To retain a new observation, compare the exact bytes of architecture/probes.json with the corresponding SHA-256 in the post-deployment job. Check each case against the original job log and commit those unchanged bytes as data/probe-history/ followed by the digest and .json extension. Regenerate docs and verify the site. The publisher will reject modifications to older reports on push builds. Save the JSON with the workflow revision and run ID if you need to retain a specific daily observation. The live report and the authored release archive have different retention periods.

See [AGENTS.md](AGENTS.md) for instructions on extending coverage. No external model, new API key or write permission on either application is required.
