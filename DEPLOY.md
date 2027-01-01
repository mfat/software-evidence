# Publishing and monitoring

The [production workflow](.github/workflows/pages.yml) runs on every push to main, daily at 04:23 UTC and on manual dispatch from main. The schedule is a requested start time. GitHub can delay scheduled jobs. The Pages source is **GitHub Actions**. The [workflow history](https://github.com/mfat/software-evidence/actions/workflows/pages.yml) shows successful and failed runs.

The [public catalog](https://mfat.github.io/software-evidence/catalog.json) lists the project indexes and declaration locations. Check the [live snapshot](https://mfat.github.io/software-evidence/snapshot.json) for each project's last successful observation. The repository's data/snapshot.json and docs/ are a dated, reproducible baseline. Scheduled runs publish new observations from an ephemeral checkout without writing to any repository.

The [release rehearsal](evidence/5b/README.md) compares offline builds on two separate runners before the refresh. Each uses a digest-pinned Python image and a [hashed Linux wheel lock](requirements-rehearsal.txt). The build retains the frozen and live manifests outside Pages. After deployment, the source verification job also checks the combined site against the full live manifest.

## Run now

Open **Actions → Publish software evidence → Run workflow**, select main and run it. Wait for the release tests, build, deploy and public verification jobs. Check each project's checked_at in the live snapshot and follow the two URLs in the catalog's declarations object. GitHub may serve cached files for several minutes.

Only read-only test jobs run [the integration setup](tools/integration-deps.sh) and the release checks. The jobs that append records, build the site and deploy it never run application code. The two Pages jobs exercise identical fixed inputs and services. The local switch `--integration-only` is rejected in Actions mode.

The `runtime-reviews` job runs the [runtime scanners](SCANNERS.md#runtime-scanners) on every selected source review: the install step and a short start of each reviewed version, in a container with the network cut off. It is the only job that runs code from the reviewed projects. Its access is read-only and it holds no secret. The build treats its reports as untrusted input, shows one only when it names exactly the reviewed version, and otherwise publishes the page with runtime scanners marked as not run. A failure of this job never blocks publication.

The `desktop` and `desktop-replay` jobs run the [Linux desktop checks](DESKTOP.md) in separate disposable containers. The build binds the results to this run and validates agreement before rendering the page. Verification downloads and checks the desktop page and report after deployment.

A separate job runs the [isolated release tests](AUTOMATION.md). It passes the five original test results, 56 investigation results, 37 fixed daily results and 338 generated input results (236 simulations and 102 local integrations) to the build as structured data. A second read-only job repeats all 37 daily checks, regenerates the inputs and exercises the combinations in reverse order. Any disagreement blocks deployment. When rerunning, select all jobs so that the release tests and the build have the same run attempt. A measured failure is published. Wrong source pins block execution.

The build runs the generator tests, fetches release tags and Git trees, compares every cited range with the tagged source, checks the default branch and public issue states, and looks up published advisory IDs. Only the refresh step receives a short-lived read-only GitHub job token. No personal token is required. Local refresh is anonymous.

The build rehearses [optional declaration export](TRUST-SUPPORT.md) with an unpublished synthetic project. It verifies the real publication against the checked-in profiles. A moved tag, missing source, changed excerpt, malformed profile, failed reference validation or failed consistency check stops publication. The previous site can remain visible. Unavailable advisory data is marked unknown. New releases and changed default-branch files trigger review notices. This automation does not move the release pins, rewrite an answer, change the declaration review dates, run either app or assess its security.

The deploy job receives only the verified public files, Pages write and identity-token permissions. After deployment, a separate job with no repository permissions downloads the home page, both declarations, the catalog, the snapshot, the generated evidence, the test report and the HTML and JSON for the investigations, explorer and archive. It compares their SHA-256 hashes with the build outputs and retries while the site propagates. A failure at this stage flags a live mismatch and does not roll back the site. The workflow never commits to the application repositories. Do not add credentials or private disclosures to inputs. The public artifact includes the generated .nojekyll file.

The combined workflow also [rehearses recovery](RECOVERY.md) on disposable copies. It publishes both standalone formats in separate subdirectories, checks the complete public contents and restores the downloaded backups on a fresh runner. The backups cover only those subdirectories.

For hosted portable reports, `projects build` and `projects check` bind every project to the publisher checkout, run and attempt. The source-only [workflow](examples/repository-pages.yml) selects this with `--actions`. The [two-worker workflow](examples/behavior-pages.yml) enables it through `--with-behavior`. Preserve the hashes in the build and verification logs separately from the public site. [Verification fields](PROJECTS.md#read-the-five-checks) distinguish saved outcomes from fresh checks.

The two read-only behavior jobs also run the [verification trials](PROJECTS.md#check-the-verifier-itself) using a disposable synthetic Git release. The primary job sends the result. The other sends a digest over every field except the suite completion time. The build checks the expected outcomes, fixture commit, generator digest, worker platform and workflow attempt before publishing `verification/index.html` and `verification/report.json`. Both files are included in the public hash check. The standalone examples remain independent of these trials.

After the live file check, a separate read-only job [replays individual answers](tools/replay_answers.py). It checks the publication hashes and origin, fetches each registered release tag into a fresh bare clone, and uses the trusted generator checkout to rerun the selected functions in isolation. The job reports matching failures as failures of the expectation. A replay mismatch fails the job after deployment. It cannot roll back a published site. See [the local command](PROJECTS.md#reproduce-one-answer).

The build also inventories the exact app release and default-branch snapshots. Changes to existing archive entries stop a push deployment. A new or corrected record must be captured before publication. See [the architecture and archive guide](ARCHITECTURE.md) for local clone requirements and the full build.

## Reproduce the offline baseline

Use Python 3.11 or later. From the repository root run the following on Linux or macOS. Skip refresh to reproduce the committed baseline.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements-publish.txt
python3 -m unittest discover -v
python3 -m portal refresh
python3 -m portal build --out public --profiles data/publishers.json
python3 -m portal verify --site public --trust --profiles data/publishers.json
python3 -m http.server 8000 --bind 127.0.0.1 --directory public
```

Open [the preview](http://127.0.0.1:8000/). To intentionally update the offline baseline, build and verify again with docs in place of public. Commit the data and generated changes together. Keep the profiles accurate as described in [TRUST-SUPPORT.md](TRUST-SUPPORT.md). A build without profiles omits both declarations and their archive.

## Troubleshooting

If the site stops updating, check the most recent run and the default branch. Fix a source mismatch by investigating the exact path and release commit before changing a record. Retry a transient API failure with a manual run. Verify that Pages still uses GitHub Actions and deployments target only main. If GitHub disables schedules for inactivity, re-enable this workflow from Actions. The two apps require no extra permissions or workflows.
