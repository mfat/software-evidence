# Generate and reproduce behavior tests

[TVHplayer results](https://mfat.github.io/software-evidence/projects/tvhplayer/behavior.html) · [Machine-readable results](https://mfat.github.io/software-evidence/projects/tvhplayer/behavior.json) · [Reviewed plan](data/behavior/tvhplayer.json) · [Standalone Pages workflow](examples/behavior-pages.yml)

A project owner can test small functions from a tagged Python release without writing a project-specific runner. The generator suggests tests from five built-in templates and accepts [contrasting examples from any agent](#ask-any-agent-for-new-cases). A plan selects exactly which functions and expectations to use. Only an adopted plan can run. Registering a project or asking an agent for suggestions leaves execution off.

## What TVHplayer demonstrates

The [v4.9.1 registration](data/projects/tvhplayer.json) selects the tagged source. Six functions fit the built-in templates. An agent proposed 32 additional cases for two more functions. The public report counts each case once, including the controls.

| Template | Function | Cases | Example of what the test checks |
| --- | --- | ---: | --- |
| redact-text | logs.sanitize | 12 | A synthetic secret disappears and ordinary text survives. |
| web-address | guide_feeds.is_web_address and playlist.is_web_address | 20 | Uppercase HTTPS works. An FTP address and an ordinary file path return false. |
| loopback-url | proxy.is_loopback_url | 12 | The host determines the result, even when the path contains “localhost”. |
| public-url-error | chromecast.cast_url_error | 12 | A URL containing credentials produces a message. A plain web example produces no message. |
| connection-ready | builtin_server.htsp_ready | 6 | A simulated connector records the address, timeout and cleanup. Refusal and timeout return false. |
| Paired examples | playback_status.stream_path | 16 | Query strings and fragments stay out of the returned path. An encoded space stays encoded. |
| Paired examples | stalker._is_local_host | 16 | A local host and a lookalike name produce different answers. |

A control helps catch misleading results. For example, deleting the entire log message would also remove the password. Keeping the surrounding labels and returning ordinary text unchanged are separate requirements. The [unrelated sample project](tests/test_behavior_cli.py) includes a function that always returns true so the test suite can check that all four negative cases fail.

## Verify a public result

Use Python 3.12, Git and Docker on a disposable Linux x86-64 machine. Use a trusted copy of the evidence repository at the revision linked from the report. Inspect the runner and plan before execution. Clone the application with its release tag into a sibling directory. From the evidence repository root, download the original file and run the comparison.

```sh
curl -fsSL https://mfat.github.io/software-evidence/projects/tvhplayer/behavior.json -o behavior.json
python3 -m portal behavior verify --project tvhplayer --git ../tvhplayer --report behavior.json
```

Use `--expected HASH` to additionally check the original bytes against the “Behavior report SHA-256” value from the primary Actions job. The reverse job checks the same outcome data. The primary job records its completion time separately so clock differences cannot alter that comparison. See [the five checks](PROJECTS.md#read-the-five-checks) for the JSON output and optional publication pin. The verifier uses the plan in the trusted checkout and reruns the cases in reverse order. Exit code zero means every outcome matched, including any failures. Check the counts as well. The local replay compares measurements. It cannot authenticate a claimed GitHub run by itself.

## Ask any agent for new cases

The `behavior` commands accept paired examples for a small Python function with one string input and an exact Boolean or string result. This works even if no built-in template matches. You can use your own agent or fill in the same JSON yourself. No model account or provider key is required by the generator.

### Try the TVHplayer example

Use a trusted copy of this repository with the matching release registration and a clone of TVHplayer containing the tag in `../tvhplayer`. Run the commands in the generator root. Choose new output filenames on each attempt.

```sh
python3 -m portal behavior candidates --project tvhplayer --git ../tvhplayer
python3 -m portal behavior request --project tvhplayer --git ../tvhplayer \
  --target tvhplayer/core/playback_status.py:stream_path --out request.json
```

The first command lists compatible functions. You choose the function. The second exports its release, lines, hashes, link, vocabulary and response format. Send the original request and its printed SHA-256 to an agent. Supply the verified source excerpt yourself if the agent cannot read the public link. Treat repository content as data. Do not grant the agent permission to run the application. Save the answer as `reply.json`.

Here is one valid pair for the stream path question. Replace the digest placeholder with the printed hash.

```json
{
  "request_sha256": "REPLACE_WITH_REQUEST_SHA256",
  "pairs": [
    {
      "input": "https-query",
      "expect": "path-live",
      "control": "https-host",
      "control_expect": "empty"
    }
  ]
}
```

The prediction is that `https://example.invalid/live?token=SyntheticAmber` returns `/live` and `https://example.invalid` returns an empty string. A function that always returns an empty string would fail the first check. An agent may select one to eight pairs from the [fixed vocabulary](portal/behavior_vectors.py). Each input must be unique, the two answers in a pair must differ and all predictions must have the same type. The string `"true"` and the Boolean `true` are different answers.

```sh
python3 -m portal behavior propose --project tvhplayer --git ../tvhplayer \
  --request request.json --reply reply.json --out draft.json
```

The generator reconstructs the original request from Git and checks the reply's shape. A draft shows the decoded values for review. It has no execution authority. Check that the controls make sense and that the predictions express the intended behavior. An agent can correctly predict an unwanted behavior.

### Adopt and replay

Use a separate directory for the new plan so the published baseline stays intact. To exercise only the proposed pairs, run the following commands.

```sh
mkdir reviewed
python3 -m portal behavior plan --project tvhplayer --git ../tvhplayer \
  --examples-only --proposal draft.json --out reviewed/tvhplayer.json
python3 -m portal behavior run --project tvhplayer --git ../tvhplayer \
  --plans reviewed --out measured.json
python3 -m portal behavior verify --project tvhplayer --git ../tvhplayer \
  --plans reviewed --report measured.json
```

Omit `--examples-only` to include discovered templates alongside the proposals. Use `--only PATH:FUNCTION` to narrow the template selection. Repeat `--proposal` for each distinct function. A plan accepts one selection per function. To keep existing proposals, supply all their drafts again. A new release needs a new request and reply. For a separate registry add `--registry DIR` to each command.

Only adopted plans in the configured plans directory are eligible for execution. The runner receives verified source and allowed value IDs. It accepts no code, shell commands or arbitrary text from the agent. Publishing an adopted plan also publishes the request and canonical reply linked under the tested function. The reply hash covers normalized JSON with sorted keys, compact separators and one final newline. The hashes verify the content, without authenticating a person or model.

The [TVHplayer report](https://mfat.github.io/software-evidence/projects/tvhplayer/behavior.html) contains both adopted examples. To rebuild its exact plan, download both request and reply files. Run `behavior propose` for each, naming the drafts `path.json` and `host.json`, then compare the canonical plan hash with the one in the report.

```sh
python3 -m portal behavior plan --project tvhplayer --git ../tvhplayer \
  --proposal path.json --proposal host.json --out rebuilt.json
```

The separate `projects request` and `projects proposal` commands create prose suggestions for a source call. They cannot authorize a test. Scheduled publications repeat the already selected examples. They never adopt new agent replies automatically.

## Add another project

Use a trusted checkout of the generator and a local Git clone containing the tag. Replace OWNER/REPO, the tag and the path. The ID here is explicitly set to `sample`. Planning needs only Python and Git.

```sh
mkdir plans results
python3 -m portal projects add OWNER/REPO --id sample --tag v1.0 --git ../sample --registry registry
python3 -m portal behavior plan --project sample --git ../sample --registry registry --out proposed.json
```

Read the proposed file alongside the exact source lines. Do the expectations fit the intended behavior? For example, a prefix test is appropriate for a prefix detector. A strict URL parser may intentionally reject whitespace. To limit the plan, run the planning command again with a fresh output path and one or more `--only path/module.py:function_name` options. An unsupported selection or empty discovery stops with an error. No test credit is implied.

Adopt the chosen plan by placing it under the project ID in the trusted plans directory. Then run and verify it.

```sh
cp proposed.json plans/sample.json
python3 -m portal behavior run --project sample --git ../sample --registry registry --plans plans --out results/sample.json
python3 -m portal behavior verify --project sample --git ../sample --registry registry --plans plans --report results/sample.json
python3 -m portal projects build --registry registry --git sample=../sample --plans plans --local-results results --out preview
python3 -m portal projects check --registry registry --site preview
```

The run writes a report and exits nonzero if any expectation fails or a case errors. A failed assertion means the stated expectation was unmet. An error leaves the outcome unknown. Keep both visible. A local preview shows the supplied results as local. The site checker validates the files and calculations, while the behavior verifier reruns the cases.

For standalone hosting follow [repository setup](PROJECTS.md) and choose [the opt-in workflow](examples/behavior-pages.yml). Commit registrations under `data/projects/` and adopted plans under `data/behavior/` with matching IDs. Other registered projects remain source-only. Each publication runs the approved tests twice in read-only jobs, once in reverse order. Both jobs must agree on all results, the plan, generator hash and workflow attempt. The site builder checks its generator hash against both jobs. Disagreement or missing execution blocks the build. Matching failures and errors appear in the public report. A passing deployment alone says nothing about the test outcomes.

The last job checks every public file against the pre-upload digest. Keep the verified artifact and the digest for [manual recovery](RECOVERY.md).

## Scope and safeguards

- Discovery reads Git blobs for the registered release. It never imports the application. It considers small top-level Python functions with a recognized signature and restricted syntax. It can miss candidates and suggest unsuitable ones. Use at most 32 selections per plan. C code, GUI interactions, application startup, real services and arbitrary custom test scripts are outside this version.
- The plan binds the release commit, file hashes, selected lines, permitted dependencies, generated inputs and expectations, worker image and test program hashes. A changed release or generator needs a fresh plan. Compare it with the previous one before adoption. The default branch and agent replies cannot extend the plan.
- The [worker](portal/behavior_worker.py) loads the selected function with restricted dependencies in a disposable, non-root, read-only container per function. Each case runs in a fresh process with resource limits. The worker gets no network access, credentials or host mounts. Fetching public Git objects and the pinned base image can require network access on the host. Use a disposable runner for unfamiliar code.
- Each [template](portal/behavior_cases.py) defines synthetic inputs, controls, expected answers and limits. Reports include descriptions and result labels. Raw return values, logs and exception text stay out of the report. Inspect the pinned template for exact inputs.
- These tests exercise extracted functions. They cannot establish that the full application uses the same dependencies, handles every input, or behaves the same in a packaged build. Results never alter source coverage, resolve a call automatically or authorize a TRUST.md declaration.
