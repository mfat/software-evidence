# Generate and reproduce behavior tests

[TVHplayer results](https://mfat.github.io/software-evidence/projects/tvhplayer/behavior.html) · [Machine-readable results](https://mfat.github.io/software-evidence/projects/tvhplayer/behavior.json) · [Reviewed plan](data/behavior/tvhplayer.json) · [Standalone Pages workflow](examples/behavior-pages.yml)

A project owner can test small functions from a tagged Python release without writing a project-specific runner. The generator reads the source and suggests tests from five built-in templates. A plan selects exactly which functions and expectations to use. Only an adopted plan can run. Registering a project or asking an agent for suggestions leaves execution off.

## What TVHplayer demonstrates

The [v4.9.1 registration](data/projects/tvhplayer.json) selects the tagged source. The generator found six functions that fit these expectations. The public report counts each case once, including the controls.

| Template | Function | Cases | Example of what the test checks |
| --- | --- | ---: | --- |
| redact-text | logs.sanitize | 12 | A synthetic secret disappears and ordinary text survives. |
| web-address | guide_feeds.is_web_address and playlist.is_web_address | 20 | Uppercase HTTPS works. An FTP address and an ordinary file path return false. |
| loopback-url | proxy.is_loopback_url | 12 | The host determines the result, even when the path contains “localhost”. |
| public-url-error | chromecast.cast_url_error | 12 | A URL containing credentials produces a message. A plain web example produces no message. |
| connection-ready | builtin_server.htsp_ready | 6 | A simulated connector records the address, timeout and cleanup. Refusal and timeout return false. |

A control helps catch misleading results. For example, deleting the entire log message would also remove the password. Keeping the surrounding labels and returning ordinary text unchanged are separate requirements. The [unrelated sample project](tests/test_behavior_cli.py) includes a function that always returns true so the test suite can check that all four negative cases fail.

## Verify a public result

Use Python 3.12, Git and Docker on a disposable Linux x86-64 machine. Use a trusted copy of the evidence repository at the revision linked from the report. Inspect the runner and plan before execution. Clone the application with its release tag into a sibling directory. From the evidence repository root, download the original file and run the comparison.

```sh
curl -fsSL https://mfat.github.io/software-evidence/projects/tvhplayer/behavior.json -o behavior.json
python3 -m portal behavior verify --project tvhplayer --git ../tvhplayer --report behavior.json
```

Use `--expected HASH` to additionally check the original bytes against the “Behavior report SHA-256” value from the linked Actions jobs. The verifier uses the plan in the trusted checkout and reruns the cases in reverse order. Exit code zero means every outcome matched, including any failures. Check the counts as well. The local replay compares measurements. It cannot authenticate a claimed GitHub run by itself.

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

For standalone hosting follow [repository setup](PROJECTS.md) and choose [the opt-in workflow](examples/behavior-pages.yml). Commit registrations under `data/projects/` and adopted plans under `data/behavior/` with matching IDs. Other registered projects remain source-only. Each publication runs the approved tests twice in read-only jobs, once in reverse order. Both jobs must agree on all results, the plan and the workflow attempt. Disagreement or missing execution blocks the build. Matching failures and errors appear in the public report. A passing deployment alone says nothing about the test outcomes.

## Scope and safeguards

- Discovery reads Git blobs for the registered release. It never imports the application. It considers small top-level Python functions with a recognized signature and restricted syntax. It can miss candidates and suggest unsuitable ones. Use at most 32 selections per plan. C code, GUI interactions, application startup, real services and arbitrary custom test scripts are outside this version.
- The plan binds the release commit, file hashes, selected lines, permitted dependencies, generated inputs and expectations, worker image and test program hashes. A changed release or generator needs a fresh plan. Compare it with the previous one before adoption. The default branch and agent replies cannot extend the plan.
- The [worker](portal/behavior_worker.py) loads the selected function with restricted dependencies in a disposable, non-root, read-only container per function. Each case runs in a fresh process with resource limits. The worker gets no network access, credentials or host mounts. Fetching public Git objects and the pinned base image can require network access on the host. Use a disposable runner for unfamiliar code.
- Each [template](portal/behavior_cases.py) defines synthetic inputs, controls, expected answers and limits. Reports include descriptions and result labels. Raw return values, logs and exception text stay out of the report. Inspect the pinned template for exact inputs.
- These tests exercise extracted functions. They cannot establish that the full application uses the same dependencies, handles every input, or behaves the same in a packaged build. Results never alter source coverage, resolve a call automatically or authorize a TRUST.md declaration.
