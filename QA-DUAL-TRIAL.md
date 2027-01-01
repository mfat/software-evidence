# What two readers found in 20 new repositories

**Experimental, 1 January 2027.** Across 40 preselected facts the forward reader recovered 30 (75%), the reverse reader 28 (70%), both 27 (67.5%) and either 31 (77.5%). Adding the reverse reader to the forward reader recovered one additional fact. Both readers missed nine. Eleven projects had both selected facts recovered by at least one reader. The 95% union and 90% joint targets were missed. Different source and labels prevent a before/after improvement claim.

## A second reader from a different model family

**Added 1 January 2027, after the blind trial.** Replacing the second Codex reader with a Claude reader raised the pooled count from 31 to 35 of the same 40 facts. The same-family second reader had added 1 fact to the forward reader's 30. The different-family reader added 5. The [bar fixed beforehand](data/qa/cross/PROTOCOL.md) was 34.

| Second reader | Statements | Facts alone | Added to the forward reader | Pooled | Judged false, not self-flagged |
|---|---:|---:|---:|---:|---:|
| Codex, original instructions | 57 | 28 | 1 | 31 | 0 |
| Claude, original instructions (control) | 102 | 25 | 5 | 35 | 0 |
| Claude, guided instructions | 266 | 37 | 8 | 38 | 1 |

- The control reader was weaker alone than either Codex reader and still added more, because it missed different facts. Five facts were missed by all three: decamelize preservation, is-stream duplex, pendingCount in p-limit, the fallback value in p-timeout and argument forwarding in p-try.
- The control reader marked 13 statements low confidence and attached 12 counterexamples. The scorer, who could not see those, judged 11 statements false. All 11 were ones the reader had itself marked low and refuted with a quoted line. In the blind trial every one of the 119 Codex statements was high confidence with no counterexample and no denial, so that step carried no information there and the contradiction signal could not fire.
- **The guided run is not a fair comparison.** The operator wrote its instructions after reading which facts the blind trial missed, and named those kinds of behaviour. It shows that more specific instructions and 2.6 times as many statements recover more. It does not isolate the model. The operator struck two of the scorer's 39 credits to match the blind audit's strictness.
- Limits. One run per reader. Scorer and new readers are both Claude contexts, and the scorer differs from the blind trial's. The 28 and 30 come from that earlier audit. The cohort had been inspected before and is regression data. Isolation of the reader was by instruction only. No human labels. Small JavaScript files.

```bash
python3 -m tools.score_cross "$CLONES" > replay.json
cmp replay.json data/qa/cross/results.json
```

Stored reader files keep counterexample locations without source text. The replay refills it from Git. [Control reader](data/qa/cross/control/reverse.json) · [Control scoring](data/qa/cross/control/audit.json) · [Guided reader](data/qa/cross/guided/reverse.json) · [Guided scoring](data/qa/cross/guided/audit.json) · [Results](data/qa/cross/results.json)

## Scope and method

