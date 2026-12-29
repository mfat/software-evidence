# Check a publication and recover a known-good copy

[Public rehearsal](https://mfat.github.io/software-evidence/recovery/) · [Drill JSON](https://mfat.github.io/software-evidence/recovery/report.json) · [Standalone restore workflow](examples/restore-pages.yml)

## What a reader can tell

The report directory and each source report show the UTC time of the last successful source check. A static copy cannot see a later failure or a new release. It therefore says **Current freshness unknown** and links to the publisher’s runs when available. Agents can read `projects[ID].snapshot.checked_at` and `projects[ID].current_freshness` in the repository catalog. A successful download has a separate timestamp in the deployment receipt. Restoring files preserves the original observation dates.

## Keep a usable backup

Use either the [source-only](examples/repository-pages.yml) or [behavior](examples/behavior-pages.yml) workflow in your generator fork. Replace the combined publisher there. Keep one regular Pages publisher. For manual recovery also install [restore-pages.yml](examples/restore-pages.yml) under `.github/workflows/`. These three examples serialize deployments to the default branch with the same concurrency group.

1. The build checks the site and prints `manifest=…` before upload. Save that SHA-256 of `SHA256SUMS` alongside the repository, run ID, attempt and generator revision outside the site. A copy of the hash served by the same site cannot independently establish that it is unchanged.
2. After Pages deploys, a separate read-only job downloads the manifest, checks the saved digest, and downloads every listed public file. It rejects redirects, invalid paths and mismatches. One entire pass must match. Each retry starts from scratch. The only local-only entry is the empty `.nojekyll` build marker.
3. Only a successful check produces the Actions backup `verified-site-ATTEMPT`. It contains `site/` and `receipt.json`. Save the receipt digest from the verification log separately if you need to establish the exact check time and URL. The manifest digest binds the site bytes alone.
4. The workflow requests 30 days of retention. Keep independent copies before expiry, especially before a release. Losing every copy cannot be repaired from a hash. The ordinary Pages upload precedes the live check and may contain an unconfirmed candidate.

A provider failure, moved release tag or disagreement between the two behavior runs stops the candidate before deployment. A failed **post-deployment** check can leave a bad site live. Check the failing path and the run before restoring. A temporary outage is also a failed check. A rerun can publish a different snapshot. Choose **Re-run all jobs** so both worker receipts and all backups belong to the same attempt.

## Restore the standalone site

Choose an earlier successful run from your default branch with a verified artifact. In **Actions → Restore a verified repository site → Run workflow**, select the default branch and supply that run ID, attempt number and the independently saved 64-character manifest digest. The workflow downloads that exact artifact, checks the receipt, file list and hashes, then deploys the recovered files without running the application or rebuilding evidence. It repeats the full public download against the recovered digest. Confirm the new job succeeded and that the digest still matches the original. Fix the cause before the next scheduled publication.

For an offline rehearsal, extract the backup into a fresh `retained/` directory in a trusted checkout. Keep hidden files. Set `PIN` to the digest from the earlier build and `URL` to the direct HTTPS site directory. Use new output paths.

```sh
python3 -B -S -m portal.recovery --artifact retained --expected "$PIN" --out restored
(cd restored && sha256sum --strict --check SHA256SUMS)
```

To check what is currently served and save another copy, run the following from the checkout.

```sh
mkdir checked
python3 -B -S -m portal.deployed --base "$URL" --expected "$PIN" \
  --out checked/receipt.json --keep checked/site
```

An unchanged file list says nothing about additional unlisted URLs, the safety of the application, or the correctness of the publisher’s original claims. A failed check exits unsuccessfully. Use direct HTTPS without redirects. Local rehearsals allow HTTP only on 127.0.0.1. A complete check accepts at most 10,000 entries, a 4 MiB manifest, 128 MiB per file and 1 GiB of listed data.

## Reproduce the failure tests

```sh
python3 -B -S -m unittest tests.test_recovery_failures tests.test_deployed \
  tests.test_recovery tests.test_recovery_drill tests.test_recovery_page -v
```

Given two standalone directories for the same registered releases and generator, one without tests and one with measured behavior, run the drill locally.

```sh
python3 -B -S -m tools.recovery_drill --source source-site \
  --behavior behavior-site --out recovery.json
```

The drill keeps exact copies served over private loopback HTTP. It simulates a branch lookup outage, moves a disposable Git tag to a different commit with identical files and supplies two individually valid but conflicting worker results. Each check first accepts its valid input. The drill checks that the original sites still match, changes each test copy’s home page, requires the precise download mismatch and restores from the earlier verified bytes. It checks all hashes again at the same URLs. The time of the failed check and the hashes before, during and after recovery are visible on the drill page.

## Scope of the public demonstration

The [combined publisher](.github/workflows/pages.yml) mounts both good sites under [source](https://mfat.github.io/software-evidence/recovery/source/) and [behavior](https://mfat.github.io/software-evidence/recovery/behavior/). The latter also includes the registered source paths. Each gets its own pre-upload digest and real HTTPS check. A fresh job downloads both verified Actions artifacts and restores them against those digests. The job names the backups `verified-source-ATTEMPT` and `verified-behavior-ATTEMPT`. Each is a standalone report site. Neither contains the rest of the combined portal. Keep the standalone restore workflow out of the combined portal to avoid replacing its root. The controlled failure stays off the public site.
