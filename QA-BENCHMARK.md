# Complete source investigations · 1 January 2027

**Keep the review workflow experimental.** Two Codex readers completed every assignment across 20 previously unseen repositories. They both described 27 of 40 reference behaviors after the shared review, up from 21 during independent discovery. Together they described 32, up from 31. The queue isolated five relevance disputes. On inspection none demonstrated contradictory runtime claims. The largest remaining risk is a behavior neither reader finds.

[Operator guide](QA-ASSIGNMENTS.md) · [Frozen method](data/qa/assignments/PROTOCOL.md) · [Pins](data/qa/assignments/pins.json) · [Machine results](data/qa/assignments/results.json) · [First trial](QA-TRIAL.md)

## What changed

1. Inventory the pinned tree before asking readers to classify evidence. Preserve scope, skipped files and parser status.
2. Keep precise call identities. Merge same-topic hits on the same line and group related sites without dropping members. A broad call category no longer implies several unrelated questions.
3. Require both readers to address every question and group, with explicit exceptions for individual members.
4. Separate disputes from gaps and additional evidence in a script-free report. The original claim checker also separates uncertainty from search results and retains extra matches alongside cited claims.
5. Collect independent discoveries before showing either reader the inventory. Preserve both submissions.
6. Compare stable site dispositions, overlapping source ranges and independently selected behavior facts separately.
7. Replay a fresh trial with preselected pins, source assessments and complete reader assignments.

## How much did they find?

| Reading stage | A | B | Both | Either | Neither |
|---|---:|---:|---:|---:|---:|
| Independent | 25 | 27 | 21 | 31 | 9 |
| Including the assignment | 29 | 30 | 27 | 32 | 8 |
| Final share of 40 | 72.5% | 75% | 67.5% | 80% | 20% |

Agreement on recovered facts, measured as the intersection divided by the union, rose from 21/31 (67.7%) to 27/32 (84.4%). Additional reading time and the shared candidate list both changed. This comparison cannot isolate the effect of grouping. The inventory intersected only 25 reference ranges. Seven of the eight joint misses had no site in their reference range. A shared worksheet mainly helped the readers find facts the other one had already found.

For example, both readers recovered destination directory synchronization during the second pass in python-atomicwrites. In tempfile, A focused on temporary file cleanup and spooling while B investigated Unix file creation and persistence. Neither described the two selected directory cleanup rules. In clipboardy both found Linux fallback behavior, but the general clipboard summary missed the specific paste argument handoff even though the group touched the relevant lines.

The independent pass produced 68 and 64 claims. There were 43 same-topic, overlapping source pairs. A had 29 findings outside all inventoried lines and B had 23. These are counts of statements, which can overlap. They do not measure unique new behaviors. On the final questions both readers supplied references for 174 of the 186 questions where either supplied references. A shared question need not mean a shared answer.

## Workload and disagreement

| Measure | A | B |
|---|---:|---:|
| Groups, including auxiliary material | 301 | 301 |
| Member dispositions, including inherited decisions | 2,081 | 2,081 |
| Individual exceptions | 91 | 65 |
| Cited / searched / explicitly open | 183 / 203 / 34 | 177 / 210 / 33 |
| All question decisions | 420 | 420 |
| Earlier flag rule, estimated question count | 149 | 147 |

All 40 submissions replayed. A group answer applies to each member unless overridden. The checker can enforce accounting but cannot verify depth of investigation. In particular, 413 literal searches count toward completion without establishing any absence.

The earlier flag estimate reuses these same submissions, treating group member starts and independent ranges as citations, restoring the former broad call mappings, and flagging open questions, uncovered hits and searches with hits or skipped files. It approximates the previous question-level workload. The new queue counts paired groups. A percentage reduction between these different units would be misleading. The [first trial](QA-TRIAL.md) also used different projects and left most questions unsure.

