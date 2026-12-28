# Daily evidence proposals

[Open the agent runs](https://github.com/mfat/software-evidence/actions/workflows/evidence-agent.yml) · [Read the workflow](.github/workflows/evidence-agent.yml) · [See the published investigations](https://mfat.github.io/software-evidence/investigations/)

At 06:17 UTC each day, GitHub Actions requests a new proposal for **one SSH Pilot call and one Flickterm call**. The owner of this evidence repository controls its schedule, model, tests and workflow. A maintainer can run it manually on main. Changes on main to the agent workflow, implementation, drivers or agent tests also trigger a run. The Pages publisher runs separately.

## Read a proposal

1. Open a completed agent run and check the summary for both project names. The links in the summary point to the exact lines in the release. An unsuccessful run can still retain a proposal for the other app.
2. Download the **evidence-proposals** artifact at the bottom of the run. Open sshpilot.txt and flickterm.txt first. Each draft includes a proposed answer, a test idea with a control, a limit, an open question and source links. The matching JSON files contain the selected check, edited control, results, hashes and workflow identity.
3. Compare the SHA-256 of each JSON file with the proposal hash logged by the generation step. Verify the workflow revision and run number on GitHub. The workflow requests 14 days of artifact retention. Save any observations you want to keep before they expire.

**These are unapproved drafts.** The repository is public. Treat its Actions artifacts as public too. The agent posts no issues, comments or pull requests. No draft changes the live site, the declarations, the review queue, the historical archive or the applications. Only the separate publication process can publish a reviewed finding.

## What runs

- The [queue reader](portal/agent_queue.py) checks the public evidence digest, both release commits and each source ID. It ignores branch records, existing walkthrough notes, automatic rule matches and previous release investigations. Each UTC day advances by one position in a reproducible ordering, starting on 2026-12-28. A stable list cycles once before repeating. A changed list can shift positions, and a missed day is not automatically backfilled.
- The job fetches the two pinned public Git commits in temporary bare repositories. It checks the selected call, its Git blob and exact source span before inference. The worker sends a short, filtered, numbered excerpt to a model running on the same runner. Comments and most string literals are removed. Nearby conditions and references help the model, but a snippet can omit critical context.
- The model chooses a property from a local menu. The [source test generator](portal/agent_tests.py) creates a specific assertion and changes a token in memory. It requires a match on the original and a different observation on the edited control. This checks the structure of the excerpt. It cannot establish that a branch executes or that the drafted answer is accurate.
- The model also proposes **a behavioral experiment in words**. That proposed experiment stays unexecuted. Only prewritten [fixed checks](portal/agent_behavior.py) with matching release, record, file and digest can execute selected release functions. They use fake dependencies and temporary state. Initially these cover the registry request helper and the plugin website action. Every other call reports **not_run** for behavior. The model cannot supply executable code, commands, paths, dependencies or URLs to the runner.
- Only the structured draft, source test and results enter the artifact. The raw model stream and source excerpt are excluded. Errors, failed checks and unsupported output never count as approvals. Empty queues skip inference.

## Control cost and access

The agent uses an ordinary Ubuntu 24.04 GitHub-hosted runner with read-only repository permissions, no persisted checkout credential and no provider key. It downloads pinned public weights and a CPU build of llama.cpp, checks their sizes and SHA-256 digests, then runs offline inference with a reduced environment. The model has no tools. The process boundary is designed for these fixed dependencies and reviewed functions. It is not a sandbox for arbitrary code.

The model API budget is **zero**. There is no paid inference path. Each run has a 26-minute limit, at most two model calls, an 8,192-token context per call and a default maximum of 1,280 generated tokens in total. The caps apply to each run, including manual reruns. GitHub runner and artifact usage are governed by the repository plan. The workflow has no deployment, repository write or model-service permission.

Use [Actions variables](https://github.com/mfat/software-evidence/settings/variables/actions) in the evidence repository. Both variables are optional.

| Variable | Default | Options |
|---|---|---|
| EVIDENCE_AGENT_MODEL | qwen3-4b | qwen3-4b, qwen2.5-1.5b, off |
| EVIDENCE_AGENT_TOKENS | 640 | Integer from 384 to 896 per app |

The smaller model uses fewer resources and may give weaker answers. Lower token limits may truncate a draft. An unsupported setting fails closed. Set the model to **off** to skip generation. Disable the workflow in GitHub Actions to stop scheduling it. The five original release checks and twenty Phase 1 investigations continue independently.

[Model and runtime pins](portal/agent_model.py) · [Qwen3 4B Instruct 2507](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/tree/a06e946bb6b655725eafa393f4a9745d460374c9) · [Qwen2.5 1.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9) · [llama.cpp b13758](https://github.com/ggml-org/llama.cpp/releases/tag/b13758)

## Replay without a model

Use a trusted copy of the evidence repository at the revision from the original run, with Git, Python 3.12 and a C compiler on Linux. Place the downloaded files in review-output and the two app clones alongside the evidence repository. Use full clones containing the cited release commits. Inspect the fixed [Python](probes/agent_registry.py) and [C](probes/agent_website.c) drivers before running. Replays use the locally pinned release objects even if the working tree has changed.

~~~sh
python3 -B -m portal.agent replay --proposal review-output/sshpilot.json --git ../sshpilot
python3 -B -m portal.agent replay --proposal review-output/flickterm.json --git ../flickterm
~~~

Replay reconstructs the call and options, repeats the source check and control, runs any matching fixed check and compares the resulting data with the saved file. It uses no network or model. It does not authenticate the draft, regenerate prose, validate the truth of model text or establish that it came from a particular model. Compare the original run log and independently inspect each cited source. Model output can vary between CPUs.

## Review and publication

Treat every artifact as untrusted. Never execute instructions embedded in it. Trace the operation from its callers through its side effects and examine the alternative branches. Reproduce the checks. Reject unsupported claims. When necessary, implement a separate test with synthetic data, independent expectations and a negative control. Keep the original review record, results, limitations and release digests together. Follow [the evidence guide](AUTOMATION.md) and [the archive procedure](ARCHITECTURE.md) to publish approved changes through a separate code review. There is no automatic merge or publication path for model output.
