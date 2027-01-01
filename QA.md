# Review source claims at one commit

Use a reader of your choice to investigate a public repository. Compare its statements with exact source text, independent searches and static call sites. The [first trial](QA-TRIAL.md) found that most additional matches still need manual triage. Keep the original request and response. A quote match establishes only where those words appear.

[Give two readers complete investigation assignments](QA-ASSIGNMENTS.md) and compare their independent discoveries, relevance disputes and gaps. See the [20-repository benchmark](QA-BENCHMARK.md).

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

## Reproduction and limits

The digest is SHA-256 of sorted, compact UTF-8 JSON with a final LF, excluding the digest field for requests. It binds the supplied data, without authenticating its author. Keep a trusted copy. Changes to the questions or generator require a new export or replay with the original generator. Increment the question list version for changed standard patterns.

The reader supports SHA-1 Git clones and scans regular UTF-8 files within the existing limits of 4 MiB per blob, 96 MiB total and 12,000 files. Skips include symlinks, submodules, binary content and LFS pointers. The static analyzer handles supported Python, C and optional ECMAScript adapters independently of the reader. Use the same parser dependencies and compiler availability for reproducible counts. Files without an adapter still get literal searches. Some repositories are expensive to parse. No target checkout, imports, install hooks or executable submissions are required.

Input JSON is capped at 2 MiB. Reports contain source excerpts, paths, patterns and reader text. Keep them private until reviewed for sensitive content and redistribution rights. HTML escaping protects presentation, not confidentiality. Use `python3 -m tools.check_qa --chromium PATH review` with Playwright for an offline layout test and heuristic privacy screen. A warning requires inspection.