- **5 disputed groups, 5 members.** All were text candidates. In color, the readers treated a documentation hyperlink differently. In termcolor and xdg the word “except” described prose comparisons or platforms. In inih both recognized a read-only open, but one marked it duplicate and the other irrelevant to writing. In tmpdir a packaging filter mentioned the features directory. None established a disagreement about execution. Factual conflicts can still hide behind identical labels.
- **69 gap entries.** These include 67 reader-specific open questions and two repository summaries for five skipped files. No site received an unresolved label. The file adapter counts below still matter.
- **159 additional leads.** There were 54 groups with other classification differences, 52 discoveries outside the inventory, 41 touching another topic only and 12 positive searches. A small main queue still leaves substantial investigation work.

## Inventory and audit

Of 416 tracked entries, 411 were readable and five skipped. Parsers handled 81 files with zero failures. The other 330 readable files, including documentation, had no adapter. Eight projects had zero parsed files. The assignment preserved all 107 parser calls with zero additions or losses relative to the same scan. Of these, 26 were first-party candidates and 81 auxiliary. Of 1,974 text candidates, 417 were first-party candidates and 1,557 auxiliary. No site was scoped as a bundled dependency by the path heuristic. Reader classification of dependency evidence can differ from path scope.

Both readers gave the same disposition to 107/107 calls and 1,815/1,974 text candidates (91.9%). No jointly unresolved sites inflated these counts. Only eight projects yielded calls and a single repository supplied 73 of them. The 107 include 26 explained, 79 auxiliary and two irrelevant decisions per reader. Agreement on disposition says little about uncaptured behavior.

| Ranked audit sample | Supported | Incorrect | Inconclusive | Supported among conclusive |
|---|---:|---:|---:|---:|
| Independent claims | 76 | 0 | 4 | 76/76 |
| Explained parser calls | 20 | 0 | 0 | 20/20 |
| Explained text candidates | 49 | 0 | 5 | 49/49 |
| All sampled readings | 145 | 0 | 9 | 145/145 |

The two readers often describe the same site, including the same ten sampled parser calls. Counting inconclusive items in the denominator yields 145/154 (94.2%) supported. First-party candidate subsets had 74/78 independent claims, 20/20 call readings and 45/47 text readings supported. Empty samples earn no precision score. Some claims required context outside the cited range. Some literal hits described real text without establishing behavior relevant to the question. These provisional same-model assessments cannot establish population precision, negative accuracy, whole-flow recall or human time saved.

## Per repository

Each reader answered 21 questions and classified the listed groups. Calls and text are site counts. Parsed excludes files with no adapter. The last three columns count recovered reference facts out of two per project. Zero calls means call agreement is undefined. [Results JSON](data/qa/assignments/results.json) includes role counts, skips, disagreements, independent counts and report digests by repository. Missing sparse counter keys mean zero observations.

