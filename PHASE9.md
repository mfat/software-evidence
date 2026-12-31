# Phase 9 · Call resolution and attribution

The [before](evidence/discovery-v3.json) and [after](evidence/discovery-v4.json) runs use the same tagged releases. A covered operation has at least one candidate path from a recognized trigger. Each operation counts once even with many paths. These counts measure source attribution. They cannot establish runtime reachability, test coverage or safe behavior.

| Release | Before | After | Gain | Still without a trigger |
|---|---:|---:|---:|---:|
| [SSH Pilot 6.6.10](https://github.com/mfat/sshpilot/tree/82532a45b280146a6ce8b776a6fdc1264e6a3da6) | 995/4,904 (20.3%) | 1,712 (34.9%) | 717 | 3,192 |
| [Flickterm 0.1.16](https://github.com/mfat/flickterm/tree/c929f518856c4e64c796c62dd1f15f86a2a18e50) | 35/471 (7.4%) | 171 (36.3%) | 136 | 300 |
| [TVHplayer 4.9.1](https://github.com/mfat/tvhplayer/tree/5818ee75733b5bfac6067703a5ca33d0771932ba) | 60/404 (14.9%) | 102 (25.2%) | 42 | 302 |
| Combined | 1,090/5,779 (18.9%) | 1,985 (34.3%) | 895 | 3,794 |

The gain is 15.5 percentage points using unrounded counts. The [comparison](evidence/phase9-comparison.json) checks path, line, spelling, category, owner and call ordinal because snapshot IDs change with the adapter. No operation lost all its triggers. There were 3,690 path witnesses and no traversal limits reached. Unrecognized triggers and missing edges can still hide paths.

## Accuracy checks

| Project | Correct decisions on eight selected sites | Correct internal links / expected | Correct registration targets on the existing sample |
|---|---:|---:|---:|
| SSH Pilot | 4 → 8 | 3/7 → 7/7 | 4/12 → 4/12 |
| Flickterm | 2 → 8 | 0/6 → 6/6 | 5/14 → 8/14 |
| TVHplayer | 5 → 8 | 3/6 → 6/6 | 5/8 → 5/8 |

- The [24 sites](tools/semantic_benchmark.py) were selected to exercise specific rules. Each decision compares the target file name and qualified symbol or expects no internal target. One label was corrected for both runs after source inspection. SSH Pilot's [quit call](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/main.py#L488) has a [local override](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/main.py#L2132). [Before](evidence/phase9-before.json) and [after](evidence/phase9-after.json) show 11/24 and 24/24. Precision on emitted links was 6/6 and 19/19. The gain came from recovering missed targets. These development cases cannot estimate overall accuracy.
- On the unchanged six-file registration sample, [before](evidence/control-sample-v3.json) and [after](evidence/control-sample-v4.json) show 14 → 17 correct targets, 15 → 12 missed registrations, five unresolved, zero wrong links and one extra registration in both runs. Counting recognized registrations including unresolved ones gives 19 → 22 of 34. The held-out files gained two correct targets, both in Flickterm.
- A separate manual check of the first six new links per project ordered by SHA-256 of the Python representation of (path, line, spelling) found source support for 18/18. See the inspect arrays in the comparison. This post-run check samples emitted links only. It cannot detect omissions or validate entire paths.

## Nine changes in review/4

The [scanner](portal/review_scan.py) runs the [semantic pass](portal/review_semantics.py) over inert source before [graph construction](portal/review_graph.py). The reader labels inferred calls and probable libraries. All rules are deterministic. No model or target application runs.

1. Python AST and symtable resolve constructor candidates to explicit initializers. Package and script fallback imports must converge on one indexed definition.
2. Simple constructor assignments supply local and instance attribute types. Conflicting receiver types stay unknown. This is flow-insensitive across methods.
3. Direct methods, lexical self references, single-base inheritance and zero-argument super calls use exact call spans. Multiple-base fallback and dynamic overrides remain uncertain.
4. Portable C links require a common directly quoted header, matching declaration spelling and unique candidate non-static definition. The separate libclang resolver below uses compiler symbol identities across translation units.
5. GTK, GLib and Qt registrations, selected overrides and C lifecycle assignments supply candidate triggers. Framework naming rules can match unrelated code.
6. A wrapper passing a positional parameter to connect can expose the caller's callback as an entry. General higher-order propagation and arbitrary keyword forwarding remain open.
7. Selected asyncio, executor, timer, thread and GLib scheduling patterns identify callbacks. Scheduling supplies no ordering or execution guarantee.
8. The optional [profile](data/reviews/sshpilot.json) binds a client definition and call line to a dispatcher mapping line, handler and literal operation key. Both endpoints must match. See the [request](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/api/daemon_client.py#L2064) and [dispatcher](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/daemon/dispatch.py#L919). The reader displays the declared transition separately. It adds no executable edge or attribution credit.
9. Selected imported Python standard library, GI and Qt calls are marked probable external and excluded from internal gaps. This does not resolve calls or drop operations. Other dependencies and native library calls can remain unknown. SSH Pilot's wildcard re-export in file_manager/sftp_protocol.py skipped the semantic pass.

## Replay

Follow [the build guide](DISCOVERY.md#repeat-the-checks). Build the old site in a separate checkout of [edd705b](https://github.com/mfat/software-evidence/tree/edd705b2168f29a4aacfefe319d854c5d029c648) with its own inputs and generator. Use the current tools on both outputs.

```bash
python3 -m tools.semantic_benchmark ../old-site
python3 -m tools.semantic_benchmark preview
python3 -m tools.compare_semantics ../old-site preview
python3 -m tools.check_discovery preview
```

For the optional Flickterm check use a disposable worker with trusted headers, Python libclang 18.1.1, Clang 19 resource headers and GTK, libadwaita, libpeas and GLib development headers. The checker uses virtual project files, filters preprocessing directives and ignores project build commands. Filtering alone is not isolation. Supply absolute include directories for the worker. Header versions and preprocessor choices affect results.

```bash
python3 -m tools.clang_calls ../flickterm preview/flickterm/report.json \
  "$RESOURCE_INCLUDE" $(pkg-config --cflags-only-I libadwaita-1 libpeas-2 gio-unix-2.0 | sed 's/-I//g') \
  "$MULTIARCH_INCLUDE" --project-dir plugin-api --project-dir src \
  --define HAVE_PLUGINS=1 --define 'PACKAGE_VERSION="trial"' > clang.json
python3 -m tools.compare_clang preview/flickterm/report.json clang.json
```

[Clang comparison](evidence/phase9-clang.json) groups 380 calls into 379 distinct path, line and spelling combinations. Of 246 portable sites, 211 overlapped and agreed on destination path and definition line. There were 35 portable-only and 168 Clang-only sites. There were 57 error diagnostics across translation units. Treat the compiler results as partial corroboration. The default report excludes Clang-only links. Next, reproduce the exact build headers and flags and evaluate those links before promoting them.
