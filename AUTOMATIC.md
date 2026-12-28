# Daily findings for SSH Pilot and Flickterm

[Public results](https://mfat.github.io/software-evidence/automatic/) · [Report JSON](https://mfat.github.io/software-evidence/automatic/report.json) · [Receipt archive](https://github.com/mfat/software-evidence/tree/evidence-history/records) · [Runs](https://github.com/mfat/software-evidence/actions/workflows/evidence-agent.yml)

Once a day, the workflow selects one source call per eligible project and runs the available tests before either model sees the evidence. A separate job reproduces the checks from the release. Only the measured facts can appear as findings. No model can approve a claim. These reports make no security assessment, change no TRUST.md declaration and confer no credit for unrelated code paths.

| Reader label | Evidence required | What remains open |
|---|---|---|
| Behavior tested | Two distinct source checks, each with a discriminating edit, plus a passing fixed driver at the exact allowed release, file, call and driver hashes | Real services, GUI interactions, unsupported platforms and inputs outside the tested cases |
| Source only | Two distinct source checks and successful edited controls, with no fixed driver | Whether the call ever executes and what happens when it does |
| Withheld | The checks were incomplete, conflicting, failed, had no approved interpretation or lacked a second assertion | No conclusion for that attempt |

New [version 2 receipts](portal/automatic.py) list the observation IDs and the position and ID selected by the author. Each ID binds a statement and its line to a release record, a file digest and the matching test. For a source check, that test includes the edited control. The [claim builder](portal/agent_claims.py) derives the wording and scope locally. A fresh job must reproduce the selected result and a second, distinct source check. The site links the statements to the release and receipt. Its open question describes a remaining limit. Existing version 1 receipts keep their original format.

The proposal and review JSON stay pending. Their SHA-256 hashes and the reviewer's recommendation are recorded separately. A reviewer may say the draft is insufficient while a fixed test still measures a specific result. For example, a fake launcher can count how many times a dialog requested a launch. It cannot tell us whether a browser opened. The draft and reviewer explanations are never copied to the site. A suggested experiment written in words never runs.

## Reproduce one result

1. Select **Record JSON** on a card. Save that file as receipt.json. Under **Checks, controls and revisions**, copy the full receipt SHA-256, the evidence revision and the app revision. For an independent reference, compare the digest with the replay job's log and the filename on the data branch. Keep a copy or pin the data branch commit.
2. Use a trusted clone of this repository at the evidence revision. Keep a full application clone containing the indicated commit beside it. Inspect the [source assertions](portal/agent_tests.py), [fixed drivers](portal/agent_behavior.py) and pinned code first. Use Linux, Python 3.12, Git and a C compiler. The fixed tests exercise allowlisted release functions with synthetic data. Check the [local integration requirements](AUTOMATION.md#local-integration-tests) for OpenSSH, sockets, GLib or the private session bus before replaying an integration result.
3. Run the matching command from the evidence repository, replacing SHA256_FROM_THE_RUN with the full digest. No model, original draft, key or external network access is needed for replay.

~~~sh
python3 -B -m portal.automatic_runner replay --receipt receipt.json --git ../sshpilot --sha256 SHA256_FROM_THE_RUN
python3 -B -m portal.automatic_runner replay --receipt receipt.json --git ../flickterm --sha256 SHA256_FROM_THE_RUN
~~~

The command returns zero for a reproduced measurement. Withheld attempts, missing Git objects or mismatches return a nonzero result. Replay checks the identity and relevant code observations. It cannot authenticate the publisher or the model, reproduce a model opinion or tie an installed binary to source. Use the [original artifact instructions](AGENT.md) while the 14-day proposal and review files remain available.

## How publication works

- The [daily workflow](.github/workflows/evidence-agent.yml) starts at 06:17 UTC, on manual requests on main and relevant changes on main. The read-only author and verifier jobs run separately. Each exposes the digest of each app's canonical JSON file.
- The read-only [gate](portal/agent_gate.py) requires matching job digests, project, revision, workflow run and attempt, selected queue record, model identities and release Git objects. It reconstructs both reports including the original source, negative controls and applicable behavior checks. It compares the full canonical results. A changed timestamp elsewhere in the catalog does not invalidate an unchanged selected call. The gate checks each app independently. For example, if Flickterm has no valid review, SSH Pilot can still publish when its two reports and their measurements verify. A missing report, digest mismatch or replay failure withholds that app’s finding. The workflow still flags incomplete work.
- The [receipt rules](portal/automatic.py) select only locally generated labels and observations. The writer gets a bounded, digest-checked JSON batch. It never downloads the agent artifacts, checks out application code or runs a model. Only this separate job requests repository contents write permission. Its [Git writer](portal/automatic_archive.py) targets the evidence-history branch, uses a normal fast-forward push and verifies existing history. It accepts only new digest-named regular JSON files and rejects conflicting duplicates, merges, rewrites within the chain and stale pushes. A matching repeat is a no-op. No app repository or main-branch write is needed.
- After an agent run, [Pages](.github/workflows/pages.yml) uses trusted main and reads the archive as data. It independently replays measurements from pinned Git on a read-only worker before the build. The build requires the same archive tip, reproduces the site and checks the published records. A separate deployment job receives the Pages permission. The final job compares the live index, page and newest records with that build. The regular daily refresh at 04:23 UTC also checks the archive.
- A cancelled run, unavailable catalog, failed Git fetch, missing checkpoint, broken archive or unavailable publisher can prevent any update. Check the workflow history for gaps. A previous result retains its own run date and scope. Repeat attempts are separate events. The rotating queue remains available for investigation. A published observation does not close an open question automatically.

## Operating the archive

Set the evidence repository's Actions variable EVIDENCE_PUBLICATION to **off** to pause new receipts while keeping existing results visible. Disabling either hosted model also stops new publications. External agent files have no upload or automatic publication path.

The public catalog indexes automatic_evidence and pins both the report and page. Each entry provides a receipt_sha256. Download automatic/records/ followed by that digest and .json relative to the site root. Check the digest on the original bytes. Join the record ID and commit to the release inventory. Never infer behavioral coverage from a source-only observation.

Archive commits are retained in Git separately from the short-lived workflow artifacts. The repository owner still controls both branches. Keep independent copies. The checkpoint in data/evidence-history-pin.txt, once bootstrapped, requires that commit in the checked history. Advance it after verifying new data to protect a longer prefix. Before deliberately moving a release pin, preserve and independently check the prior release receipts and list their SHA-256 values one per line in data/automatic-frozen.txt. Historical records can then be displayed with their original scope. Replay them with the linked evidence revision. Never silently change a published driver or remove old observations.

The v0.1.16 update preserves the four earlier Flickterm receipts with [their exact digests](data/automatic-frozen.txt) and the [original release binding](portal/historical.py). Pages replays those against v0.1.13. The current queue and new receipts use v0.1.16. During a release change, a push-triggered agent can wait up to six minutes for the new site to replace a valid earlier release queue. It never falls back to a mismatched release.

## First archived run

[Run 52342309842](https://github.com/mfat/software-evidence/actions/runs/52342309842) produced two independently replayed observations. Both model drafts received an insufficient recommendation. The public findings describe only the fixed test results.

| Pinned release | Observed with synthetic inputs | Original receipt |
|---|---|---|
| SSH Pilot v6.6.10 | HEAD skipped the simulated response body. GET read it once. Both calls supplied a timeout of 15 seconds. | [JSON](https://github.com/mfat/software-evidence/blob/378f17c71920789bedf6b68ed87edcf2ed0362e3/records/8f3db2052daa61d1988b2442e39cf96842feca32fb4e7b405250ebb7462dcbfc.json) |
| Flickterm v0.1.13 | Website requested one launch with plugin details. Close and Website without details requested none. | [JSON](https://github.com/mfat/software-evidence/blob/378f17c71920789bedf6b68ed87edcf2ed0362e3/records/1f5c37b33c9c4a49a7aa59be1c323b272c7228d33e7dd45031892a4df3d977db.json) |

To replay these two specific results, use the [evidence revision from the run](https://github.com/mfat/software-evidence/tree/6e401f5043e3f7fddf919a1a03485e0b8643d804). Run these commands at the root of a clean clone with both neighboring application clones in place and the two output filenames unused. Git reads the exact archived objects. The commands leave the working tree and branch selection unchanged, apart from saving the two new JSON files.

~~~sh
git fetch origin refs/heads/evidence-history
git show 378f17c71920789bedf6b68ed87edcf2ed0362e3:records/8f3db2052daa61d1988b2442e39cf96842feca32fb4e7b405250ebb7462dcbfc.json > sshpilot-receipt.json
git show 378f17c71920789bedf6b68ed87edcf2ed0362e3:records/1f5c37b33c9c4a49a7aa59be1c323b272c7228d33e7dd45031892a4df3d977db.json > flickterm-receipt.json
python3 -B -m portal.automatic_runner replay --git ../sshpilot --receipt sshpilot-receipt.json --sha256 8f3db2052daa61d1988b2442e39cf96842feca32fb4e7b405250ebb7462dcbfc
python3 -B -m portal.automatic_runner replay --git ../flickterm --receipt flickterm-receipt.json --sha256 1f5c37b33c9c4a49a7aa59be1c323b272c7228d33e7dd45031892a4df3d977db
~~~
