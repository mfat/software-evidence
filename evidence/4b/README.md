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

Each refresh has a new timestamp and workflow identity. Choose the specific [publication run](https://github.com/mfat/software-evidence/actions/workflows/pages.yml) and check out its exact generator revision. Retain the `manifest=` value from the build job before using the public site. A digest copied from the same download cannot establish independent agreement.

```sh
python3 -B -S -m portal.deployed --base https://mfat.github.io/software-evidence/onboarding/ \
  --expected "$MANIFEST" --attempts 3 --keep ../live --out ../receipt.json
python3 -B -S -m portal projects check --site ../live --registry data/onboarding/projects --replay
```

Use new paths for the retained site and receipt. The second command fetches the selected Git commits and repeats the source scans. The [read-only verification job](../../tools/replay_onboarding.py) additionally checks the run and attempt, replays each individual observation, and explicitly reruns the Python pair and answer. A digest from an earlier deployment should fail against a refreshed site. Use the dated procedure above to reproduce the earlier bytes.
