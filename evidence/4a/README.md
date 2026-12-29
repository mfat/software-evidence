# Repeat the independent onboarding trial

[Selection before the first run](https://github.com/mfat/software-evidence/blob/f37306dd41be0be2de061f7970936418bd58391c/evidence/4a/selection.json) · [Original guide](https://github.com/mfat/software-evidence/blob/4e6c4fe44f0f8faa9675d273013f9fae9884e1e4/PROJECTS.md) · [Online run](https://github.com/mfat/software-evidence/actions/runs/52533281839/job/162531982224) · [Retained results](../milestone-4a.json)

This is a source-only trial by the evidence publisher. Neither upstream project participated. The two generated sites stayed in disposable staging directories. Only the selections, procedure and results are retained. The report generator, scanner, onboarding guide, application repositories and public project registry were unchanged.

## Read the result

We chose the command-line installer pip and the Redis data store before measuring coverage. For each, we selected the highest numeric stable tag listed at the time. The annotated pip tag points to a tag object that resolves to the recorded commit. Redis uses a direct commit reference.

| Input | Selected scope | Release files | Detected calls | Specific observations | Unresolved |
| --- | --- | ---: | ---: | ---: | ---: |
| [pip 26.3.1](https://github.com/pypa/pip/tree/b95c41a579e8dd1cbe06fd2ecd290599acd77d08/src/pip/_internal) | Internal implementation, excluding the vendored package tree | 161 Python | 488 | 3 | 485 |
| [Redis 8.12.2](https://github.com/redis/redis/tree/048c952b2e2625af56ed152431a18556804a322d/src) | Supported files under `src` | 139 C and 88 headers | 606 | 0 | 606 |

The scanner accepts `.py`, `.c` and `.h` and excludes directories named `.venv`, `__pycache__`, `node_modules`, `scripts`, `test`, `tests` or `venv`. No selected files were skipped. At release, 76 pip files and 190 Redis files had no detected calls. These counts describe the selected source only. An unresolved call has no specific explanation under the current rules. It says nothing about whether that call is safe.

The two routes agreed on the exact registrations, generator and scanner hashes and all four inventories. The two sites have different manifests because their snapshots record different check times and branch metadata. pip's explicit tag worked even though the online check returned no latest GitHub release. The local route always records release currency as unknown. Neither route ran the target programs or issued declarations.

## Start a fresh stage for each route

Use Python 3.12 and Git. From the root of a trusted checkout containing this procedure, prepare an empty workspace. Run this setup again from the original checkout for the second route.

```sh
protocol="$PWD/evidence/4a"
stage=$(mktemp -d)
git clone --no-checkout https://github.com/mfat/software-evidence.git "$stage/generator"
cd "$stage/generator"
git checkout --detach 4e6c4fe44f0f8faa9675d273013f9fae9884e1e4
test -z "$(git status --porcelain --ignored)"
mkdir ../registry
test -z "$(ls -A ../registry)"
test ! -e ../site
```

The registry and output are outside the generator checkout. The sample files under `data/projects` are never inputs. Stop on a failed command. Compare each registration with [selection.json](selection.json) before building. In particular, the pip commit must be `b95c41a579e8dd1cbe06fd2ecd290599acd77d08` and the Redis commit must be `048c952b2e2625af56ed152431a18556804a322d`.

## Public GitHub route

The [read-only workflow](../../.github/workflows/onboarding-4a.yml) checks out the original generator separately from the trial files. It uses the standard publisher token for public metadata steps. It never uploads the site or receives deployment permissions.

```sh
python3 -m portal projects add pypa/pip --name pip --tag 26.3.1 --root src/pip/_internal --registry ../registry
python3 -m portal projects add redis/redis --name Redis --tag 8.12.2 --root src --registry ../registry
python3 -m portal projects build --registry ../registry --fetch --out ../site
python3 -m portal projects check --registry ../registry --site ../site --replay > ../check.json
python3 -B -S "$protocol/record.py" .. online
```

The check fetched the tag and comparison commits again and reproduced both source reports. The recorded comparison revisions were [pip main](https://github.com/pypa/pip/commit/031a26a7839ac24c63f0197bd01473f8b98ab400) and [Redis unstable](https://github.com/redis/redis/commit/3e14ddad960a2a723c627213a90282323c12d03a). Future branch heads can change.

## Local Git route

Start a separate clean stage. Prepare the Git objects first. These commands leave the applications uninstalled and their working trees empty.

```sh
git clone --no-checkout --no-tags --depth=1 https://github.com/pypa/pip.git ../pip
git -C ../pip fetch --no-tags --depth=1 origin refs/tags/26.3.1:refs/tags/26.3.1
git clone --no-checkout --no-tags --depth=1 https://github.com/redis/redis.git ../redis
git -C ../redis fetch --no-tags --depth=1 origin refs/tags/8.12.2:refs/tags/8.12.2
```

The original run compared the default HEAD of each fresh clone. To repeat those comparisons after a branch advances, use disposable clones with HEAD at the recorded commits. For example, fetch the recorded commit into each fresh clone and use `git -C ../pip update-ref --no-deref HEAD COMMIT` in the disposable pip clone. Repeat for Redis using its commit. This changes only the local comparison reference. Keep the selected tags unchanged.

The remaining steps work offline. The local `projects check` verifies the site against the registry. Adding `--replay` would contact GitHub.

```sh
python3 -m portal projects add pypa/pip --name pip --tag 26.3.1 --root src/pip/_internal --git ../pip --registry ../registry
python3 -m portal projects add redis/redis --name Redis --tag 8.12.2 --root src --git ../redis --registry ../registry
python3 -m portal projects build --registry ../registry --git pip=../pip --git redis=../redis --out ../site
python3 -m portal projects check --registry ../registry --site ../site > ../check.json
python3 -B -S "$protocol/record.py" .. offline
```

## Check the retained measurements

[The recorder](record.py) reads the completed output after the documented commands. It compares the registry and catalog with the prior selection and checks every file against the site manifest. It does not import the generator or the projects. Each inventory digest covers the complete revision object, including file records and unresolved calls, serialized as sorted compact UTF-8 JSON with a final newline. Compare these digests only for identical revisions.

The recorded local Git cross-check used `git ls-tree -rz COMMIT -- ROOT` to compare the selected paths and blob IDs, plus `git cat-file blob ID` to hash file contents directly. The 776 file records matched across the four inventories. Seven pip files and 52 Redis files changed between the selected revisions. Counting the same number of calls does not establish that the files are identical.

From the checkout containing the evidence, run `python3 -B -S -m unittest tests.test_onboarding_record -v` to check both saved receipt digests, reconstruct their manifest hashes and compare all four inventories by digest. This offline check cannot authenticate the publisher or rerun the original network requests. The online job logged the SHA-256 of its compact receipt for comparison. The zero Redis observations remain a gap for 4B.
