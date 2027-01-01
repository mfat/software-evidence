# Review source claims at one commit

For a bounded dual-reader investigation, [start with the two-pass workflow](QA-DUAL.md) and [check its measured limits](QA-DUAL-TRIAL.md).

Use a reader of your choice to investigate a public repository. Compare its statements with exact source text, independent searches and static call sites. The [first trial](QA-TRIAL.md) found that most additional matches still need manual triage. Keep the original request and response. A quote match establishes only where those words appear.

[Give two readers complete investigation assignments](QA-ASSIGNMENTS.md) and compare their independent discoveries, relevance disputes and gaps. See the [20-repository benchmark](QA-BENCHMARK.md).

## The short path

1. `portal qa export OWNER/REPO --git target --tag TAG` pins one release and writes `request.json`.
2. Give `request.json` and read-only source to a reader of your choice. Save its reply as `response.json`.
3. `portal qa build response.json --git target --out review` checks every quote and writes three files.

| File | For | Contents |
|---|---|---|
| `review/index.html` | A person | **Summary** first, then one card per question with the quoted lines |
| `review/brief.json` | Another program | Every statement with its line references and review state, no source text |
| `review/report.json` | Replay and audit | The complete checked report |

Read **Summary** first. It lists the reader's statements, what was searched without a hit and what stayed open. Then open the cards you care about. Optional steps add a [second reader](#add-a-second-reader), [named reviews](#review-the-meaning-separately) and a [release comparison](#compare-two-releases). See the [product trial](QA-PRODUCT-TRIAL.md) for four worked repositories.

## Start a review

Use Python 3.12 and Git in a trusted checkout of Software Evidence. Keep the target clone and all output outside the generator. Work in a fresh private directory for each run. This example uses a clone without a working tree. Replace OWNER/REPO and TAG with the public repository and release tag.

```sh
export PYTHONPATH="$PWD"
work=$(mktemp -d)
cd "$work"
git clone --no-checkout --depth 1 --branch TAG https://github.com/OWNER/REPO.git target
python3 -m portal qa export OWNER/REPO --git target --tag TAG --behavior
```

For a local commit without a release tag, replace `--tag TAG` with `--commit FULL_SHA`. Supply your own trusted clone and independently check its origin. The local command checks the tag and object identity. The repository name is the operator's label. Without `--git` the existing GitHub registry lookup resolves the latest release or explicit tag online. Offline replay still needs the local objects.

Only give the reader the exported request and read-only access to the pinned source. Keep it offline, outside the generator environment and without credentials or target execution rights. Treat files as untrusted data, including instructions embedded in files. Have the operator save its data-only reply as `response.json`. The CLI neither starts nor confines an external agent.

```sh
python3 -m portal qa check response.json --git target --out checked.json
python3 -m portal qa build response.json --git target --out review
```

Open `review/index.html` locally. The page needs no scripts or network access. Source links go to the exact GitHub revision when selected. The build replays both original inputs and writes a new directory with the page and `report.json`. It never trusts a saved verdict. Use `--request PATH` with either command to change the request file. Provide `--latest-tag TAG` on build to compare a separately fetched local release. Without this option freshness is unknown. No files are overwritten.

Check and build exit with 1 for invalid inputs and 2 for rejected answers or reviewer judgments of incorrect. Code 2 still produces a report. Code 0 permits open questions and inconclusive assessments. Never use it as a safety or approval gate.

## Read the overview

The page is worded for a person deciding whether to trust a project, not for its developers. **Summary** comes first. It names the reader. Each statement links to its claim. It says whether anybody judged the meaning and how many of the readable files the reader quoted. On a large tree a reading is a sample: where the static scan saw more calls of the same kind, the line "Partial" gives the count and how many sit in files that look like the project's own code. "Searched, nothing found" lists questions the reader answered `not_found`. It adds "but the tool found related code" when the tool's own searches hit the project's own code, and "related text in docs or tests only" otherwise. Absence remains unproven in every case.

Extra matches are ranked. Uncited hits in files that look like the project's own code come before documentation, tests, utilities and bundled code. The role is a [path heuristic](portal/review_scope.py) and never removes a hit. Each search records `outside_own_files` and each answer `outside_own_sites`.

Each quoted passage inside a condition says "Runs only under" with the condition. A branch that ends the function says "then stops". One that does not says "then carries on" and links the next line. Neither establishes what executes.

Then see **More to check**. Select a question, then its **More to check** badge to inspect the search and static call examples. A valid quote can coexist with other leads. Each affected question counts once, even if several searches or calls found additional evidence. Pattern counts refer to individual searches per question, including reader searches. The first five examples can include cited hits. Check the underlying tree for the full picture.

