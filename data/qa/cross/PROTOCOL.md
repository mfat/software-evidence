# Pre-run design · a second reader from a different model family

Written 1 January 2027 before the new reader ran. Question: on the same 20 pinned `index.js` files and the same 40 frozen reference facts as [the blind trial](../blind/PROTOCOL.md), does a reverse reader from a different model family add more than the original same-family reverse reader did?

- **Reader.** One fresh Claude context with no access to the labels, audit, earlier reader output or this repository's trial files. It receives the same 48 windows with the same syntax rows and hints, and the same reverse-role instructions from QA-DUAL.md. It records neutral ranges first, then claims with a counterexample check. No installation, execution or web access. Isolation is by instruction and a separate directory. It is not enforced.
- **Scoring.** A second fresh Claude context applies the blind trial's rule unchanged: credit a fact only for an explicit matching result and condition with intersecting cited lines. It sees the 40 facts and the new reader's claims only. The trial operator then re-reads all 40 decisions and records any disagreement. Scorer and reader share a model family. Say so.
- **Comparison.** Paired, on the same facts. The original forward reader recovered 30/40. The original reverse reader raised the pooled count to 31/40, adding 1. Report the new reader alone, pooled with the original forward reader, the facts all three missed, confidence labels and counterexamples.
- **Bar, fixed now.** Pooled 34/40 or more (at least 4 of the 10 facts the forward reader missed) with no clear overclaim counts as worth a second reader. 32 or 33 is a modest gain. 31 or fewer is no gain.
- **Limits.** This cohort was already inspected and is regression data. Reuse is deliberate for a paired comparison. No scanner, matcher or scoring rule changes before the run. One reader, one run, small JavaScript files, model scoring, no human labels. The three model contexts in the original trial and the two here can share errors within each family.

## Amendment before the control run · 1 January 2027

The first run broke the "same instructions" rule. The operator wrote the reader's instructions after reading the blind trial's report, including which facts both readers had missed, and the instructions named those kinds of behaviour (getters and properties, argument forwarding, default options, edge-case inputs) and asked for one claim per observable behaviour. Its score is kept and labelled as the guided run. It cannot show what a different model family adds by itself.

Control, fixed now: a new fresh Claude context receives the same 48 windows and only the wording of QA-DUAL.md for the reverse role and the two passes, plus the output format. No list of behaviour kinds beyond that wording and no request for completeness. Same scorer rule, a fresh scorer context, and the operator's re-read. The bar above applies to the control run. Report both runs.
