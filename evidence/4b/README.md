# Reproduce the pip and Redis publication

[Live trial reports](https://mfat.github.io/software-evidence/onboarding/) · [Live JSON catalog](https://mfat.github.io/software-evidence/onboarding/catalog.json) · [Dated evidence](../milestone-4b.json) · [Tested revision](https://github.com/mfat/software-evidence/tree/d1160a03bfa367b34fa5913c32ad401030d1a96a) · [Publication run](https://github.com/mfat/software-evidence/actions/runs/52541188623)

The evidence publisher ran this trial independently. Neither project participated or issued a declaration. The [registration files](../../data/onboarding/projects/) use the same tags, commits and source roots selected [before onboarding](../4a/selection.json). The separate site contains only those two projects. Its public records identify the evidence workflow as the publisher.

## What was checked

| Tagged source | Observation to inspect | What remains unknown |
| --- | --- | --- |
| [pip 26.3.1](https://mfat.github.io/software-evidence/onboarding/pip/index.html#3409c930b8c44de1ae81c4daeee9bf85b1c11ee20e35ae39e5eb546060b0ca83) | The [configuration editor call](https://github.com/pypa/pip/blob/b95c41a579e8dd1cbe06fd2ecd290599acd77d08/src/pip/_internal/commands/configuration.py#L269) explicitly supplies `shell=True` to `subprocess.check_call`. | Which editor or arguments a user supplies and what runs on their machine. No editor was launched. |
| [Redis 8.12.2](https://mfat.github.io/software-evidence/onboarding/redis/index.html#8588e5bb5c11977acf6f22d203b2d2cab180871caa8809c1538c659ff3a19723) | The [configuration loader](https://github.com/redis/redis/blob/048c952b2e2625af56ed152431a18556804a322d/src/config.c#L867) calls `fopen` with literal mode `"r"`, requesting read access under standard C semantics. | Whether this path executes, which file it names and whether the open succeeds. No C code was compiled or run. |

The portable rule recognizes the six literal modes `r`, `rb`, `w`, `wb`, `a` and `ab` with simple path arguments. It leaves expressions and unsupported modes unresolved. It cannot resolve macros or shadowed names. For Redis it explains 28 read, three write and three append requests. The [4A result](../milestone-4a.json) records the earlier scanner's zero matches. No project-specific rule was added.

The [separate pip answer](https://mfat.github.io/software-evidence/onboarding/pip/answer-e8ef15029618289b3ae4510df1d00c23ee13eb3a81c525cb305adfbd3c15a66c.html) concerns a different function. The [approved plan](../../data/onboarding/behavior/pip.json) exercises only [`_is_url` at lines 133–134](https://github.com/pypa/pip/blob/b95c41a579e8dd1cbe06fd2ecd290599acd77d08/src/pip/_internal/utils/pylock.py#L133-L134). It returned the Boolean `True` for `https://example.invalid` and `False` for `example.invalid`. This checks two strings in an isolated prefix test. It says nothing about the configuration editor, general URL validity, network access or installation behavior.

## Rebuild the exact dated site

Start in a trusted checkout containing this guide. Use Git and Python 3.12 on x86-64 Linux. Review the [reproduction script](reproduce.py) before running it. The two application clones need their release tags and recorded branch commits. They need no working trees, dependencies or installation steps.

```sh
set -eu
proof="$PWD/evidence"
stage=$(mktemp -d)
git clone --no-checkout https://github.com/mfat/software-evidence.git "$stage/generator"
git clone --no-checkout https://github.com/pypa/pip.git "$stage/pip"
git clone --no-checkout https://github.com/redis/redis.git "$stage/redis"
cd "$stage/generator"
git checkout --detach d1160a03bfa367b34fa5913c32ad401030d1a96a
python3 -B -S - "$proof/milestone-4b.json" ../pip ../redis ../site < "$proof/4b/reproduce.py"
```

The script uses the saved snapshot dates and branch commits, reads both versions from Git and rebuilds the standalone pages with the [original Python measurement](behavior.json). It checks every public file against the retained digests, then runs the public verifier for both whole reports and both [selected observations](../../data/onboarding/observations.json). The source-only command runs no target code. A changed tag, missing commit, different generator or differing bytes must stop the check. The metadata about which release GitHub reported at that time is historical.

For a fresh execution, inspect the plan and runner first. Use a disposable machine with Docker and an empty output location. In the same generator checkout, run the following command.

```sh
python3 -B -S - "$proof/milestone-4b.json" ../pip ../redis ../with-tests --behavior < "$proof/4b/reproduce.py"
```

This explicitly reruns the pip behavior report and its individual answer against the trusted plan. Both checks must reproduce the example and control. Keep the supplied registry and plan paths. Only the result file and Git clone paths are local choices.

## Check a new publication

Choose a [successful publication](https://github.com/mfat/software-evidence/actions/workflows/pages.yml) and check out its exact generator revision. Use the onboarding `manifest=` line from the build step **Replay trial sources, check both workers and retain the standalone manifest digest**. Save this value as `MANIFEST` separately from the site. The combined portal and recovery sites have different manifests.

Use new paths for the downloaded site and receipt. With the current CLI, carry the same independent digest through the download and the subsequent replay.

```sh
set -eu
python3 -B -S -m portal.deployed --base https://mfat.github.io/software-evidence/onboarding/ \
  --expected "$MANIFEST" --attempts 3 --keep ../live --out ../receipt.json
python3 -B -S -m portal projects check --site ../live --registry data/onboarding/projects \
  --expected "$MANIFEST" --replay
```

Look for `manifest_pin`, `site` and `git` all equal to `match`. To replay without fetching from GitHub again, append `--git pip=../pip --git redis=../redis` to the second command. Both clones must contain the registered tags and the branch commits named in this publication. The source replay runs no target code.

### Replay one release observation per project

From that same run's [read-only replay job](../../tools/replay_onboarding.py), save the two `REPLAY` lines. Set `PIP_SHA` and `REDIS_SHA` to the respective `report_sha256` values. Set `PUBLICATION` to `mfat/software-evidence@RUN.ATTEMPT` using the recorded run and attempt. Use the local clones from above. The command takes each call ID from the [reviewed selections](../../data/onboarding/observations.json).

```sh
set -eu
verify_observation() {
  project=$1
  digest=$2
  call_id=$(python3 -B -S -c 'import json, sys; print(json.load(sys.stdin)[sys.argv[1]])' \
    "$project" < data/onboarding/observations.json)
  python3 -B -S -m portal projects verify --registry data/onboarding/projects \
    --project "$project" --git "../$project" --report "../live/$project/report.json" \
    --id "$call_id" --expected "$digest" --publication "$PUBLICATION"
}
verify_observation pip "$PIP_SHA"
verify_observation redis "$REDIS_SHA"
```

Check for `revision` equal to `release`, `publication_check` and `verification.source_replay` equal to `match`, and `runtime` equal to `not_run`. The separate hosted behavior replay checks the pip example and control. Redis has no behavior plan.

### Recheck on 29 December 2026

[Build 52559365227](https://github.com/mfat/software-evidence/actions/runs/52559365227/job/162623072439) · [Fresh reader](https://github.com/mfat/software-evidence/actions/runs/52559365227/job/162626229340) · [Generator ff504d0](https://github.com/mfat/software-evidence/tree/ff504d069578d5f88ce4a421d6db17ec1419fbd1)

The build and the reader independently recorded the onboarding manifest digest `ea06ab7b80ae38743d81e2ad5f6b3fb066080637076fab491d7529b5da22b592`. Both complete reports reproduced. Both selected observations had the same release commit, call ID and call digest as the [original 4B checkpoint](../milestone-4b.json). The pip example and control both passed. The source scans ran no application code.

Each refresh changes the publication identity and timestamps. A saved digest applies only to its own publication. Use the dated procedure above to reconstruct the original 4B site after a refresh.
