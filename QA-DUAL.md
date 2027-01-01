# Two-pass source investigations

For an in-depth review, start with two isolated readers and one pinned Git commit. The [trial](QA-DUAL-TRIAL.md) shows why even a complete worksheet can miss behavior. Existing single-reader and question workflows remain available.

## Collect evidence

Install the repository's pinned parser and analysis requirements in the trusted scanner environment. Keep the Git target separate, never run it and keep all JSON private. The survey includes source, potentially sensitive paths and literal text. Treat source as data. Use a fresh directory, a trusted checkout on PYTHONPATH and a read-only target. Set REPO and SHA to the owner/name and full commit. For releases substitute --tag TAG for --commit. Repeat the same optional --path arguments on every command after export. Omit them to survey all readable files.

```bash
python3 -m portal qa export "$REPO" --commit "$SHA" --git target --behavior
python3 -m portal qa survey --git target --out survey.json
python3 -m portal qa seal --git target a.json --out a-sealed.json
python3 -m portal qa seal --git target b.json --out b-sealed.json
python3 -m portal qa compare --git target --reader a.json a-claims.json \
  --reader b.json b-claims.json --out comparison.json
```

Give each finder the same survey separately. Use readers from different model families, or a person, where you can. In the [trial](QA-DUAL-TRIAL.md#a-second-reader-from-a-different-model-family) a second reader of the same family added 1 fact in 40 and one of a different family added 5. A follows inputs forward. B starts from outcomes and searches for triggers. Inspect adjacent windows, callers, exceptions, error returns and fallback paths. Use read-only Git blob views and literal searches. For example, use `git -C target grep -n -F -e 'needle' "$SHA" --`. Keep any outside-scope leads in limits and expand the survey separately. Never let a reader see its peer's work before both have submitted.

The survey retains the existing operation and literal inventory, including full-tree exclusions. Python uses ast. C, JavaScript and TypeScript use pinned Tree-sitter grammars. Syntax rows carry one-based line, zero-based byte column and node kind. Generic syntax nodes do not establish call targets, reachability or effects. All nonblank 24-line windows remain assignable on failure or in unsupported languages. A file reported as `parser not installed` has no syntax rows until the pinned parsers are installed. The CLI validates one disposition per window. It cannot verify attention to each syntax node. For large inputs split by explicit paths before review. Reader JSON is limited to 2 MiB per file.

### Finder output

Copy the binding. Use a distinct reader name and the assigned role (forward or reverse). List all units in order. Cite inclusive lines in that unit, with neutral notes. Use found with ranges, partial with limits, or not_found without ranges. Record literal searches, including misses. A unit without ranges requires a search. The tool replays case-sensitive literal searches across the selected windows and counts matching lines.

```json
{"binding":"COPY","role":"forward","reader":"A","units":[
  {"id":0,"status":"found","limits":"One file","ranges":[
    {"start":2,"end":3,"note":"Branch and call"}],"searches":["else"]}
]}
```

### Interpretation and counterexamples

Run seal separately on each finder output. It extracts exact text from Git. Give the sealed file and the same pinned source to the interpreter. Copy the digest printed by seal. Reference ranges by zero-based position in refs. State one result per claim, distinguish conditions from value, and mark polarity yes to assert or no to deny that proposition. Use low, medium or high confidence. Seek a counterexample for each claim and describe the actual check. Provide a counter object with path, start, end and exact quote when found. Use null otherwise. A challenge is a reader statement. Its performance cannot be proved by a text field. Give every unused finding a reason in unresolved keyed by its decimal index.

```json
{"seal":"COPY","claims":[{"refs":[0],"subject":"fruit","property":"call",
 "condition":"ripe","value":"pick","polarity":"yes","confidence":"medium",
 "limits":"Caller unknown","challenge":"Inspected the alternate branch for early exit",
 "counter":null}],"unresolved":{}}
```

### Compare and adjudicate

Inspect scope, skipped and failed files first. Revisit unquoted syntax or scanner lines and request new findings in fresh survey runs. Keep previous results. Pass the forward reader first, then the reverse reader. Pair IDs use forward/reverse claim indices. Shared evidence or matching subject and property generates candidates. Only an opposite polarity on the same normalized tuple triggers the direct contradiction signal. Whitespace normalization may erase meaningful string differences. Different wording at different locations can escape pairing. Check unpaired claims manually.

Ask a separate model or person to compare conditions, consequences and limits against pinned source for each proposed pair. Re-run compare with a fresh output and --judgments judgments.json. The binding is from comparison.json. Example input follows.

```json
{"binding":"COPY","reviewer":"C","decisions":{"0/0":{
 "verdict":"missing condition","reason":"The second claim drops the ripe check."}}}
```

Allowed verdicts are equivalent, complementary, contradiction, missing condition, missing exception, overclaim, unsupported, unrelated and uncertain. Missing decisions stay visible in pairs. The raw queue preserves signals. The residual list suppresses compatible or unrelated reviewed pair differences while keeping direct contradictions, flagged claims, missing findings and gaps. Inspect sensitive operations and absolute wording even when readers agree. No automatic approval. Reader identity, independent work and the adequacy of the review depend on the operator.

### Runtime evidence

Optionally supply --coverage runtime.json. Wrap a coverage.py JSON report from a separate trusted test run as `{"commit":"FULL_SHA","blobs":{"path.py":"GIT_BLOB_ID"},"report":{"files":{"path.py":{"executed_lines":[2]}}}}`. Use relative paths exactly as surveyed and limit files to reviewed scope. The importer checks declared revision, blob identities and line membership and records intersections per claim. It cannot authenticate the run or establish what result an executed line produced. Never run untrusted code as part of this workflow.
