# Publish on GitHub Pages

The initial deployment uses the default branch and the **/docs** directory. Only files in that directory are served by Pages. The source repository is public. Check [the site](https://mfat.github.io/software-evidence/) after the first build finishes.

## Update the published version

Run from a local checkout. The first command checks the pinned source excerpts against GitHub and updates the local observation date. Skip it for an offline rebuild.

```sh
python3 -m portal refresh
python3 -m portal build --out docs --no-trust
python3 -m portal verify --site docs
git status --short
git diff -- data
```

After reviewing the changes, commit the data and generated pages together and push to the default branch. GitHub Pages rebuilds from the published directory. The site does not update automatically when either app changes. Replace `--no-trust` with `--profiles data/publishers.json` only once the information described in [TRUST-SUPPORT.md](TRUST-SUPPORT.md) is ready.

## Optional migration to a custom Actions workflow

The following instructions apply only if you switch from branch publishing to the optional workflow.

[The example workflow](examples/pages.yml) is inactive. It assumes a separate GitHub.com repository with `portal/` and `data/` at its root. One site serves SSH Pilot and Flickterm. Neither app repository needs a workflow, token or code change.

## Before publishing

1. Keep `public/` out of version control. The build requires that path to be absent when the runner checks out the repository. Review the public content of [records.json](data/records.json), including source references and disclosure history.
2. Try the commands below from the repository root. The first contacts GitHub anonymously and updates the local snapshot. Inspect both generated reports and their downloads before publishing.

```sh
python3 -m portal refresh
python3 -m portal build --out public --no-trust
python3 -m portal verify --site public
python3 -m http.server 8000 --bind 127.0.0.1 --directory public
```

Open [the local preview](http://127.0.0.1:8000/). Press Ctrl+C to stop it. For an offline preview, omit the refresh and check the observation dates.

## Enable manual publication

1. In the evidence repository, open **Settings → Pages**. Choose **GitHub Actions** as the source. Treat the output as public.
2. Protect the default branch and restrict the `github-pages` deployment environment to that branch in **Settings → Environments**. This enforces the branch restriction outside the workflow file. Limit who can change the generator, records and workflow.
3. Copy `examples/pages.yml` to `.github/workflows/pages.yml` and commit it on the default branch. No pull request event triggers publication.
4. Under **Actions → Publish software evidence → Run workflow**, select the default branch. The build reads the selected evidence revision, checks every pinned excerpt against GitHub, refreshes metadata, generates the site and checks it. Only `public/` is uploaded. A separate job with Pages and identity-token permissions publishes the artifact. It runs no repository scripts.
5. Open the deployment URL in the run summary. Check both project pages, one source link and a downloaded record. Record the workflow run URL alongside the evidence revision when sharing a publication.

No personal access token is required. The runner discards the refreshed checkout. The workflow never commits the snapshot back to Git. Keep a copy of the generated files if an exact historical record matters. Rebuilding the same evidence revision later can yield newer observations.

## Refresh automatically, if desired

To check both app repositories daily, replace only the workflow's `on` block with the following. The example requests a run at 04:23 UTC each day and retains manual publication.

```yaml
on:
  workflow_dispatch:
  schedule:
    - cron: '23 4 * * *'
```

Changes to the apps become visible after a successful refresh and publication. Scheduled runs can be delayed or disabled for inactivity. Monitor the observation dates and workflow results. A moved tag, mismatched excerpt or release file, truncated Git tree, failed core request or failed site check stops publication. The previous site can remain online with its earlier dates. Missing advisory data means unknown. Retry a rate-limited run later.

Refreshing does not promote a new release, rewrite an explanation or establish that a fix works. To cover a new release, update the pinned commit, tag, date, source references and supporting records together. Confirm the evidence still supports each statement.

## Include TRUST.md only with a real publisher profile

The example deliberately uses `--no-trust`. To publish declarations, follow [TRUST-SUPPORT.md](TRUST-SUPPORT.md) for both publisher profiles and the reference validator dependencies. Use the final Pages URL, including the repository prefix, for each base URL. Install the dependencies in the build job and run both replacement commands with the same Python environment.

```sh
python3 -m portal build --profiles data/publishers.json --out public
python3 -m portal verify --site public --trust
```

Replace only the build and verification commands. Keep the refresh, upload and deploy steps. Never publish placeholder profiles. A successful site check concerns the generated evidence files. It does not authenticate a publisher or audit either application.

## GitHub references

- [Configure the publishing source](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
- [Custom Pages workflows and deployment permissions](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)
- [Manual and scheduled workflow events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
- Review pinned actions against the upstream releases for [checkout](https://github.com/actions/checkout/releases), [upload-pages-artifact](https://github.com/actions/upload-pages-artifact/releases) and [deploy-pages](https://github.com/actions/deploy-pages/releases) when updating the workflow.
