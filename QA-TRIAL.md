# Claim review trial · 1 January 2027

**Decision · Hold.** The source replay works on this sample. The review queue does little to prioritize work. Human timing and independent human judgments remain pending. The trial does not meet the decision rule for expansion or hosted publication.

[Use the CLI](QA.md) · [Frozen method](data/qa/trial/protocol.md) · [Releases and exact commits](data/qa/trial/pins.json) · [Generator and input hashes](data/qa/trial/freeze.json)

## Findings

Two separate Codex readers using the same model selected individual source claims from six pilot releases and twenty additional releases spanning nine languages. Ten languages appear across both groups. Each request had 15 trust questions and six behavior questions. The reader investigation was deliberately limited. On the additional releases each reader selected two questions per repository. The remaining questions were left unsure. These counts measure a small sample of positive readings. They cannot estimate exhaustive answer coverage or path recall. No full inventory of true behaviors was available.

| Measure | Reader A | Reader B |
|---|---:|---:|
| Standard questions answered | 44/390 | 54/390 |
| Behavior questions answered | 28/156 | 16/156 |
| Questions answered | 72/546 | 70/546 |
| Unsure | 474 | 476 |
| Individual claims | 74 | 70 |
| Dropped citations | 0/79 | 0/80 |
| Questions requiring review | 545/546 | 542/546 |
| Answered questions with additional candidates | 71/72 | 66/70 |
| Rejected answers | 0 | 0 |

A script copied the selected source ranges into the response before verification. All 159 quotes matched the pinned objects. This measured replay consistency. It says nothing about the frequency of invented citations in unaided responses. Tests cover altered quotes, missing files, misleading summaries, stale pins and empty or misleading searches. Neither reader submitted absence claims in the field trial.

**Reader agreement.** Both readers received identical request digests. Their status agreed on 486/546 questions, but 445 of those were shared unknowns. They both found evidence on just 41 of the 101 questions either reader answered. Seven of the 41 included an identical file and line range. Different ranges can support similar claims and a shared question can cover very different behaviors. In TVHplayer both selected the activation failure path, while their network findings covered a release lookup and a tuner discovery request respectively.

**Meaning.** Reader B locked its choices before evaluating A's 74 statements against their cited spans. It judged 71 supported, 3 inconclusive and 0 incorrect among 71 decisive assessments. B's own 70 claims received no independent semantic assessment. These are same-model judgments, with no human precision estimate. Inconclusive cases are retained in the evidence.

- Redis shows an address passed to connect, leaving its resolution outside the excerpt.
- The launcher passes cliArguments to spawn. Its type is missing from the cited line.
- The Java file deletion method delegates to FileUtils. The excerpt alone does not establish that it is the default strategy.

**Review burden.** Reader A averaged 20.96 flagged items per 21-question report. The searches include comments, dependencies and tests and associate broad call categories with multiple questions. A hit outside the supplied citations often reflects scope. The frozen checker gives it the same question-level review status as uncertainty. Next, compare separate lists of unanswered questions, unexamined candidates and disputed claims on fresh repositories. Keep every hit available for inspection. Measure time against a reference set before changing defaults.

## Known controls

A knew the [six curated records](data/records.json) before selecting its spans. The table counts distinct reference ranges intersected by any citation at the identical release. It measures overlap, with no credit for observed execution. B selected other behaviors without seeing A's answers. Its citations intersected none of the six records. These controls are a regression exercise. They cannot demonstrate unbiased recall.

| Record | A ranges touched | What A established and what is missing |
|---|---:|---|
| saved-logins | 3/3 | Storage delegation and GUI test expectations. No Flatpak run reproduced. |
| credential-display | 1/2 | One field excluded from dataclass representation. Wider record set unestablished. |
| passphrase-retry | 3/3 | Matching pending answers cleared and no-store test expectation identified. No observed login. |
| command-notifications | 2/6 | Command truncation, tab title, duration, visibility and default threshold. End-to-end delivery unobserved. |
| diagnostic-report | 1/3 | Copy and exclusion assertions located. No Linux execution or full report construction traced. |
| plugin-recovery | 2/3 | Guard, paused loading and restart test located. Persistence of the full saved selection remains open. |

The first reader touched 12/20 ranges. The remaining eight were missed. The existing records provide no comparable third application denominator. TVHplayer findings include local activation, release checking and recording. Its missed-fact rate remains unknown. No human timing data were collected.

## Scope and replay

All 52 reports used source-only local Git checks. Each reader fixed their selections before seeing the corresponding scores. The entire pinned tree was eligible, including examples, vendored code and build helpers. Counts are inclusive. The reader searched 17,653 UTF-8 files and skipped 431 entries across 26 releases. The existing adapters parsed 5,449 files with 16,415 call sites, 7 failed to parse and 12,197 had no matching adapter. A language label for a repository cannot establish adapter support. The scanner itself was unchanged. No operation churn or discovery gain is claimed.

