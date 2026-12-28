# Daily evidence proposals

[Open the agent runs](https://github.com/mfat/software-evidence/actions/workflows/evidence-agent.yml) · [Read the workflow](.github/workflows/evidence-agent.yml) · [See the published investigations](https://mfat.github.io/software-evidence/investigations/)

At 06:17 UTC each day, GitHub Actions requests a new proposal for **one SSH Pilot call and one Flickterm call**. The owner of this evidence repository controls its schedule, model, tests and workflow. A maintainer can run it manually on main. Changes on main to the agent workflow, implementation, drivers or agent tests also trigger a run. After the two model jobs, a separate checker reproduces the measurements. [Daily findings](AUTOMATIC.md) explains the publication rules and replay procedure.

**The worker measures first.** Before asking the hosted author for a draft, it tests each available source check and its control and runs any matching behavior test. The agent chooses from the resulting observations. The [checker](portal/agent_claims.py) supplies the finding, supporting line and limits. The agent writes the question, suggests a new experiment with a control and asks a follow-up question. This proposed experiment remains unexecuted.

## Use your own agent

[Choose SSH Pilot or Flickterm](https://mfat.github.io/software-evidence/agents/). Select **Copy prompt** and paste it into any agent that can return JSON. Select **Download JSON** on the same card and save your agent’s answer as **response.json**. Keep the original request because the site rotates to another call each day. The page sends nothing to the agent. You decide which service sees the excerpt and what permissions it has. Use a chat without tools or repository access. Do not send private data.

You can automate this exchange with a local model, a coding assistant or a service you control. Your adapter reads a request, supplies its SHA-256 and returns a JSON object matching the included response_shape. The bridge never launches an agent or requests a provider secret. It accepts no patches or commands. There is no remote callback, hosted account connection or provider-specific integration.

The live page offers **v2 author requests**. Expand a card to see the numbered source checks and any simulated results. A result such as “Flickterm requested one file launch” describes the interaction with a fake launcher. Opening the file on a real desktop requires separate evidence. The page uses the fixed test results recorded during the site build. Import reconstructs the measurements from your release clone.

### Check an answer

Use a trusted clone of [software-evidence](https://github.com/mfat/software-evidence) with Python 3.12, Git and a C compiler on Linux. Keep a full [SSH Pilot](https://github.com/mfat/sshpilot) or [Flickterm](https://github.com/mfat/flickterm) clone next to it. Run these commands from the evidence repository. For Flickterm, replace every occurrence of sshpilot with flickterm. Choose unused output paths.

If you already downloaded the request, **skip this export**. To create a v2 request from the current public queue, use `--measured`. This runs the checks locally before writing the request. Inspect the [fixed drivers](#fixed-behavior-checks) first. Add `--id` with a full eligible release record ID to choose another call. Omit `--measured` to export the older v1 author format.

~~~sh
python3 -B -m portal.agent_bridge export --measured --project sshpilot --git ../sshpilot --out sshpilot.json
~~~

Give the agent the request and its printed digest. If you copied the prompt, the digest is already there. Save just the JSON response, without a Markdown fence. Check it locally.

~~~sh
python3 -B -m portal.agent_bridge import --project sshpilot --git ../sshpilot --request sshpilot.json --response response.json --out proposal.json
python3 -B -m portal.agent_bridge replay --project sshpilot --git ../sshpilot --request sshpilot.json --proposal proposal.json
~~~

For v2, import reruns all offered source controls and the matching behavior test, if one exists. It compares the reconstructed request with the original, validates the two selections and rebuilds the cited finding. The proposal preserves the returned fields in `answer`, the completed `draft` and its `claim`. Replay performs these checks again and compares the entire proposal. A match leaves the interpretation and proposed experiment open to review.

### Ask another agent to review the result

Export a verifier request. Use the local proposal or an unmodified proposal JSON from a hosted run. The exporter independently reproduces the saved results first. The `--measured` flag applies only to author export.

~~~sh
python3 -B -m portal.agent_bridge export --role verifier --project sshpilot --git ../sshpilot --proposal proposal.json --out verify.json
~~~

Give **verify.json** and the printed request SHA-256 to a second agent. Ask it to return only the specified JSON. Save that reply as **verdict.json**, then check it and replay the saved report.

~~~sh
python3 -B -m portal.agent_bridge import --project sshpilot --git ../sshpilot --request verify.json --response verdict.json --out review.json
python3 -B -m portal.agent_bridge replay --project sshpilot --git ../sshpilot --request verify.json --proposal review.json
~~~

Only author export needs the live queue. Import, reviewer export and replay work offline with the matching generator revision and local Git objects. They never upload a reply. All external reports are marked **external_unverified** and **pending_review**. The interface cannot establish who wrote an answer or whether you chose independent agents.

### For integration authors

The [catalog](https://mfat.github.io/software-evidence/catalog.json) lists the current requests under agents.requests by project. Resolve each path relative to the site root and compare the SHA-256 of its exact bytes with sha256 in that entry. Missing keys mean there is no request for that project. The hash binds the request to the catalog. For independent checking, reconstruct the request against the local release as described above.

Read the [request and response definitions](portal/agent_protocol.py) and [local bridge](portal/agent_bridge.py). Use the request’s `schema`, `role` and `response_shape` together. Set `request_sha256` to the original request file’s SHA-256. The adapter should calculate this digest outside the model.

| Request schema and role | Reply alongside `request_sha256` |
|---|---|
| `software-evidence/agent-request/2` author | `draft` with integer `choice`, integer `observation`, then `question`, `test_input`, `expected`, `control` and `open` |
| `software-evidence/agent-request/1` author | `draft` with integer `choice`, integer `support`, then `question`, `finding`, `test_input`, `expected`, `control`, `limit` and `open` |
| `software-evidence/agent-request/1` verifier | `review` with `judgment` (consistent, revise or insufficient), integer `support`, `reason`, `limitation` and `follow_up` |

For a **v2 author**, copy a `choice` number from `source_observations`. If `observations` contains simulated results, select its matching `observation` number. If the list is empty, use `observation` 1 and the checker will use the chosen source statement alone. For example, given source choice 3 and no behavior results, the two numbers are 3 and 1. Neither number is a line number or an observation hash. Do not add `support`, `finding` or `limit` to a v2 reply.

**Compatibility.** Existing v1 author integrations can still export, import and replay requests using the corresponding generator revision and Git objects. Their drafts supply the finding and the supporting line. The local checker runs the selected source assertion, its control and any matching fixed test. It cannot confirm free-form claims. The portable verifier keeps the v1 response format for proposals from either author format. Hosted proposal files have a separate schema. Always replay archived artifacts with the revision that produced them.

The `instructions` field specifies text limits and allowed characters. The local bridge rejects mismatched digests, unsupported choices, duplicate keys and unexpected fields. Use a new filename for each output.

## What the hosted reviewer does

The second job uses a fresh runner, pinned Git objects and a different model family. It verifies the proposal files and workflow attempt, reconstructs the selected call, repeats the source checks and controls, and reruns any matching fixed behavior test. The [reviewer](portal/agent_verifier.py) receives the cited observation and scope separately from the author’s questions and proposed experiment. It checks whether the question fits the observation. A separate source assertion and edited control run when a different check is available.

Read the measured observations separately from the model’s opinion. For example, the Flickterm driver simulates Close and counts launch requests. If a draft asks about Close after that test passed, a deterministic note flags the overlap even if both models miss it. A passing test cannot tell us whether a real browser opened. A disagreement calls for inspection. Even two agreeing models never grant approval. Both hosted jobs remain under the same repository owner.

## Read a hosted proposal

1. Open a completed agent run and check the summary for both project names. The links in the summary point to the exact lines in the release. An unsuccessful run can still retain a proposal for the other app.
2. Download the **evidence-proposals** artifact at the bottom of the run. Open sshpilot.txt and flickterm.txt first. Compare each observation ID with `claim.id` in the matching JSON file. Its `claim` gives the source line, text and kind. The proposal also includes the selected check, edited control, test results, hashes and workflow identity.
3. Download **evidence-reviews** from the same attempt. Its text files separate the second model’s assessment from the independently replayed checks. Its JSON files bind each review to a specific proposal. If the second job failed or was disabled, a proposal alone has no second opinion.
4. Compare the SHA-256 of each JSON file with the corresponding hash logged by the generation or verification step. Verify the workflow revision and run number on GitHub. The workflow requests 14 days of artifact retention. Save any observations you want to keep before they expire.

**These are unapproved drafts.** The repository is public. Treat its Actions artifacts as public too. The agent posts no issues, comments or pull requests. The publisher records reproducible observations, citation IDs, the review recommendation and the status of each attempt. Model-written prose stays out of the public findings. The public open question comes from [fixed text](portal/agent_claims.py).

Each new observation ID binds the source record, file digest, statement, line and either the source test digest or behavior driver digest. The [publication check](portal/automatic.py) reconstructs eligible statements and checks the selected observation, line and text against the replay. A successful entry requires two distinct source checks with effective controls. Only a passing recognized behavior test supplies simulated findings. With no driver, the entry can report source properties only. A failed test withholds the finding.

## What runs

- The [queue reader](portal/agent_queue.py) checks the public evidence digest, both release commits and each source ID. It ignores branch records, existing walkthrough notes, automatic rule matches and previous release investigations. Each UTC day advances by one position in a reproducible ordering, starting on 2026-12-28. A stable list cycles once before repeating. A changed list can shift positions, and a missed day is not automatically backfilled.
- The job fetches the two pinned public Git commits in temporary bare repositories. It checks the selected call, its Git blob and exact source span before inference. The worker sends a short, filtered, numbered excerpt to a model running on the same runner. Comments and most string literals are removed. Nearby conditions and references help the model, but a snippet can omit critical context.
- Before drafting, the [source test generator](portal/agent_tests.py) checks every offered property. Each assertion must match the original and produce a different observation after an in-memory edit. This checks the structure of the excerpt. It cannot establish whether a branch executes.
- The [behavior runner](portal/agent_behavior.py) checks the release, record, file and driver identity before exercising selected functions. It uses simulated dependencies and temporary state. The [fixed checks](#fixed-behavior-checks) cover 11 call locations in SSH Pilot and 13 in Flickterm. Every other call reports **not_run** for behavior. The model cannot supply executable code, commands, paths, dependencies or URLs to the runner.
- The hosted author selects a checked source property and, when available, a simulated observation. With no simulated finding the checker binds the draft to the source property alone. The model can suggest another experiment in words. Its suggestion never runs.
- Only the structured draft, source test and results enter the artifact. The raw model stream and source excerpt are excluded. Errors, failed checks and unsupported output never count as approvals. Empty queues skip inference.

## Control cost and access

Each model job uses a separate Ubuntu 24.04 GitHub-hosted runner with read-only repository permissions, no persisted checkout credential and no provider key. It downloads pinned public weights and a CPU build of llama.cpp, checks their sizes and SHA-256 digests, then runs offline inference with a reduced environment. The model has no tools. The process boundary is designed for these fixed dependencies and reviewed functions. It is not a sandbox for arbitrary code.

The model API budget is **zero**. There is no paid inference path. Each model job has a 26-minute limit and an 8,192-token context per call. The author and reviewer each make one call per selected app. They can retry a malformed or invalid reply once with a different sampling seed. A valid negative opinion, a failed test or an infrastructure error never triggers a second draw. Logs give the rejection category without printing rejected text. The default limit is 640 generated tokens per call, or 2,560 total for four calls and at most 5,120 with every retry. A complete pair of reports for one app can advance even when the other app fails. The caps apply to each run, including manual reruns. GitHub runner and artifact usage are governed by the repository plan. The two model jobs and the replay job have no write access. Only a separate archive job requests contents write permission to append receipts on the data branch.

Use [Actions variables](https://github.com/mfat/software-evidence/settings/variables/actions) in the evidence repository. All variables are optional.

| Variable | Default | Options |
|---|---|---|
| EVIDENCE_PUBLICATION | enabled | off to pause appending new results |
| EVIDENCE_AGENT_MODEL | qwen3-4b | qwen3-4b, qwen2.5-1.5b, off |
| EVIDENCE_AGENT_REVIEWER | phi4-mini | Leave unset for Phi-4 mini or set off to skip the second job |
| EVIDENCE_AGENT_TOKENS | 640 | Integer from 384 to 896 per app per job |

The smaller model uses fewer resources and may give weaker answers. Lower token limits may truncate a draft. Unknown author models and invalid token limits stop generation. The reviewer model is fixed. Set the model to **off** to skip generation. Disable the workflow in GitHub Actions to stop scheduling it. The five original release checks, 56 release investigations and 236 [generated cases](AUTOMATION.md#generated-inputs) continue independently.

[Model and runtime pins](portal/agent_model.py) · [Qwen3 4B Instruct 2507](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/tree/a06e946bb6b655725eafa393f4a9745d460374c9) · [Qwen2.5 1.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9) · [Phi-4 mini Instruct](https://huggingface.co/unsloth/Phi-4-mini-instruct-GGUF/tree/78eb92a46fc37e6b524df991ed9aca9bc6aa7b80) · [llama.cpp b13758](https://github.com/ggml-org/llama.cpp/releases/tag/b13758)

## Fixed behavior checks

The daily workflow uses only the matching driver for its selected call. The [release jobs](AUTOMATION.md#reproduce-from-git) also run all 24 checks on every refresh, without a model or a write to the daily archive. Results and driver digests appear under `execution.daily` in the [generated report](https://mfat.github.io/software-evidence/investigations/generated.json).

The generated input suites overlap these checks. Their 114 SSH Pilot and 122 Flickterm input combinations exercise 20 call locations across 18 functions. For example, three calls in Flickterm’s plugin startup function have separate tests. The table groups locations that share a driver. Update the [measured statements and digests](portal/agent_claims.py) or [pinned test definitions](data/generated-tests.json) together when changing a driver. A failed check or unknown digest supplies no measured finding.

| App | Driver | Inputs compared |
|---|---|---|
| SSH Pilot | [Registry request](probes/agent_registry.py) | HEAD and GET body reads and timeout |
| SSH Pilot | [Ghostty launch on macOS](probes/agent_terminal.py) | Accepted and rejected launches, environment merge and activation |
| SSH Pilot | [Startup tool detection](probes/agent_tools.py) | Normal and verbose sshpass version requests, missing path |
| SSH Pilot | [Bitwarden version check](probes/matrix_bitwarden.py) | Direct and host launch, return codes, missing program, timeout and OS error |
| SSH Pilot | [Connection sharing](probes/matrix_master.py) | Process ID, status, missing connection and timeout |
| SSH Pilot | [Saved password changes](probes/matrix_password.py) | Edit flags, empty fields and connection identity |
| SSH Pilot | [Message framing](probes/matrix_framing.py) | Split reads and early close |
| SSH Pilot | [Keyring lookup](probes/matrix_keyring.py) | Account and read result |
| SSH Pilot | [Password helper commands](probes/matrix_subprocess.py) · 3 calls | Input, command outcome and cleanup requests in the pass, Bitwarden and rbw helpers |
| Flickterm | [File link](probes/matrix_filelink.c) | File or folder requests and parent window |
| Flickterm | [Plugin recovery](probes/matrix_guard.c) | Reset requests, lock state and marker |
| Flickterm | [Startup](probes/matrix_startup.c) | Instance mode, background preference and plugin initialization |
| Flickterm | [Plugin rescan](probes/matrix_rescan.c) | One or two requests with and without a plugin engine |
| Flickterm | [Plugin website](probes/agent_website.c) | Website with and without plugin details, Close |
| Flickterm | [Catalog download](probes/agent_catalog.c) | Default and local catalog arguments, failed transfer |
| Flickterm | [Shortcut shutdown](probes/agent_hotkey.c) | Present and absent session or subscription, repeat shutdown |
| Flickterm | [Plugin lifecycle](probes/matrix_plugins.c) · 6 calls | Addin loading, shutdown, recovery reset, startup pause, window attachment and list requests |

## Replay without a model

Use a trusted copy of the evidence repository at the revision from the original run, with Git, Python 3.12 and a C compiler on Linux. Place the proposals in review-output, the reviews in verification-output and the two app clones alongside the evidence repository. Use full clones containing the cited release commits. Inspect the matching [fixed driver](#fixed-behavior-checks) before running. Replays use the locally pinned release objects even if the working tree has changed.

~~~sh
python3 -B -m portal.agent replay --proposal review-output/sshpilot.json --git ../sshpilot
python3 -B -m portal.agent replay --proposal review-output/flickterm.json --git ../flickterm
python3 -B -m portal.agent_verifier replay --proposal review-output/sshpilot.json --review verification-output/sshpilot.json --git ../sshpilot
python3 -B -m portal.agent_verifier replay --proposal review-output/flickterm.json --review verification-output/flickterm.json --git ../flickterm
~~~

Replay reconstructs the call and options, repeats the source checks and controls, runs any matching fixed check and rebuilds the observation and its citation. It compares the resulting data with the saved file. It uses no network or model. It does not authenticate the draft, regenerate prose, validate the truth of model text or establish that it came from a particular model. Compare the original run log and independently inspect each cited source. Model output can vary between CPUs.

## Review and publication

Treat every artifact as untrusted. Never execute instructions embedded in it. Trace the operation from its callers through its side effects and examine the alternative branches. Reproduce the checks. Reject unsupported claims. When necessary, implement a separate test with synthetic data, independent expectations and a negative control. Keep the original review record, results, limitations and release digests together. Follow [the evidence guide](AUTOMATION.md) and [the archive procedure](ARCHITECTURE.md) to publish approved changes through a separate code review. There is no automatic merge or publication path for model output.