[Protocol](data/qa/blind/PROTOCOL.md) · [Frozen implementation](https://github.com/mfat/software-evidence/commit/75dcc962124ff3aa91e2b190c0b7fde3f00047a6) · [Pins](data/qa/blind/pins.txt) · [Workflow](QA-DUAL.md)

The sample comprises small JavaScript repositories from three owners. We checked candidate owner/repo strings against tracked project files at 2e4a99a before selection. This excludes known exact mentions, without guaranteeing a model never saw the code in training. Each investigation covered the entire pinned index.js only. This tests bounded discovery, with no claims about full applications or other languages. Retire this cohort to regression use.

Two separate Codex contexts received the same 48 nonblank windows, with opposing instructions. Both recorded neutral findings before interpretation. Each interpreted its own ranges and reported counterexample checks. All 96 dispositions were found, with no unresolved ranges. The readers produced 62 and 57 claims respectively. Git supplied all 78 and 59 ranges, so these counts do not measure unaided quote accuracy. A separate model context independently selected [40 facts](data/qa/blind/reference.json) from raw source before inspecting replies. Frozen reference SHA-256 was 39ef6e70e723883344d0336423386a29f76a5fe8598082111475991d1b5c2b9d.

The reference author [scored](data/qa/blind/audit.json) explicit behavior with intersecting anchors. Specific instances could qualify, but internal actions had to be explicit. The model flagged no clear overclaims. The audit is a judgment, and matching examples may overstate general understanding. No human labels, repeat-reader consistency estimate or target execution. Two readers using the same model family can share errors.

Full-tree context included 299 readable paths outside the assignments. The existing inventory retained 169 first-party candidate, 645 test, 239 documentation and 10 utility sites, with no dependency-labelled sites. No operation rules changed. One binary was skipped (run-parallel/img.png) and the existing parser reported one failure (p-try/index.d.ts). All selected files parsed. Existing literal or call hints touched 6/40 reference ranges. Generic syntax starts touched 40/40. A syntax location is a weak lead. Both readers still missed argument forwarding in p-try, pendingCount in p-limit and fallback resolution in p-timeout.

## Disagreements

- The auditor found zero incompatible outcomes among 188 natural cross-reader pairs. The matcher proposed 176 pairs (166 shared-line pairs with unmatched structured identities and 10 different conditions). The remaining 12 were outside the matcher. There were no direct contradiction flags or model contradiction verdicts. Natural precision and recall are both undefined. The raw queue had 219 entries including non-pair flags. It is too noisy to use as an automatic verdict. Forty of those were a sensitive-candidate flag that fired for any hint in the same 24-line window. It now needs a hint on a cited line, which leaves 12 and a queue of 191. Fact scores are unchanged and the stored results use the corrected flag.
- The frozen deterministic relation test identified 20/20 polarity flips and flagged 0/60 controls (unchanged, different condition or different subject). These exercise the exact tuple rule in isolation. They do not measure paraphrase understanding or pair retrieval.
- In a supplementary forced-choice exercise, the reference author wrote a compatible and an incompatible variant of the first observation per project and shuffled them. A separate model selected the incompatible variant in 20/20 cases before opening the answer key. This easier, balanced exercise supplies both alternatives and guarantees a conflict. It measures the model, not end-to-end software accuracy. [Prompts](data/qa/blind/stress.json) · [Choices](data/qa/blind/predictions.json) · [Key](data/qa/blind/key.json)
- [Model pair judgments](data/qa/blind/judgments.json) are broad compatibility assessments, separate from the reference audit. The residual filter and unquoted line list were added after scoring. They preserve raw signals. Neither was evaluated as a fresh improvement. Next, independently label real disputes, include cases with no conflict and different citations, and time human review. Keep publication unchanged.

## Per-project results

F and R count the two facts recovered by each reader. Hints counts reference ranges with an existing call or literal. Pairs shows proposed comparisons over possible comparisons.

| Project | F | R | Both | Either | Hints | Pairs |
|---|---:|---:|---:|---:|---:|---:|
| arr-flatten | 1 | 1 | 1 | 1 | 0 | 4/4 |
| array-differ | 2 | 2 | 2 | 2 | 0 | 4/4 |
| array-union | 2 | 2 | 2 | 2 | 0 | 4/4 |
| decamelize | 1 | 1 | 1 | 1 | 0 | 16/16 |
| escape-string-regexp | 2 | 2 | 2 | 2 | 0 | 7/9 |
| is-even | 2 | 2 | 2 | 2 | 0 | 4/4 |
| is-glob | 1 | 1 | 1 | 1 | 0 | 16/16 |
| is-number | 2 | 1 | 1 | 2 | 0 | 9/9 |
| is-odd | 2 | 2 | 2 | 2 | 1 | 12/12 |
| is-plain-obj | 1 | 1 | 1 | 1 | 0 | 6/6 |
| is-stream | 1 | 1 | 1 | 1 | 0 | 10/12 |
| p-defer | 2 | 2 | 2 | 2 | 0 | 4/4 |
| p-limit | 1 | 1 | 1 | 1 | 0 | 10/16 |
| p-timeout | 1 | 1 | 1 | 1 | 1 | 16/16 |
| p-try | 1 | 1 | 1 | 1 | 0 | 4/4 |
| queue-microtask | 2 | 2 | 2 | 2 | 2 | 6/6 |
| repeat-string | 2 | 2 | 2 | 2 | 1 | 9/9 |
| run-parallel | 1 | 1 | 1 | 1 | 0 | 9/9 |
| strip-final-newline | 1 | 2 | 1 | 2 | 1 | 12/12 |
| yocto-queue | 2 | 0 | 0 | 2 | 0 | 14/16 |

## Replay

Install the pinned dependencies from the portability workflow. Provide local Git clones under a directory named by CLONES, each in its repository basename with the pinned commit available. No checkout or target dependencies needed. Use a fresh output file.

```bash
python3 -m tools.score_dual "$CLONES" > replay.json
cmp replay.json data/qa/blind/results.json
```

This regenerates survey packs, ranges, input bindings, pairs, controls and scores from Git and [forward](data/qa/blind/forward.json) and [reverse](data/qa/blind/reverse.json) submissions. It reuses recorded model decisions. It does not rerun inference. [Results with denominators](data/qa/blind/results.json).