Both portable runs used Python 3.12, the pinned parser wheels and Tree-sitter without the optional TypeScript compiler. All 26 first-reader check outputs also matched byte for byte with the optional compiler installed. The compiler-enabled run was kept separate because the existing adapter launches a Node process per TypeScript file. An offline Chromium layout check at 360 and 1,280 pixels passed for all 52 reports with scripts disabled. The privacy heuristic flagged the HTML and JSON for nlohmann/json in each run. Inspection traced these to tracked relative documentation paths containing a home directory segment. The warnings are retained. No generated target excerpts or raw reports are committed.

[First selections](data/qa/trial/reader.tsv) · [Second selections](data/qa/trial/second.tsv) · [First run](data/qa/trial/results.json) · [Second run](data/qa/trial/second-results.json) · [Judgments by first selection row](data/qa/trial/judgments.tsv) · [Paired results](data/qa/trial/comparison.json)

Use clean sibling clones named by repository basename with the exact tags from pins.json. No checkout is required. From the frozen generator checkout install requirements-parsers.txt in a trusted environment. For the portable result omit the optional Node compiler installation in portal/compiler. Each output directory must be new.

```sh
python3 -m tools.qa_trial .. ../first-run
python3 -m tools.qa_trial .. ../second-run --reader 'Codex B' --choices data/qa/trial/second.tsv
python3 -m tools.qa_compare ../first-run ../second-run --judgments data/qa/trial/judgments.tsv > ../paired.json
cmp ../first-run/results.json data/qa/trial/results.json
cmp ../second-run/results.json data/qa/trial/second-results.json
cmp ../paired.json data/qa/trial/comparison.json
python3 -m tools.check_qa --chromium PATH ../first-run/*/site ../second-run/*/site
```

The last command reports the documented privacy warnings after the layout checks. The trial tool verifies the frozen digest and refuses newer generators. Use this trial revision for replay. These repositories are now regression data. Choose new pins for any further generalization claim.

## Per-repository counts

The first six rows are the pilot. The next twenty were selected after checking earlier evaluation data for their repository names. A and B denote the two readers. A flag includes unresolved questions. Searched and skipped counts refer to one run per repository.

| Repository | A trust /15 | A behavior /6 | B total /21 | Both found | A flags /21 | A quotes | Searched | Skipped | Parse failures |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mfat/sshpilot | 3 | 3 | 5 | 3 | 21 | 8 | 4192 | 62 | 0 |
| mfat/flickterm | 3 | 4 | 5 | 4 | 21 | 10 | 334 | 11 | 0 |
| mfat/tvhplayer | 5 | 2 | 5 | 4 | 21 | 8 | 347 | 9 | 0 |
| pypa/pip | 3 | 1 | 6 | 3 | 21 | 4 | 1001 | 97 | 0 |
| redis/redis | 3 | 1 | 5 | 2 | 21 | 4 | 1945 | 16 | 0 |
| muesli/termenv | 1 | 3 | 4 | 3 | 20 | 5 | 51 | 2 | 0 |
| BurntSushi/ripgrep | 2 | 0 | 2 | 2 | 21 | 2 | 203 | 10 | 0 |
| sharkdp/fd | 2 | 0 | 2 | 1 | 21 | 2 | 53 | 1 | 0 |
| sharkdp/bat | 2 | 0 | 2 | 1 | 21 | 2 | 817 | 97 | 5 |
| junegunn/fzf | 1 | 1 | 2 | 1 | 21 | 2 | 126 | 0 | 0 |
| jesseduffield/lazygit | 2 | 0 | 2 | 2 | 21 | 2 | 2367 | 2 | 0 |
| charmbracelet/glow | 2 | 0 | 2 | 1 | 21 | 2 | 43 | 1 | 0 |
| cli/cli | 1 | 1 | 2 | 1 | 21 | 2 | 963 | 10 | 0 |
| jqlang/jq | 1 | 1 | 2 | 2 | 21 | 2 | 305 | 3 | 0 |
| madler/zlib | 1 | 1 | 2 | 2 | 21 | 2 | 245 | 12 | 0 |
| libevent/libevent | 1 | 1 | 2 | 2 | 21 | 2 | 227 | 0 | 1 |
| fmtlib/fmt | 1 | 1 | 2 | 0 | 21 | 2 | 132 | 0 | 0 |
| nlohmann/json | 0 | 2 | 2 | 0 | 21 | 2 | 1067 | 23 | 0 |
| sindresorhus/open | 1 | 1 | 2 | 1 | 21 | 2 | 14 | 0 | 0 |
| axios/axios | 1 | 1 | 2 | 0 | 21 | 2 | 245 | 1 | 0 |
| expressjs/express | 2 | 0 | 2 | 2 | 21 | 2 | 225 | 0 | 0 |
| denoland/deno_std | 1 | 1 | 2 | 0 | 21 | 2 | 1407 | 41 | 1 |
| sindresorhus/got | 1 | 1 | 2 | 0 | 21 | 2 | 107 | 3 | 0 |
| ruby/webrick | 2 | 0 | 2 | 1 | 21 | 2 | 106 | 0 | 0 |
| square/okhttp | 1 | 1 | 2 | 2 | 21 | 2 | 498 | 11 | 0 |
| apache/commons-io | 1 | 1 | 2 | 1 | 21 | 2 | 633 | 19 | 0 |
