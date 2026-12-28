# Reading and extending the architecture explorer

[SSH Pilot](https://mfat.github.io/software-evidence/architecture/#sshpilot) · [Flickterm](https://mfat.github.io/software-evidence/architecture/#flickterm) · [Inventory JSON](https://mfat.github.io/software-evidence/architecture/inventory.json) · [Publication history](https://mfat.github.io/software-evidence/history/)

Select a project and choose a code path. Each diagram step explains one specific source call, links to the full pinned file and shows a related question or test when available. The diagrams are authored readings of selected code paths. They omit intermediate calls and alternative branches. A visible step does not establish that a particular user or platform traversed it.

Open **Component map** to see a review question for each group of files. Select a count to filter the operation inventory to that component. These prompts never add documentation credit. The same totals are in each revision’s components object in the inventory JSON. Open a row to see the rule that matched, the enclosing function, a file digest, the line range and any explanation. Search by function, API or path. Open the file list above the diagrams to see files without matches and explicit reasons for any skips.

See [automated evidence](AUTOMATION.md) for separate source checks, release tests and review queues. Automatic matches do not increase the authored documentation counts.

## Counting rules

- **All matches** counts distinct call sites in the files read. The same API on two source lines counts twice. A match does not imply unsafe behavior or runtime execution.
- **Documented** requires an annotation in [data/architecture.json](data/architecture.json) at the selected release commit, file path, Git blob ID, line, character column and called symbol. A source file with an explanation for one call can have dozens of undocumented calls.
- **Undocumented** means this portal has no annotation for that exact match. The app or its documentation may explain it elsewhere. Documented plus undocumented equals all release matches.
- **Related test** is a subset of documented calls. The associated question must cite that implementation range and contain test source. The annotation explains the scope. A test source link does not show that the call ran or that its effects were asserted.
- **Needs review** overlaps the other counts. It includes every match in a file whose Git ID differs between revisions, a file missing or unreadable on the other side, computed Python open modes and C opens without an explicit write flag. Check the whole file before deciding whether the match changed. Skipped files are listed separately and never counted as read.
- **Default branch** scans the revision in the live snapshot without carrying over any release explanations. A changed or added file can draw attention to newly introduced operations before the next release.

## Scope and limitations

The [Git reader](portal/inventory_git.py) obtains exact release and branch commits in temporary bare repositories in Actions. It reads Git blobs without checking out the target apps or invoking their build systems. It verifies object identity before parsing. It does not run either app.

| Project | Included | Method |
|---|---|---|
| SSH Pilot | Python under src/sshpilot/ plus run.py, including bundled Python | [Python syntax tree and import aliases](portal/py_inventory.py) |
| Flickterm | C sources and headers under src/ and plugin-api/ | [Tokenized direct calls](portal/c_inventory.py) |

Test and script directories are excluded. Other languages, packaging scripts, generated artifacts outside these roots and third-party components outside the scope are not scanned. Indirect calls, runtime imports, aliases and wrappers can escape detection. Both sides of conditional compilation and inactive Python branches may be counted. Some rules infer meaning from a method name. A descriptor might refer to a stream or a socket. A network match can be local IPC. Component labels are file-name groupings. The inventory cannot prove that all operations were discovered.

The read limits per revision are 4 MiB per file, 96 MiB of source and 12,000 files. Non-regular entries, LFS pointers, unsupported encodings and unreadable syntax are listed with reasons. A release annotation that no longer resolves stops publication.

## Reproduce with local clones

Use Python 3.11 or later, a recent Git and the [publication dependencies](requirements-publish.txt). The clones must include the pinned releases and the observed default-branch commits. Run from the evidence repository.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements-publish.txt
python3 -m portal build --profiles data/publishers.json --out public \
  --sshpilot ../sshpilot --flickterm ../flickterm
python3 -m portal verify --site public --trust --published
python3 -m portal verify --site public --project sshpilot --git ../sshpilot
python3 -m portal verify --site public --project flickterm --git ../flickterm
```

The build uses the snapshot in data/. For fresh observations, run `python3 -m portal refresh` first. A local Git verification re-scans the selected release and compares the resulting call inventory and cited ranges to the site. Without a clone, the site verifier recomputes links, counts, diagrams and checksums from the supplied inventory. Someone controlling the site and its verifier could replace both. Use an independent trusted copy of the tool and a known release revision.

## Add documentation safely

1. Read the pinned implementation in context. In architecture/inventory.json look under projects, the project ID, release and files. Find the path and blob, then select a single call. Use the symbol, line and column verbatim.
2. Add a unique short ID in the project's notes in data/architecture.json. Copy the exact path, blob, symbol, line and column. Add a short label and a plain-language description. Include the relevant condition or limitation.
3. If a question cites the code, add its ID as question. Only add test_scope when the related test is relevant. Explain what the test covers and what it misses. Never infer coverage from a filename alone.
4. To add a diagram, write a named flow with ordered note IDs under steps and the limits of that route under limit. Verify each relationship against the release. Review the diagram and the filter counts after rebuilding.

## Preserve releases and corrections

One active release per project is displayed. Keep the original release records under data/archive/ unchanged. Changes to a question, fix history, declaration, diagram, annotation or release require a new publication. For a new release update the tag, commit, source excerpts, release date, test references and architecture anchors together. Refresh the snapshot. Use a meaningful public correction note and the real publication date.

```sh
python3 -m portal build --out preview --profiles data/publishers.json
python3 -m portal archive --site preview --date YYYY-MM-DD --note "Describe the specific change and supporting evidence"
python3 -m portal build --out docs --profiles data/publishers.json
python3 -m portal verify --site docs --trust
```

Replace the date and note before running. Rebuild the full explorer with both clones and run the production verification above. Commit new archive files, authored data and the offline baseline together. Rebuild the preview before repeating a capture. When the index, declaration and architecture are unchanged, the command adds no entries.

The [archive](portal/archive.py) preserves the original question records, index, release observation and declaration. Publications with architecture notes also retain the diagrams, annotations and exact source links. Each subsequent entry links to the previous publication. Digest-based question URLs continue to work. An answer correction includes old and new digests. Daily observations and full scanner output are rebuilt separately. Save a copy of the published site to keep an exact daily inventory and snapshot. For push events, GitHub Actions blocks deployment if the push modified or deleted any earlier archive entry. Manual and scheduled runs check the current chain without comparing push revisions. Retain an independently trusted digest or Git revision to detect replacement of the entire chain.
