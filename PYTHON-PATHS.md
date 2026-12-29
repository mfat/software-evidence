# Trace one Python argument across files

Does the filename supplied to `run` reach the first argument of `open`? Three versions of the same example give different answers.

| Source change | Observed answer | Why |
| --- | --- | --- |
| [Return the input](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/04/paths.py#L2) | Reaches | [The caller](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/04/entry.py#L5-L7) passes the returned value to [the file reader](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/04/archive.py#L1-L2). |
| [Return a fixed name](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/05/paths.py#L2) | Does not reach | The helper accepts the original filename but always returns a literal. |
| [Choose using a flag](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/06/paths.py#L2-L4) | Unresolved | The tracer stops at the condition. Either return could supply the filename. |

The tracer reads Python syntax from Git. It does not import or run the application. A source path alone cannot tell you whether the call ran, a file opened, data was disclosed or an application is safe.

## Run one question

Use Python 3.12 and Git in a full clone of this repository. This example reads the [question](examples/path-question.json) and the Python files from the selected directory at the original fixture commit.

```sh
python3 -B -S -m portal projects trace --git . --repo mfat/software-evidence --commit 94f8b151cf61fbe8ef7050c7c0d786c25289e2e4 --root fixtures/python-paths/v1/04 --query examples/path-question.json
```

For another repository give `--git` its local clone, `--repo` its GitHub owner and name, `--commit` its full 40-character commit ID and `--root` one import root relative to the repository. The default root is `.`. The command reads committed blobs even when the working copy differs. The repository name supplies the links. Verify that the clone belongs to that repository before sharing results. The command makes no network requests.

Give `--query` a JSON file with three fields.

```json
{
  "source": ["entry.py", 5, 9, "path"],
  "use": ["archive.py", 2, 12, "open"],
  "argument": 0
}
```

- `source` points to the parameter as declared, `use` to the called name. Each uses a path relative to the import root, a one-based line, a one-based character column and the exact source text. The tracer checks both locations before following any calls.
- `argument` is a zero-based positional index. In `logging.info("%s %s", left, right)`, the format string is 0 and `right` is 2.
- Read `answer.result` in the JSON. `reaches` includes the ordered steps in `answer.path`. `does_not_reach` gives the reason and decisive location in `answer.boundary`. `unresolved` names the stopping point and leaves the path empty. Neither an unresolved answer nor a failed command counts as a negative.
- Each path step gives a role, file, line and column. Match it by position to `links.path` for a commit-pinned source link. Import lines provide binding context. They do not by themselves establish a route. The output includes hashes of the selected Python files and tracer. It omits raw statement excerpts. Review the filenames, question and repository name before sharing.
- Exit 0 means a result is available, including an unresolved result. An invalid question, unreadable source, unsupported module structure or unavailable commit can stop the command with a nonzero exit.

## Two release examples

[Download and replay](PROJECTS.md#follow-a-value-across-files) · [Saved comparison](evidence/milestone-2c.json) · [Questions](data/paths/) · [Reader check](tools/check_paths.py) · [Edit tests](tests/test_project_paths.py)

- **[SSH Pilot v6.6.10](https://mfat.github.io/software-evidence/projects/sshpilot/path.html).** The [download caller](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/daemon/transfer_runtime.py#L151-L153) passes `local_dst` to [replace_local_file](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/platform/fs.py#L39-L51). That function calls `os.replace(source, destination)`. The value reaches the second argument. This says nothing about whether a file was actually replaced or the destination was appropriate.
- **[TVHplayer v4.9.1](https://mfat.github.io/software-evidence/projects/tvhplayer/path.html).** [The playlist check](https://github.com/mfat/tvhplayer/blob/5818ee75733b5bfac6067703a5ca33d0771932ba/tvhplayer/core/playlist.py#L509-L513) passes `url` to [is_hls](https://github.com/mfat/tvhplayer/blob/5818ee75733b5bfac6067703a5ca33d0771932ba/tvhplayer/core/ffmpeg_starter.py#L125-L127). Its first argument reaches `urllib.parse.urlsplit`. The trace stops before the parser result is used. It gives no evidence of a network request.

A maintainer selects the start and end of each question. The same tracer discovers the intermediate calls from source in both projects. An agent can download the ordered steps and a reader can follow the numbered citations. The publication checks the two views against one another before deployment and replays the public downloads afterward.

## Supported paths and limits

The [tracer](portal/py_paths.py) follows direct positional calls among plain top-level synchronous functions. It resolves explicit imports and regular package-relative imports, follows name copies and helper returns, and handles replacement with literals. It distinguishes module identity and argument position. It recognizes the built-in `open`, `logging.info`, `os.replace` and `urllib.parse.urlsplit`. It tracks where a value came from even if an unrelated literal has the same text.

The model assumes ordinary lexical bindings within the selected Python files. It parses package initializers without executing them or following re-exports. Other classes and simple module assignments can reserve names without supplying callable targets. A local module shadowing a supported library within the scanned root can prevent a match. External packages and runtime changes to bindings remain outside the model.

A conditional can precede the call if it cannot rebind the tracked names or exit and contains only supported statements and calls such as `os.path.exists` and `os.chmod`. These calls can still fail. For a direct return inside a try block with constant fallbacks, the tracer may inspect an argument within the attempted call. It does not infer a return value across the exception handlers. A chain such as `urlsplit(url).path.lower()` can establish the parser input only.

The tracer stops on unsupported decisions, dynamic dispatch, repeated visits to the same target, more than 32 active functions or more than 4,096 visited statements. It does not model decorators on traced functions, mutation, loops, recursion, keyword binding or general transformations. A negative is scoped to this question and the modeled calls. Other arguments, callers and routes may behave differently.

## Twelve frozen questions

[Source model](fixtures/python-paths/v1/) · [Original questions](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/queries.json) · [Original key](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/expected.json) · [Observed JSON](evidence/milestone-2b.json) · [Scoring code](tools/path_trials.py)

Both scans matched every field of all 12 answers. A match on an unresolved example means the tracer stopped at the right source location. The links below identify the selected use or the decisive statement at the original commit.

| Case | Expected | Observed | Source detail |
| --- | --- | --- | --- |
| 01 | Reaches | Reaches | [An imported helper receives the title](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/01/view.py#L5) |
| 02 | Does not reach | Does not reach | [The title is replaced before the call](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/02/entry.py#L5) |
| 03 | Unresolved | Unresolved | [The callback result is unknown](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/03/entry.py#L5) |
| 04 | Reaches | Reaches | [A returned filename crosses three files](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/04/archive.py#L2) |
| 05 | Does not reach | Does not reach | [A literal replaces the input](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/05/paths.py#L2) |
| 06 | Unresolved | Unresolved | [The helper branches on a flag](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/06/paths.py#L2) |
| 07 | Reaches | Reaches | [The alias selects the panel](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/07/ui/panel.py#L5) |
| 08 | Does not reach | Does not reach | [An identically named preview function receives the title](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/08/ui/entry.py#L7) |
| 09 | Unresolved | Unresolved | [The function name is selected at runtime](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/09/ui/entry.py#L5) |
| 10 | Reaches | Reaches | [A saved copy reaches the right slot](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/10/view.py#L5) |
| 11 | Does not reach | Does not reach | [Only the left slot receives the original value](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/11/entry.py#L7) |
| 12 | Unresolved | Unresolved | [A variable selects a tuple member](https://github.com/mfat/software-evidence/blob/94f8b151cf61fbe8ef7050c7c0d786c25289e2e4/fixtures/python-paths/v1/12/entry.py#L6) |

## Repeat the comparison

```sh
python3 -B -S -m tools.path_trials
python3 -B -S -m tools.path_trials --check evidence/milestone-2b.json
```

The first command starts two fresh Python processes in opposite case orders. Each sends only the Python blobs in one root and one question to the tracer. The parent compares canonical output bytes before reading the answer key. It then verifies the frozen directory digest, every result, all path steps, imports, boundary locations, source hashes and GitHub links. A discrepancy fails the command and stops the reference publication.

The second command also checks the complete saved report byte for byte. Use the [milestone's tested revision](ROADMAP.md#2b-evidence--29-december-2026) for exact replay because a change to tracer code changes its digest. Use `--out NEW.json` for a new report. Only these fixed synthetic trials include verbatim source excerpts. Agreement measures repeatability on this set. Both processes use the same implementation.
