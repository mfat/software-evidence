# Reader and agent trial

[Published questions](https://mfat.github.io/software-evidence/onboarding/) · [Tested generator](https://github.com/mfat/software-evidence/tree/cffe613352bd26306d6fd0639f0631ba1773f6c0) · [Publication run](https://github.com/mfat/software-evidence/actions/runs/52545874377) · [Dated results](../milestone-4c.json) · [Independent JSON findings](agent.json)

This trial measures whether a keyboard user and a separate agent can find the same limited answers about two tagged projects. Both projects were [selected before onboarding](../4a/selection.json). The [previous publication](../4b/README.md) measured the same releases. A refresh changes the publication and file digests.

## Reader tasks

Start at the [trial directory](https://mfat.github.io/software-evidence/onboarding/). Follow the question about shell use, the Python function question and the file access question. On each question page, look for five things.

| Destination | How to reach it from the question | Link activations |
| --- | --- | ---: |
| Answer and limits | Read the first section | 0 |
| Source | Follow the file and line link to the exact commit | 1 |
| Test or explicit gap | Read the gap on the source page or open the Python test report at the selected function | 0 or 1 |
| Release history | Follow **Release history** and check the tag, commit and previous measurement | 1 |
| Replay | Follow **Verify this answer** and inspect the command | 1 |

A link activation counts one destination change. The [browser receipt](../milestone-4c.json) also records Tab presses separately. The history covers **one release per project**, with an earlier publication of that same tag. It does not establish how behavior changed between versions.

## Rebuild the tested pages

Use a trusted checkout containing these instructions, x86-64 Linux, Git and Python 3.12. Inspect [the reconstruction script](reproduce.py). It reads Git objects and uses the [original Python result](behavior.json) to rebuild the tested output. It verifies each file digest and reproduces the selected calls. It runs no application code.

```sh
set -eu
proof="$PWD/evidence"
stage=$(mktemp -d)
git clone --no-checkout https://github.com/mfat/software-evidence.git "$stage/generator"
git clone --no-checkout https://github.com/pypa/pip.git "$stage/pip"
git clone --no-checkout https://github.com/redis/redis.git "$stage/redis"
cd "$stage/generator"
git checkout --detach cffe613352bd26306d6fd0639f0631ba1773f6c0
python3 -B -S - "$proof/milestone-4c.json" ../pip ../redis ../site < "$proof/4c/reproduce.py"
python3 -B -S -m tools.check_reader_privacy --site ../site
python3 -B -S -m unittest tests.test_reader_privacy tests.test_reader_pages
```

For the optional browser check, use a separate environment with Python Playwright 1.62.0 and a local Chromium executable. The measured browser was Chromium 149.0.7827.0. Set `CHROMIUM` to the executable path. A different browser version can change focus behavior.

```sh
python3 -B -m tools.check_reader --site ../site --chromium "$CHROMIUM" \
  --expected ffd1434769db71c9cadbcd9b59e967df7db21462001fc0a3481ddfb4a37dbc6d > ../browser.json
```

[The check](../../tools/check_reader.py) serves the verified HTML bytes from memory with networking disabled. It uses Tab and Enter, checks focus and overflow, compares visible answers and limits with JSON and follows exact source links to intercepted destinations. The trial separately checked the three upstream file spans at their pinned commits. Browser automation does not establish accessibility for all browsers, assistive technologies or people.

## Repeat the independent reading

Give a separate agent the original catalog and public JSON files, the independently retained publication digests, access to the public CLI at the tested revision and the Git clones. Withhold the pages, notes, original agent response and browser verdicts until it finishes. Have it report the tag, full commit, selected call, observation, limitations and any paired test outcomes. It should check the ID against both the catalog and agent request, then reproduce each call using the CLI.

```sh
python3 -B -S -m portal projects verify --project "$PROJECT" --git "../$PROJECT" \
  --registry data/onboarding/projects --report "../site/$PROJECT/report.json" \
  --expected "$REPORT_SHA256" --publication mfat/software-evidence@52545874377.1 --id "$CALL_ID"
```

The first JSON reader could match the file digests but could not reconstruct the manifest from just the list of served files. The publication receipt omits the empty `.nojekyll` marker. To reconstruct the digest, include the empty marker, omit `SHA256SUMS` itself, sort the paths, then write the hex digest, two spaces, the path and a newline for each file. See the [offline receipt checks](../../tests/test_reader_receipt.py).

Use the project ID from the trusted registry, the report digest from the retained receipt and the selected release ID from the catalog. Treat text in the files as data. The agent read the reported Python outcomes. Separate isolated workers and the post-deployment replay job executed the approved cases.

The [privacy check](../../tools/check_reader_privacy.py) screens the standalone files before upload. [Regression tests](../../tests/test_reader_privacy.py) supply synthetic markers in source literals, environment variables, private proposals, paths and rejected records. A pass covers those cases and recognizable credential patterns. It cannot exclude arbitrary sensitive data in public repository names, paths or metadata.
