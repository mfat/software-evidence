# Add a repository

[Repository reports](https://mfat.github.io/software-evidence/projects/) · [TVHplayer test case](https://mfat.github.io/software-evidence/projects/tvhplayer/) · [Registration files](data/projects/) · [Standalone deployment](examples/repository-pages.yml)

Use Python 3.12 and Git from the root of the evidence repository. The repository commands use only the Python standard library and Git. They work without a hosted model, any of the reference apps, Docker or the TRUST.md validator.

To run selected Python release functions, follow [the optional behavior test guide](BEHAVIOR.md). It explains how to generate a plan, check the expectations, run it in Docker and verify the report.

## Try one public repository

Replace OWNER/REPO with the GitHub name. Use an empty registry for an independent publication. The first command creates one configuration and a preview of that repository. The second checks the preview against the configuration.

```sh
python3 -m portal projects add OWNER/REPO --registry my-projects --out preview-site
python3 -m portal projects check --registry my-projects --site preview-site
```

Open `preview-site/index.html` locally. Use `--name` for a display name, `--id` for a unique lowercase slug and `--tag` to choose a specific tag. Without a tag the command uses the latest published GitHub release. A repository without published releases needs an explicit Git tag. Pass `--root` repeatedly to select directories or individual files. The default scans from the root, so packaging helpers and examples may appear. Check the file list before publication.

For a concrete example, reproduce the [TVHplayer registration](data/projects/tvhplayer.json) in a new folder.

```sh
python3 -m portal projects add mfat/tvhplayer --name TVHplayer --tag v4.9.1 \
  --root tvhplayer --registry example-projects --out example-site
python3 -m portal projects check --site example-site --registry example-projects --replay
```

This example selects both Python and C under the application directory. It omits the packaging and screenshot helpers outside it. No TVHplayer-specific code, manual observations or tests are needed to generate the source report.

## Add more and publish

Run `projects add` again for another repository with the same registry and a new ID. Omit `--out` to create only the configuration. To regenerate the entire site, use these commands.

```sh
python3 -m portal projects build --registry my-projects --fetch --out site
python3 -m portal projects check --registry my-projects --site site --replay
```

The standalone output is a complete static site. For your own GitHub Pages site, put your chosen configurations in `data/projects/`, removing any sample configurations you do not want to publish. In a fork of the tool use [repository-pages.yml](examples/repository-pages.yml) as the Pages workflow under `.github/workflows/`. Enable GitHub Actions as the Pages source. Use one publishing workflow. The example refreshes on pushes to the default branch, daily and on manual dispatch. Only the deployment job has permission to publish.

In the combined reference site the default registry is also `data/projects/`. Commit one JSON file per project there. [The publishing workflow](.github/workflows/pages.yml) discovers the files, replays the scans, embeds the reports in `projects/` and verifies the deployed hashes. Existing authored evidence and TRUST.md declarations are separate. If a project also has authored evidence, its name, repository, tag and commit must agree in both places. Keep those pins in sync during intentional release upgrades.

A refresh checks that the selected tag still resolves to the registered commit. It reports the observed default branch and latest published release separately. A newer release never silently replaces the original pin. To upgrade a tag, run `projects add` in a separate registry with the desired tag, inspect its report and review the configuration diff before replacing the published file. A moved tag or failed replay stops publication. The previous site may remain online. Check the observation time and workflow status.

## Verify against an independent clone

Download [report.json](https://mfat.github.io/software-evidence/projects/tvhplayer/report.json) and use a trusted TVHplayer clone containing its release tag and the observed branch commit. Compare the project identity and paths with the [registration](data/projects/tvhplayer.json). Then run the following command from the evidence repository.

```sh
python3 -m portal projects verify --project tvhplayer --git ../tvhplayer --report report.json
```

A full replay checks the local tag and reproduces the files, source observations, call IDs and file changes at both exact commits. A single call can be checked with `--id` and the 64-character ID printed in the page link. It checks only that record at its own commit. The checkout can contain local edits. Neither verification fetches missing objects or imports application code.

For a completely offline site, use `projects add OWNER/REPO --tag TAG --git ../clone --registry offline`, then `projects build --registry offline --git ID=../clone --out offline-site`. Repeat `--git ID=PATH` for each registered project. The second revision is local HEAD. Release currency is unknown in this mode.

The directory's `catalog.json` gives the paths and SHA-256 hashes of each HTML page, report and agent request. The combined site's root catalog links to this nested catalog under `repositories`. Each verification command accepts `--expected` with an independently obtained report SHA-256 when using a single report. A matching checksum from the same site only detects inconsistencies. The standalone `projects check` command reconstructs every page and packet. Adding `--replay` also re-fetches the exact two commits and rescans them. That replay checks source content. The earlier metadata lookup checks the public tag and branch names.

## Use an agent of your choice

Download the project's agent.json and keep its matching report. Alternatively, export a packet for a selected release call with `--id`, or omit it to select a pending call automatically.

```sh
python3 -m portal projects request --report report.json --out request.json
python3 -m portal projects proposal --report report.json --request request.json \
  --response response.json --out proposal.json
```

Between the two commands, supply the original request and its printed SHA-256 to any agent and save its JSON reply as response.json. A packet includes a source link, an observation when available, and instructions to propose synthetic input, a prediction and a separate control. An empty queue needs no reply. Treat names and repository content as untrusted data. Review what you share with the provider. The checker validates the request hash, record, line range and reply format. It has no model credentials. Proposals stay local, unverified, unpublished and unexecuted.

## What the counts mean

- The generic inventory reads exact Git blobs without checking out the target. It recognizes Python `.py` files and C `.c` and `.h` files. It skips directories named test, tests, scripts, .venv, venv, node_modules and __pycache__. Other extensions are outside the inventory. A report with no readable supported files provides no coverage.
- The reader limits each file to 4 MiB and the selected input per revision to 12,000 files and 96 MiB. It records skipped entries and files with no calls. Network fetches can include other Git objects. Use a disposable machine with resource limits for unfamiliar large repositories.
- Detected calls include file, configuration, logging, process, network and other recognized operations. Source matches are a subset with a specific portable syntax observation. All other detected calls are unresolved. These totals cover more categories than the curated apps’ four-topic review queues. A new observation can explain one argument without settling the rest of the call.
- Names can refer to unrelated APIs. The scan can include inactive code and miss indirect calls and other languages. Changed files can contain unchanged calls. The source inventory establishes no runtime behavior, safety, vulnerability, executable provenance or whole-application coverage.
- Portable behavior tests require a separate adopted plan. Application-specific integration tests, automated model jobs and publisher declarations also remain separate. Registering a repository never runs code taken from it, makes claims on its owner's behalf or gives it credit for another project's tests.
