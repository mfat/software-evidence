# Rehearse a software-evidence release

The candidate is the exact Git commit under test. For this rehearsal use the revision that added the delayed-publication test. The first candidate stopped too soon during a manual deployment. The source, generator, archived measurements, release pins, validator, schema, workflow action revisions and [Python wheel hashes](../../requirements-rehearsal.txt) travel together. Keep that commit on the default branch for all three [publication events](https://github.com/mfat/software-evidence/actions/workflows/pages.yml).

## Reproduce the fixed output

From a trusted full checkout on Linux x86-64 with Git, Docker, Python 3.12 and pip, run the following command on two separate clean machines.

```sh
git rev-parse HEAD
bash tools/rebuild_candidate.sh
```

The [wrapper](../../tools/rebuild_candidate.sh) exports the commit with Git, downloads only hash-checked wheels and uses the same [digest-pinned Python image](../../portal/behavior_container.py) as the portable worker. Each build installs from local wheels inside a fresh container with a read-only checkout, no network and no application execution. The [builder](../../tools/frozen_build.py) checks installed versions, uses the saved snapshot, configured profiles and release history, then verifies the generated site, reference declarations and all three retained release manifests.

Compare the two `REBUILD` records and receipt hashes. The [saved inventory](frozen.sha256) has 80 entries and SHA-256 `7066484cac72cdcd3dc3420c238ff34a2a60f6247b464b9958f8e57cf6eca04e`. It includes the empty Pages marker. Both builds must reproduce every line in order. This frozen output covers the offline generator. Live observations, application tests, run IDs and current branch commits belong to each publication separately.

## Repeat the checks

For a local check with the same Python packages, use a fresh checkout at the candidate, activate a clean Python 3.12 virtual environment on Linux x86-64 and run

```sh
python3 -m pip install --require-hashes --only-binary=:all: -r requirements-rehearsal.txt
python3 -m pip check
python3 -B -m tools.frozen_build
python3 -B -m unittest discover -v
python3 -B -S -m tools.path_trials
python3 -B -m tools.declaration_trial
python3 -B -m evidence.replay_5a
```

The [input tests](../../tests/test_rehearsal_inputs.py) use a disposable tagged repository, a marker that would be created if the module ran, inert markup and synthetic private values. They check escaped HTML, encoded links, errors and the published files. Invalid source roots and unknown private publisher fields must fail while preserving the previous output. The [combined verification tests](../../tests/test_check_combined.py) exercise altered bytes, malformed paths, redirects, size limits and incomplete downloads. These examples cover the tested cases only.

## Confirm all three events

1. Record the candidate SHA and the run ID and attempt for the push. Request a manual publication on that same main revision. Wait for a scheduled publication with that SHA. A retry retains its original event type. A follow-up from a separate workflow does not count as a scheduled publication.
2. For each event, compare both frozen receipts. The [workflow](../../.github/workflows/pages.yml) blocks publication on disagreement. It also runs the earlier checks, including the isolated workers, source and path replay, release history, backup recovery, onboarding and the optional declaration trial. The dated 5A example runs from its original checkout.
3. Save the build's `combined=` value before deployment. Download the separate `manifests-RUN-ATTEMPT` artifact while it is available. It contains the frozen inventory, wheel lock and live inventory. Retain the digests outside the site. Each publication can differ from the last, including when all source commits are identical.
4. Require a successful deployment, the `COMBINED` receipt in the source verification job, the other live checks, both backup restorations and the two fresh replay jobs. The combined checker verifies the root inventory against the saved digest, checks four known empty build markers in the inventory and downloads all public entries. Its count includes the inventory itself. Never count a missing or failed check as a pass. The combined check starts after the live comparison. If a file is unavailable or its digest differs, the verifier discards the pass and retries up to five times with increasing waits, starting at the root digest each time. Invalid inventories, redirects and size violations stop the check immediately.

For a still-current deployment, supply the digest and run identifiers retained from the build.

```sh
python3 -B -S -m tools.check_combined --base https://mfat.github.io/software-evidence/ \
  --expected "$COMBINED" --refresh "$RUN_ID-$ATTEMPT"
```

All runners share the same publisher. The hosted runner OS, Git, Docker and native application test packages can change. The frozen rebuild uses its own pinned userspace and Python dependencies. This exercise does not establish an independent witness, reproduce every native application environment or authorize a release.

## Check the retained receipts offline

From the repository root on the evidence branch, run

```sh
python3 -B -S -m evidence.replay_5b
python3 -B -m unittest tests.test_replay_5b
```

The [record](../milestone-5b.json) lists the candidate, event types, job IDs, matching rebuild receipts, archive digests and live results. The checker parses each saved inventory, compares its digest to both recorded checks and counts public entries. It exits with status 1 while an event is pending. It checks internal consistency only. Check the linked Actions runs for event identity, candidate revision and actual execution. The downloaded archives were checked separately against their upload digests. Their contents include the retained inventories and the candidate's frozen manifest and dependency lock.