| Pinned source | Parsed | Calls | Text | Groups | Disputes | Gaps | Leads | A | B | Either |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [simonw/files-to-prompt 0.6](https://github.com/simonw/files-to-prompt/tree/1b234ff6dccb2ca3e56b5c256696558fb85306dc) | 4 | 73 | 249 | 35 | 0 | 2 | 4 | 2 | 2 | 2 |
| [simonw/ttok 0.3](https://github.com/simonw/ttok/tree/9ad9394c6b886d2ca26e53ea27205192325f3744) | 5 | 2 | 50 | 17 | 0 | 5 | 6 | 1 | 2 | 2 |
| [untitaker/python-atomicwrites 1.4.1](https://github.com/untitaker/python-atomicwrites/tree/e05d8c985a10176ad43eefb9c4bfa6d7ab176719) | 4 | 15 | 83 | 23 | 0 | 2 | 6 | 2 | 2 | 2 |
| [tartley/colorama 0.4.6](https://github.com/tartley/colorama/tree/3de9f013df4b470069d03d250224062e8cf15c49) | 23 | 0 | 254 | 24 | 0 | 3 | 10 | 1 | 1 | 1 |
| [simonw/llm-cmd 0.2a0](https://github.com/simonw/llm-cmd/tree/74fb986ee939808362e7a73a71b2e0edadded1bc) | 2 | 1 | 34 | 16 | 0 | 9 | 5 | 2 | 2 | 2 |
| [sindresorhus/is-docker v3.0.0](https://github.com/sindresorhus/is-docker/tree/8686c66ce485dfe45593dd77c5e9aadbc1491d38) | 5 | 2 | 4 | 5 | 0 | 2 | 8 | 2 | 2 | 2 |
| [sindresorhus/tempy v3.1.0](https://github.com/sindresorhus/tempy/tree/8ea92dea5afba7a038076b401f5ab583e354e26a) | 4 | 8 | 10 | 15 | 0 | 4 | 3 | 2 | 2 | 2 |
| [sindresorhus/clipboardy v4.0.0](https://github.com/sindresorhus/clipboardy/tree/06110f3e1a0cbf66dc86c87cf87d28fba772b7a1) | 10 | 0 | 115 | 8 | 0 | 7 | 10 | 1 | 1 | 1 |
| [sindresorhus/env-paths v3.0.0](https://github.com/sindresorhus/env-paths/tree/f1729272888f45f6584e74dc4d0af3aecba9e7e8) | 4 | 0 | 14 | 7 | 0 | 3 | 6 | 1 | 0 | 1 |
| [npm/node-which v5.0.0](https://github.com/npm/node-which/tree/b8d11c791296a3baf44703352619621215189b0e) | 6 | 5 | 69 | 22 | 0 | 0 | 13 | 2 | 2 | 2 |
| [mattn/go-isatty v0.0.20](https://github.com/mattn/go-isatty/tree/a7c02353c47bc4ec6b30dc9628154ae4fe760c11) | 0 | 0 | 17 | 6 | 0 | 2 | 7 | 1 | 1 | 1 |
| [fatih/color v1.18.0](https://github.com/fatih/color/tree/1c8d8706604ee5fb9a464e5097ba113101828a75) | 0 | 0 | 13 | 6 | 1 | 2 | 6 | 2 | 2 | 2 |
| [adrg/xdg v0.5.3](https://github.com/adrg/xdg/tree/aa865a51a1b35fd06925fd6b8604991e79e3167e) | 0 | 0 | 147 | 16 | 1 | 2 | 11 | 1 | 2 | 2 |
| [joho/godotenv v1.5.1](https://github.com/joho/godotenv/tree/3fc4292b58a67b78e1dbb6e47b4879a6cc602ec4) | 0 | 0 | 73 | 16 | 0 | 4 | 12 | 2 | 2 | 2 |
| [BurntSushi/termcolor 1.4.1](https://github.com/BurntSushi/termcolor/tree/71f0921f1eeceda85487098588a1602979d52493) | 0 | 0 | 88 | 8 | 1 | 2 | 8 | 1 | 1 | 2 |
| [Stebalien/tempfile v3.15.0](https://github.com/Stebalien/tempfile/tree/e7a40e3731c609a06fe959c88e8f681e31f17079) | 0 | 0 | 455 | 26 | 0 | 3 | 14 | 0 | 0 | 0 |
| [benhoyt/inih r58](https://github.com/benhoyt/inih/tree/5cc5e2c24642513aaa5b19126aad42d0e4e0923e) | 10 | 1 | 86 | 16 | 1 | 3 | 6 | 2 | 2 | 2 |
| [tinycthread/tinycthread v1.1](https://github.com/tinycthread/tinycthread/tree/8d1608be0e9b47d7d80c1ce28efa5608da5fd1b5) | 4 | 0 | 34 | 11 | 0 | 2 | 10 | 0 | 0 | 0 |
| [ruby/tmpdir v0.3.1](https://github.com/ruby/tmpdir/tree/0245079c2489f9806f8556aa74e01540adaa3278) | 0 | 0 | 54 | 14 | 1 | 4 | 7 | 2 | 2 | 2 |
| [ruby/open3 v0.2.0](https://github.com/ruby/open3/tree/0db9a0afe7ef91db58ccba35128fcdea421829f6) | 0 | 0 | 125 | 10 | 0 | 8 | 7 | 2 | 2 | 2 |

## Scope and replay

The convenience sample contains five Python, five JavaScript, four Go, two C, two Rust and two Ruby repositories. These are compact libraries and command-line projects. They were excluded from earlier evaluation cohorts by repository identity and known renames. Prior model training exposure is unknown. All 20 now belong to regression testing. Do not tune against them and reuse them as unseen.

The baseline was [54d832b](https://github.com/mfat/software-evidence/commit/54d832b729b3120b5411dce75d68d7284b400364). The [generator and method](https://github.com/mfat/software-evidence/commit/de358c17ff54e180608f7a8135203279e7994dc8) were frozen before generating assignments. A separate Codex assessor selected [two source facts per repository](data/qa/assignments/reference.tsv) after inventory generation and [locked them](https://github.com/mfat/software-evidence/commit/3a1ca6d7337f66dd06ba6690c8f79c3c42391bf6) before reading the submissions. The same assessor checked source support. The facts are a small purposeful sample of production behavior. They are independent of reader answers but may reflect inventory selection bias. No human judgments or review times were collected.

[Reader A](data/qa/assignments/readings/A) and [reader B](data/qa/assignments/readings/B) used separate contexts of the same model. Each completed all independent records before viewing the shared groups. A corrected two rejected group references in clipboardy and color by preserving every member label and changing how the group default and overrides were encoded. B corrected a temporary output formatting error before validation. Blind records did not change. Both passes were retained. No target code ran.

[Recall labels](data/qa/assignments/recall.tsv) list the project, reference range, A and B. Credit requires an explicit description and an intersecting anchor. D numbers refer to independent findings, G numbers to additional explained group members and a dash means missed. [Audit labels](data/qa/assignments/audit.tsv) use the reader letter followed by the same identifiers. The deterministic rank takes up to two discoveries and two explained call sites per reader and repository, substituting explained text sites only when there are no explained calls.

Use this PR's revision, Python 3.12, Git, the pinned parser requirements and a trusted environment. Prepare no-checkout clones in a separate directory, named by repository basename, with each tag in [pins.json](data/qa/assignments/pins.json) available locally. Run from the generator root. Use two new output directories.

```sh
python3 -m pip install -r requirements-parsers.txt -r requirements-python-analysis.txt -r requirements-python-corroboration.txt
npm ci --prefix portal/compiler --ignore-scripts --no-audit --no-fund
base=data/qa/assignments
python3 -m tools.assignment_trial ../clones ../verified --readings "$base/readings"
python3 -m tools.assignment_trial ../clones ../repeated --readings "$base/readings"
diff -qr ../verified ../repeated
python3 -m tools.assignment_score ../verified | cmp - "$base/results.json"
python3 -m unittest discover -s tests -t .
python3 -m tools.check_qa --chromium /path/to/chromium ../verified/*/site
```

The two local runs reproduced identical outputs. All 20 pages passed offline Playwright checks at 360 and 1280 pixels, collapsed and expanded. The final privacy command deliberately exits for manual review on two tmpdir files. Both mention the public variable name `GITHUB_TOKEN` in A's description of a publication workflow. Neither contains a token value. The privacy rule remains enabled.

**Next evaluation.** Require a specific reviewed behavior for each high-priority claim. Test whether readers can find omitted branches in unsupported languages and distinguish contradictory outcomes from alternate labels. Keep timed human review and a new blinded cohort as separate release requirements. Retain the current public preview.
