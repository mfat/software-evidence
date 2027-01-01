# Product trial · 1 January 2027

**Decision · Keep experimental.** The pieces of the intended product now exist and ran end to end on four repositories in three languages. Quote checking held under every test. Meaning still depends on who reviews it, and no person has timed a review. The owner chose to [publish the four reviews and two comparisons](https://mfat.github.io/software-evidence/reviews/) on 1 January 2027, labelled as AI readings without human review. Do not announce them as assessments.

[Use the CLI](QA.md) · [Pins and readings](data/qa/product/pins.json) · [Earlier single-reader trial](QA-TRIAL.md) · [20-repository benchmark](QA-BENCHMARK.md)

## What was added

1. **Summary.** The page opens with the reader's statements, what was searched without a hit and what stayed open. It states how many readable files the reader quoted.
2. **Plain branch wording.** A cited branch that does not end in a return or raise says so and links the next statement.
3. **Ranked extra matches.** Uncited hits in files that look like the project's own code come before documentation, tests and bundled code.
4. **Second reader.** `qa build --second` sets another reader's statements beside the first on the same lines and marks claims only one reader made.
5. **Separate reviews.** `qa signoff` writes a review to fill in. `--review` repeats per reviewer, labelled human or model. The most severe verdict decides a claim's state.
6. **Release comparison.** `qa diff` tests every quoted line against the other commit and lists calls the static scan found in one commit only.
7. **Short JSON.** `brief.json` carries every statement with line references and review state, without source text.

## Repositories

One reader, Claude Fable 5.2, answered all 15 standard questions for each pin. Its helper copied the quoted lines from the pinned commit. An existing Codex reading of datasette-publish-fly 1.4 served as the first reader there. It is stored with the others for the published page.

| Repository | Pin | Language | Readable files | Files quoted | Claims | Citations | Words in the summary | Words on the page |
|---|---|---|---:|---:|---:|---:|---:|---:|
| simonw/datasette-publish-fly | 1.4 | Python | 13 | 8 | 32 | 89 | 824 | 6,654 |
| tj/n | v12.0.0 | Bash | 45 | 4 | 45 | 66 | 800 | 4,416 |
| rakyll/hey | v0.1.5 | Go | 17 | 5 | 19 | 29 | 377 | 3,202 |
| mfat/sshpilot | v6.6.10 | Python | 4,192 | 26 | 56 | 64 | 1,131 | 7,183 |

The datasette-publish-fly row describes the page with the Codex reading first and the Claude reading second. The Claude reading of that release has 32 claims and 40 citations. Checking took under a second for the three small trees and about 15 seconds for SSH Pilot. Its release comparison took about 30 seconds.

## Findings

**Quotes.** Every tool-copied quote matched, which measures nothing about unaided quoting. Nine quotes typed by hand gave seven matches. The two deliberate faults, one line off and one invented line, were withheld. Changing one character or shifting one line in each of 224 citations on the three small trees produced 448 altered replies. The checker withheld the affected claim in all 448.

**Meaning.** Claude judged each of Codex's 32 datasette-publish-fly claims against its quoted lines and found all 32 supported. One needed a qualification. The claim that `--show-files` prints three files is true and leaves out that the branch then deploys. The second reader stated this on the same lines, and the branch wording shows it. A re-read of the reader's own 152 claims against their quotes led to 17 corrections. Twelve said more than the quoted lines showed, for example "every request" from one function or "later run as a program" from lines that only write a file. Five needed one more citation. All passed the quote check before correction. No person judged any claim.

**Two readers.** On datasette-publish-fly 24 Codex claims shared lines with a Claude claim, 8 were quoted by Codex alone and 2 by Claude alone. No question had a different status. The second reader had seen the first reply while building the tool, so this pair is not independent.

**Releases.** For datasette-publish-fly 1.3.1 to 1.4 with one reader, 7 questions had changed quoted lines and 8 were unchanged. The changed lines include `force_https = true`, `flyctl status` replacing `flyctl apps list`, and `pyproject.toml` replacing `setup.py`. Pure refactoring inside a quoted range also counts, such as `open()` becoming `pathlib`. With different readers for the two releases, 8 questions showed changed source and 4 only a different reading. For SSH Pilot v6.6.10 to v6.6.11 the only changed quoted line was the version number. The static scan found new calls that neither reading quoted.

| Question | New calls | Quoted | Removed |
|---|---:|---:|---:|
| Files | 89 | 0 | 13 |
| Network | 34 | 0 | 0 |
| Processes | 25 | 0 | 1 |
| Dynamic code | 3 | 0 | 0 |
| Secrets store | 1 | 0 | 0 |
| Personal data | 1 | 0 | 1 |

Many of these are in tests and scripts. The page lists the project's own code first.

**Large tree.** The SSH Pilot reading is a sample found by search in about 317,000 lines of Python. It quoted 26 of 4,192 readable files. The scan found 474 process calls outside the quoted lines, 108 of them in files that look like the project's own code, and 320 network calls, 66 in own code. The page says so under each affected question. The tool cannot judge how deep a reading went.

**Languages.** Bash and Go have no adapter. Those pages have literal searches only, with no static calls, no branch wording and no call comparison between releases.

**Extra matches.** On the three small trees most matches outside citations were in documentation, changelogs, licence headers and tests. None revealed a behavior the reading missed. On tj/n the README describes piping the script from the network into bash, which the reading noted only as a limit.

## Reading the pages

A model read the rendered pages at phone width. This is no substitute for a person.

- The summary ran 377 to 1,131 words before the wording was simplified. The whole page runs 3,202 to 7,183 words plus excerpts.
- Three defects were found and fixed: the release command in the header was white on a light box, the summary sat below the match list, and the comparison page put a one-line version change above 34 new network calls.
- The offline layout check passed at 360 and 1,280 pixels for all four pages. The privacy heuristic flagged the SSH Pilot page because a quoted source line contains the address pattern `/users/…/keys`. Inspect such warnings, as before.
- A first reader found the wording aimed at developers. The pages now use plain words: the summary names the reader, says a tool confirmed the quotes and says whether a reviewer checked the statements.
- Pages stay long. A person will read the summary and open few cards. Whether that is enough is the open question.

## Reading the JSON

A script read only `brief.json`, then replayed `qa check` from the original inputs.

- The replay reproduced the response digest, commit and counts for all four reviews.
- `brief.json` is 9 to 26 KB against 34 to 92 KB for the full report.
- From the brief alone it listed the hosts named under network, the questions answered "not found", the questions with uncited calls in own code and how many statements nobody reviewed. That last figure was 0 of 32 for datasette-publish-fly and all statements for the other three.

## Limits

- No human timing or human judgment exists for any of these pages.
- Reader and reviewer are the same model except on datasette-publish-fly.
- A reviewer name is self-reported. Nothing signs a review.
- The release comparison sees quoted lines and recognized calls only.
- Four repositories cannot estimate recall. Use the [benchmark](QA-BENCHMARK.md) for that question.
- The published section carries no human judgment. Only the datasette-publish-fly review has a named reviewer, and that reviewer is a model.

## Replay

Clone each repository without a working tree and export with the tag from [pins.json](data/qa/product/pins.json). The request digest must equal the recorded one.

```sh
export PYTHONPATH="$PWD"
work=$(mktemp -d) && cd "$work"
git clone --no-checkout https://github.com/tj/n.git target
python3 -m portal qa export tj/n --git target --tag v12.0.0
python3 -m portal qa build "$OLDPWD/data/qa/product/n-v12.0.0.json" --git target --out review
```

For a comparison, export both tags into separate request files and pass both readings to `qa diff` as described in [the guide](QA.md#compare-two-releases). Run `python3 -m unittest tests.test_qa` for the controls.