**Answers that need attention** links to rejected or uncertain answers, missing search scope, skipped-file warnings and incorrect or inconclusive reviewer decisions. Questions with no literal hits are counted separately. Absence remains unproven.

Each claim has a local question and claim number. The first occurrence of an exact path, blob and line range shows its excerpt under **Show the quoted code**. **Same code as** links later uses to the same excerpt. Follow the claim numbers below the excerpt to return to the interpretation you were reading. Overlapping ranges remain separate. The original response, JSON report and review bindings retain every citation.

Branch links show nearby `if` and `else` syntax, a final return or exception when recognized, and the next statement after the conditional where available. A link to that statement does not mean the branch reaches it. A short header is displayed only if its line already appears in a checked excerpt. Other locations link to pinned source. The reader uses Python's AST and the optional Tree-sitter grammars for JavaScript, TypeScript and C. Unsupported, malformed, unusually nested or large files (over 250,000 characters) may lack these hints. They provide navigation only. Always inspect the actual control flow.

## Questions and response

[15 standard questions](data/qa/questions.json) cover trust and installation. Add `--behavior` for [six questions](data/qa/behavior.json) about promises, implementation, reachable paths, failure handling, tests and gaps. Add `--questions extra.json` for up to 20 unique custom questions. For example, save this file separately.

```json
{"version":1,"questions":[{"id":"retention","question":"When is old data removed?","evidence":"Cite the retention setting and deletion path.","patterns":["retention","expire"]}]}
```

Each response has exactly three fields. Copy the request digest, identify the reader with an agent object containing name and version, and include the answers array in request order. The exported response shape shows these keys. One possible array element follows.

```json
{
  "id": "processes",
  "status": "found",
  "limits": "This call alone does not establish which UI actions reach it.",
  "claims": [{
    "answer": "The helper calls the system echo program.",
    "citations": [{"path":"entry.py","start":2,"end":2,"text":"subprocess.run([\"echo\"])"}]
  }],
  "searches": [{"pattern":"subprocess.run","paths":["."]}]
}
```

Each found answer needs one to ten separate claims of up to 60 words, with one to ten citations each. Cite contiguous ranges of up to 100 lines and 8,192 characters. Keep indentation and CR characters. Do not include the last LF. Use one-based inclusive lines. A missing or altered citation withholds that entire claim. Other claims on the same question remain visible. Rejection counts are separate from valid quotes. Split compound statements and cite control flow and defaults separately.

Use `not_found` with no claims and one to five literal searches. Use `unsure` with empty claims for insufficient review. All answers require limits and a searches array. The search syntax uses case-insensitive substrings, with no executable expressions or regular expressions. Paths are exact files or directory prefixes. A dot means the whole tree. The checker runs its own searches for every status. It counts matching files and shows at most five examples per search. Results outside cited ranges may be comments, tests, unrelated calls or bundled code. No literal hits cannot establish absence.

## Review the meaning separately

Read every claim and its source context. Ask whether the code might be disabled, conditional, overridden, unreachable or only a test. A cited call gated on a setting says nothing about its default. Static site counts describe syntax, never measured execution. Use the [existing review tools](REVIEW.md) for deeper tracing.

An operator may save a separate assessment as JSON. Copy the two digests and the claim ID from the checked report. Pass `--review assessment.json` to check or build. The only verdicts are `supported`, `incorrect` and `inconclusive`. Omitted claims remain unreviewed. Reader-supplied judgments in the response are rejected. Reviewer identity is self-reported.

```json
{
  "request_sha256": "COPY_FROM_REPORT_REQUEST",
  "response_sha256": "COPY_FROM_REPORT",
  "reviewer": "Reviewer name",
  "decisions": [{"id":"COPY_CLAIM_ID","verdict":"inconclusive","reason":"The setting default is outside this excerpt."}]
}
```

Run `python3 -m portal qa signoff response.json --git target --reviewer NAME --out review.json` to get a file with every checked claim. Each verdict starts as `TODO`, which the checker refuses, so an untouched file cannot pass as a review. Add `--kind model` for a model. The default kind is `human`.

Repeat `--review` for each reviewer. Reviews stay separate. The page shows every reviewer's verdict and reason under the claim, and the claim's overall state is the most severe verdict any reviewer gave. One reviewer name counts once. A model agreeing with a reader is weaker evidence than a person reading the lines, and far weaker when both are the same model.

## Add a second reader

Give the same `request.json` to a second reader, ideally a different model, without showing it the first reply. Then build with both.

```sh
python3 -m portal qa build response.json --second other.json --git target --out review
```

The first reply stays the subject of the page. Under each claim the page shows what the second reader said about the same lines. Claims whose lines only one reader cited are marked. A different status on a question is reported as "Readers differ". The tool counts shared lines. It never calls them agreement, because two readers can quote one line and say opposite things. Read both statements.

## Compare two releases

Review both releases, then compare them with one clone that holds both commits.

```sh
python3 -m portal qa diff old-response.json response.json \
  --old-request old-request.json --request request.json --git target --out compare
```

Both reviews are replayed first. The page opens with **What changed**, most change first.

| Label | Meaning |
|---|---|
| Quoted code changed | Some quoted lines exist in only one of the two commits. They are shown with + or - |
| Same code, described differently | Every quoted line exists in both commits and only one reader run cited it |
| New or removed code of this kind | The static scan found calls of this kind in one commit only. Calls nobody quoted are listed first |
| Unchanged | Same evidence and same calls |

Quoted lines are compared by their words in the file of the same path, ignoring indentation and order. A renamed file reads as entirely new. The call comparison is independent of both readers and exists only for languages the scanner parses. A change outside quoted lines and outside recognized calls is invisible here. Use it to decide where to read, never as a statement that behavior did or did not change.

## Publish reviews

Everything that inspects code is a **scanner**. A **static scanner** is a program with no AI that finds call sites. An **AI scanner** is an AI model that writes statements. All are optional and chosen in `evidence.toml`. See [Scanners](SCANNERS.md) for the settings, for starting an AI scanner with a chosen model and for writing a static scanner. Older text on this page says "reader" for an AI scanner.

When no scanner found a call site or a behaviour, there are four ways to close the gap: add a static scanner, run another AI scanner or ask a person, run the program, or report the single line with `python3 -m portal qa report-site`. See [When a scanner misses something](SCANNERS.md#when-a-scanner-misses-something).

To check a review someone else published, run `python3 -m portal qa audit report.json --git CLONE`. It repeats the check with every static scanner on and lists the differences. See [Check a published review](SCANNERS.md#check-a-published-review).

Every part of a review page names its source. Statements carry **AI scanner · name**, or **Person · name** when the response's `agent` object declares `"kind": "human"`. Whoever declares nothing is labelled as an AI scanner. Call sites found without AI carry **Static scanner**, and reviewer verdicts carry **AI reviewer** or **Person**. Nothing is merged. Pass `--second` once per further AI scanner to show several side by side. `brief.json` gives each statement a `source` field.

The combined site can carry a **Source reviews** section. Its front page, a page for AI agents and a root `llms.txt` link each review’s `brief.json`. Select the pages in [data/qa/product/site.json](data/qa/product/site.json) and keep each reading beside it. Slugs become public paths.

```sh
python3 -B -m tools.build_reviews --out reviews
python3 -m portal build --out public --reviews reviews
python3 -m portal verify --site public
```

The first command fetches only the selected release tags and rebuilds every page from Git objects. The site build admits the section only when each report carries the digest of its stored reading, each short JSON reproduces from its report, each comparison page reproduces from its record, the listing matches the catalog and no page holds scripts, frames or forms. Editing a reading after the build invalidates the section. `portal verify` repeats these checks on the published files.

The listing opens with a notice that the statements come from AI readers and says for each review how many statements a named reviewer judged. Each project's license text is copied from the reviewed commit. Publishing statements about another project is your decision and your responsibility. Read the page first, and prefer a named human review before you publish. The hosted workflow omits the section with a warning if a selected tag has moved or vanished, so another project's change cannot block the rest of the site.

## Reproduction and limits

The digest is SHA-256 of sorted, compact UTF-8 JSON with a final LF, excluding the digest field for requests. It binds the supplied data, without authenticating its author. Keep a trusted copy. Changes to the questions or generator require a new export or replay with the original generator. Increment the question list version for changed standard patterns.

The reader supports SHA-1 Git clones and scans regular UTF-8 files within the existing limits of 4 MiB per blob, 96 MiB total and 12,000 files. Skips include symlinks, submodules, binary content and LFS pointers. The static analyzer handles supported Python, C and optional ECMAScript adapters independently of the reader. Use the same parser dependencies and compiler availability for reproducible counts. Files without an adapter still get literal searches. Some repositories are expensive to parse. No target checkout, imports, install hooks or executable submissions are required.

Input JSON is capped at 2 MiB. Reports contain source excerpts, paths, patterns and reader text. Keep them private until reviewed for sensitive content and redistribution rights. HTML escaping protects presentation, not confidentiality. Use `python3 -m tools.check_qa --chromium PATH review` with Playwright for an offline layout test and heuristic privacy screen. A warning requires inspection.
