# Scanners

Everything that inspects code for Software Evidence is called a **scanner**. There are three kinds, and a page always says which one produced what.

- A **static scanner** is a program with fixed rules and no AI. It reads code as text and reports **call sites**: a file, a line and a kind of call. A call site is a line where the code writes a call, such as opening a network connection. It shows where the call is written, not that it ever runs. It explains nothing and never runs the code. Label: **Static scanner**.
- An **AI scanner** is an AI model, such as Claude or Codex. It writes **statements** about the code and quotes the lines behind them. Label: **AI scanner · name**. Anything written by AI always carries this label.
- A **runtime scanner** runs the program in a locked-down container and reports **observations**: what it tried to do on that one run. It is the only scanner that runs the project's code. Label: **Runtime scanner · name**.

A **person** can also write statements. Label: **Person · name**.

No scanner finds everything. [When a scanner misses something](#when-a-scanner-misses-something) lists every way to close a gap.

Every scanner is optional. You choose them in one settings file.

## Choose scanners

Put `evidence.toml` next to `request.json`. Start from [the example](examples/evidence.toml). Without the file, every built-in static scanner runs and no AI scanner is configured.

```toml
[static_scanners]
use = ["python", "c"]                    # leave out to run all, [] to run none
extra = ["examples.scanners.go_calls"]   # further static scanners, by Python module name

[[ai_scanners]]
name = "claude"
program = "claude"           # claude, codex or custom
model = "opus"
effort = "high"
max_turns = 60
run = "launch"               # the tool starts it. "manual" means you run it

[[ai_scanners]]
name = "codex"
program = "codex"
model = "gpt-6"
run = "manual"

[[people]]
name = "ada"
```

```sh
python3 -m portal qa scanners                        # what is on, what is off
python3 -m portal qa check --static-scanner python   # one static scanner for this run
python3 -m portal qa check --no-static-scanners      # AI scanners and people only
```

The report lists every static scanner, whether it ran, how many files it read and how many failed. A review page says so when a static scanner was switched off or covers none of the project's file types. It never shows "nothing further found" when no static scanner ran.

| Built-in static scanner | Files | What it finds |
|---|---|---|
| python | .py | Calls, read with the standard `ast` module |
| c | .c .h | Named C API calls in function bodies |
| javascript | .js .jsx .cjs .mjs | Node core API calls |
| typescript | .ts .tsx .cts .mts | Node core API calls |

## Check a published review

A publisher chooses the scanners, the statements to show and the moment of publication. You do not have to take that on trust. From your own copy of this tool and a clone you fetched yourself:

```sh
python3 -m portal qa audit report.json --git CLONE
python3 -m portal qa audit report.json --git CLONE --response response.json
```

The check reads no settings file, least of all one from the project. It repeats the review with every built-in static scanner on and lists each difference: a static scanner the publisher switched off, call sites missing from the published numbers, a quote that is not in that version, a changed question list, and, when you have the original reply, statements that were left out. It also lists later release tags in your clone. It exits with status 2 when anything differs.

It also checks which version of the tool made the review. See [Which tool made a review](#which-tool-made-a-review).

It cannot tell whether other AI scans were run and left unpublished, and it does not judge whether statements are right. Reviewer names stay self-reported. For both, run your own AI scanner.

Every review page has a section **What ran and how complete this is**. It lists each scanner as on, off or on with nothing to read, then the counts behind the review: files read, files no static scanner covers, call sites found, call sites no statement quotes, [reported call sites](#4-report-a-call-site), statements shown and left out. The list of reviews, `brief.json`, `catalog.json` and `diff.json` carry the same scanner list.

## When a scanner misses something

A review page counts its own gaps under **What ran and how complete this is**. Four counts matter here: files no static scanner covers, files a static scanner failed on, call sites that no statement quotes, and whether runtime scanners ran. Each gap has its own fix. None of them makes a review provably complete, and a page never says it is.

| What is missing | Why | Fix |
|---|---|---|
| Call sites in a whole language or file type | No static scanner reads those files | [Add a static scanner](#1-add-a-static-scanner) |
| One kind of call in a language that is covered | The static scanner has no rule for it | [Add a static scanner](#1-add-a-static-scanner) with that rule, or [report the call site](#4-report-a-call-site) |
| An explanation of a call site | No statement quotes the line | [Run another AI scanner or ask a person](#2-run-another-ai-scanner-or-ask-a-person) |
| Behaviour that is not written as a plain call | Code built at run time, loaded plugins, downloaded code | [Run it](#3-run-the-program) |
| A single line nobody's rules found | Rules are fixed, code is not | [Report the call site](#4-report-a-call-site) |

### 1. Add a static scanner

Write one Python module with the missing rules and list it under `extra` in `evidence.toml`. It can read a new file type or add rules for a type a built-in static scanner already reads. See [Write a static scanner](#write-a-static-scanner). This is the strongest fix: the rule runs on every file and every later version, and anyone can repeat it. `qa audit` cannot repeat an added static scanner the reviewer does not have, and says so.

### 2. Run another AI scanner or ask a person

A static scanner reports where a call is written and explains nothing. Statements come from AI scanners and people.

- Add a second `[[ai_scanners]]` entry and pass its reply with `qa build --second`. Both are shown side by side.
- Prefer an agent that reads the whole tree (`claude`, `codex`, your own agent). The `api` kind sees only short excerpts the tool picks.
- Add a `[[people]]` entry. `qa scan` writes that person's instructions, and their reply is labelled **Person · name**.

The page lists what is still open under **Where there is more to check**.

### 3. Run the program

`python3 -m portal qa runtime --git CLONE` runs the install step and a short start of the program in a locked-down container. Set your own start command with `launch = [...]` so the run reaches the part you care about. See [Runtime scanners](#runtime-scanners). One run shows one path. Code that did not run was not seen.

### 4. Report a call site

An AI scanner or a person points at one line that no static scanner found:

```sh
python3 -m portal qa report-site OWNER/REPO src/net.go:41 network --git CLONE \
    --name claude --model opus --note "Opens a TCP connection to the update server."
python3 -m portal qa report-site OWNER/REPO src/run.go:12 process --git CLONE --name ada --person --out ada.json
python3 -m portal qa build response.json --git CLONE --reported reported.json --reported ada.json
```

`report-site` copies the text of the line from the pinned commit and writes or extends `reported.json`. One file holds one reporter. Without `--person` the reporter is labelled as an AI scanner. The category is one of the fixed categories listed under [Write a static scanner](#write-a-static-scanner).

What the tool checks: the file is in this version and the line reads exactly as quoted. A line that fails is left out, counted, and makes `qa build` exit with status 2.

What the tool does not check: that the line is the kind of call it is said to be. A comment that reads as quoted is accepted. So a reported call site

- keeps the label of whoever reported it, **AI scanner · name** or **Person · name**,
- is listed in its own section, **Call sites reported by an AI scanner or a person**, and counted apart from the call sites static scanners found. The static scanners' numbers do not change,
- shows whether a static scanner also found that line and whether a statement quotes it.

`report.json` carries the list under `reported`, `brief.json` under `reported_call_sites`. `qa audit` checks every reported line again in the reviewer's own clone and reports a changed quote as a difference. It cannot tell which reported lines a publisher left out.

The file, when an agent writes it directly:

```json
{"schema": "software-evidence/reported-call-sites/1", "repo": "OWNER/REPO", "commit": "FULL_COMMIT_ID",
 "reporter": {"name": "claude", "kind": "model", "version": "opus"},
 "call_sites": [{"path": "src/net.go", "line": 41, "text": "\tconn, err := net.Dial(\"tcp\", host)",
                 "category": "network", "note": "Opens a TCP connection to the update server."}]}
```

`text` is the whole line without its line ending, indentation included. `kind` is `model` or `human`. `note` and `version` are optional. At most 500 call sites per file.

**In a hosted build.** Your own agent commits the file as `.github/software-evidence/reported-NAME.json`, where NAME is its `[[ai_scanners]]` name. `portal qa auto` uses it when the code is unchanged since the commit it names, and always labels it as an AI scanner. Otherwise the page lists it as **Reported call sites not used** with the reason. The agent instructions on the setup page include this step.

A reported call site that keeps coming back is a missing rule. Turn it into a static scanner rule, which is path 1.

## Runtime scanners

Reading code shows where something could happen. Running it shows what did happen on one run. Runtime scanners are the only place where this tool runs the code of the project it reviews, and only when you ask:

```sh
python3 -m portal qa runtime --git CLONE                 # writes runtime.json for the version in request.json
python3 -m portal qa runtime --git CLONE --only install  # one runtime scanner
python3 -m portal qa build response.json --git CLONE --runtime runtime.json   # show it on the review page
```

It needs Docker or Podman. Without one it stops and runs nothing. It never runs the code directly on your computer.

| Runtime scanner | What it runs |
|---|---|
| install | The project's own install step. For Python, the build of the project itself (`pip install` with no downloads). For Node, the `preinstall`, `install`, `postinstall` and `prepare` scripts in `package.json` |
| launch | The program, for a short time. For Python: the window program the project declares, else the command named like the project, else the first one it declares. For Node: `bin` or the `start` script in `package.json`. Or the command you set |

**What is recorded.** Programs it started, internet and socket connections it tried, names it tried to look up, ports it opened, files it created, changed or deleted outside its own folders, what it looked for in the home folder, and whether it opened one of the planted decoy secrets (fake SSH keys, cloud and registry passwords). The recorder is `strace`. What the program prints is not kept, with one exception: when a command ends with an error, its last printed lines are shown as the program's own words, to explain why it stopped.

**How it is locked down.** The tool chooses every limit and nothing in the project can change them.

- The internet is cut off (`--network=none`). Attempts are recorded and fail.
- The container shares no folder with your computer and receives no password or token. The pinned version goes in as an archive of the commit. The one shared file is a read-only resolver setting that the tool writes itself, so a looked-up name can be recorded while nothing answers.
- The program runs as an ordinary user without special rights. The system folders are read-only. Memory, processes and time are limited.
- The recording is kept where the program cannot reach it.
- The same tooling is first run on an empty project. Whatever it does there too is removed, so what remains belongs to this project.

**Dependencies.** With the internet cut off, the project's dependencies cannot be downloaded while its code runs. For Python, dependencies declared as a plain name and version are put in the container beforehand as ready-made packages, which runs no code. Anything else (a URL, a condition, a pip option) is skipped and counted. A step that still misses a dependency ends with an error and the page says so.

**Window programs.** When the declared dependencies name a window toolkit (PyGObject, PyQt, PySide and a few others), or you set `screen = true`, the container also gets a pretend screen (Xvfb), a message bus and the GTK and Qt system parts. The window can then open. Nobody clicks or types, so only what the program does by itself after starting is seen. An empty window of the same toolkit is the control.

**What it does not show.** Only this one run was seen. Code on a path that did not run was not seen. A program can notice it is being watched. Without a screen, a window program stops early. "Nothing recorded" never means "it cannot happen".

Settings, in `evidence.toml`:

```toml
[runtime_scanners]
use = ["install", "launch"]     # leave out for both, [] for none
engine = "docker"               # or "podman". Leave out to use the first one installed
launch = ["myapp", "--help"]    # your own start command instead of the detected one
install_seconds = 300
launch_seconds = 20
prefetch = true                 # put plain declared Python dependencies in the container beforehand
screen = true                   # a pretend screen for a window program. Leave out to decide from the dependencies
```

A review page lists each runtime scanner as on, off or on with nothing to run, and says **Not run** when there is no runtime report. Observations appear under **What it did when it was run**, each labelled as seen on one run. `qa audit` does not run the program. It tells the reviewer to repeat `qa runtime` and compare the kinds of behaviour, because runs can differ.

On the published site, [a separate job](DEPLOY.md) runs both runtime scanners on every selected review. That job cannot change the site. The build shows a report only when it names exactly the reviewed version.

[A workflow](.github/workflows/runtime-scanner.yml) runs both runtime scanners for real on made-up projects that misbehave on purpose and checks that each action is recorded: `python3 -m tools.check_runtime`.

## Which tool made a review

A developer who hosts reviews also holds a copy of this tool and could change it. So every review report, `brief.json` and `catalog.json` carry a `tool` entry, and every review page shows it under **The tool that made this page**.

| Field | Meaning |
|---|---|
| `sha256` | Fingerprint of the tool's files: the name and content of every file under `portal/` and `handbook/` |
| `release` | The official release with exactly these files, or `null` |
| `commit` | The tool commit that was checked out, given only when no tool file differed from it. Otherwise `null` |

```sh
python3 -m portal tool show     # fingerprint, release and commit of your own copy
```

Official releases are listed in [data/tool/releases.json](data/tool/releases.json) and tagged `tool-VERSION` in this repository. Get your copy from [the official repository](https://github.com/mfat/software-evidence), not from the publisher.

The entry is the publisher's own statement. A changed copy could write any value, so a page never calls it verified. `qa audit` checks it from your copy and reports one of these:

| Result | Meaning |
|---|---|
| States official release N | The fingerprint is in your copy's release list |
| States the unreleased tool at commit X | Your copy has that commit and its files have this fingerprint |
| The tool was changed | The fingerprint does not match the commit or release it names. Counts as a difference |
| Changed or unknown version | No release and no commit. Counts as a difference |
| Cannot check | The report has no entry, or names a commit your copy lacks. Fetch the full history and repeat |

The audit also prints which version your own copy is. A matching fingerprint shows only that the publisher named an official version. Whether the published numbers and quotes are right is settled by the rest of the audit, which repeats the review with your copy. A signed statement from the build service that says which tool version produced a site is planned and not built yet.

Maintainers list a release with `python3 -m portal tool release VERSION` and commit the list. [A workflow](.github/workflows/tool-release-tags.yml) then creates the tag `tool-VERSION` on the first commit that lists the release with exactly those files. It never moves a tag.

## AI scanner settings

| Setting | Meaning |
|---|---|
| `name` | Short lower-case name. It appears in the label |
| `run` | `manual` (default) or `launch` |
| `program` | `claude`, `codex`, `custom` or `api` |
| `model` | The model name passed to the program and shown in the label |
| `effort`, `max_turns` | For `claude` only, passed as `--effort` and `--max-turns` |
| `args` | Further arguments, passed as written. Use this for any other setting |
| `command` | For `custom`: the whole command as a list, with `{prompt}` and optionally `{model}` |
| `timeout` | Seconds before a launched AI scanner is stopped. Default 1800 |
| `note` | Free text shown with the label |

| `provider` | For `api`: `groq`, `openrouter`, `openai` or `anthropic` |
| `base_url` | For `api`, in place of `provider`: the https address of another service that speaks the OpenAI chat format |
| `key_env` | For `api`: the environment variable that holds the key. Each provider has a default |

A person takes `name` and `note` only.

```sh
python3 -m portal qa export OWNER/REPO --git target --tag TAG
python3 -m portal qa scan --git target            # writes scans/NAME/HOWTO.md for each AI scanner and person
python3 -m portal qa scan --git target --launch   # also starts AI scanners set to launch
python3 -m portal qa build scans/claude/response.json --second scans/codex/response.json --git target
```

**Manual.** `scans/NAME/HOWTO.md` holds the prompt and, for a known program, the exact command. Run it yourself and save the reply as `scans/NAME/response.json`.

**Launch.** The tool exports the pinned commit into a throwaway folder with no `.git`, adds the request as `SOFTWARE_EVIDENCE_REQUEST.json`, and starts the program there.

- `claude` runs as `claude -p PROMPT --tools Read,Grep,Glob --allowedTools Read,Grep,Glob`, so it can read and search and has no shell.
- `codex` runs as `codex exec --sandbox read-only`.
- `custom` runs exactly the command you wrote. Its limits are yours to set.

The program's output is untrusted text. It must be one JSON reply to this request. The tool then writes the label itself from your settings, so a program it started is always labelled as an AI scanner and cannot call itself a person. `run.json` records the command, the exit status and the time taken. The ordinary quote check still decides what a page shows.

- `api` starts no program. The tool itself sends the requests. See [An AI scanner over the network](#an-ai-scanner-over-the-network).

Limits. For `claude`, `codex` and `custom` the tool does not hold keys or log in. The program uses your own sign-in. The code being read can contain text that tries to steer an AI model. Read-only tools limit what a steered AI scanner can do, and they do not make its statements right. Launching was tested with a stand-in program. It has not been run here against real Claude Code or Codex.

## An AI scanner over the network

`program = "api"` is for places with no agent installed, such as a hosted build, and for models with a small free allowance.

```toml
[[ai_scanners]]
name = "ai-service"
program = "api"
provider = "groq"            # or openrouter, openai, anthropic
model = "openai/gpt-oss-120b"
run = "launch"
```

| Provider | Key is read from | Sent to |
|---|---|---|
| `groq` | `GROQ_API_KEY` | api.groq.com |
| `openai` | `OPENAI_API_KEY` | api.openai.com |
| `anthropic` | `ANTHROPIC_API_KEY` | api.anthropic.com |
| `openrouter` | `OPENROUTER_API_KEY` | openrouter.ai |

It works differently from an agent, and every answer says so under its limits.

- The tool sends one small request per question, about 15 per review, with a pause between them.
- The model does not explore the code. For each question the tool picks candidate lines (call sites found by static scanners and word-search hits, the project's own code first) and shows numbered excerpts of at most about 12,000 characters.
- The model names line numbers. The tool copies the quoted text from the pinned version. A statement that names lines the model was not shown is dropped and counted.
- A question with no candidate line is not sent. It stays open, which is not a finding of absence.
- The key is read from the environment, sent only to the service and never written to a file or a page. Excerpts of the code are sent to the service.
- A refused key, an unknown model or a used-up allowance leaves questions open with the reason. When no request is answered the AI scanner is listed as **Not used**.

This reading is much narrower than an agent that reads the whole tree. Treat its statements as a first pass.

Groq and OpenRouter have a free allowance without a payment card. Free allowances are small and services change or end them. GitHub Models, which needed no key inside GitHub Actions, was retired on 30 July 2026 and is no longer a known service: the first trial on GitHub Actions on 1 January 2027 found it answering every request with the text `OK`. Every service now needs an account and a key. The request code was tested with a stand-in service only. It has not yet received a real answer from any of the four services. [The trial workflow](.github/workflows/trial-review.yml) runs it for real once the repository secret `TRIAL_AI_KEY` holds a key.

## One command for a hosted build

`portal qa auto` reviews the newest commit with everything in the settings file and writes a folder ready for GitHub Pages: the page, `report.json`, `brief.json`, the request, every reply and `status.json`.

```sh
python3 -m portal qa auto OWNER/REPO --git CLONE --config evidence.toml --out site
```

- With no AI scanner the page is labelled **Static scanners only · no AI scanner ran**. It lists call sites and states nothing.
- AI scanners set to `launch` are started. One that gives no usable reply is listed as **Not used** with the reason.
- An AI scanner set to `manual` is your own agent. Its reply is read from `.github/software-evidence/reply-NAME.json` in the project. It is used only when the code is unchanged since the commit it read. Otherwise it is listed as **Not used**. It is always labelled as an AI scanner, with the model name marked as self-reported.

Your own agent makes that file with two commands, run in the project folder:

```sh
python3 -m portal qa agent-start OWNER/REPO               # writes .git/software-evidence/request.json
python3 -m portal qa agent-save OWNER/REPO reply.json     # checks the quotes and writes the file to commit
```

[The setup page](https://mfat.github.io/software-evidence/setup.html) builds the workflow file for this from a few choices, for people who do not program. [The default file](examples/review-pages.yml) is in this repository. The workflow names one exact commit of this tool, runs on pushes to the default branch only and never on pull requests, and gets read access to the code plus permission to publish the page. The review page becomes the project's GitHub Pages site, so it is not for a project that already publishes a site there.

## Write a static scanner

A static scanner is one Python module that defines `SCANNER`.

```python
from portal.scanners import Scanner

def scan(path, text):
    """Return a list of call sites found in this one file."""
    return [{"line": 12, "category": "network", "rule": "http.Get"}]

SCANNER = Scanner(name="go-calls", extensions=(".go",), scan=scan,
                  about="A few Go standard-library calls, matched by name.")
```

Rules the tool enforces:

- `name` is short, lower case and not the name of a built-in static scanner. Every rule is shown as `name.rule`.
- `extensions` lists the file endings it reads.
- `scan` receives the path and the file's text. It returns rows with exactly `line`, `category` and `rule`.
- `line` is a line of that file. `category` is one of `file-open`, `file-read`, `file-write`, `network`, `process`, `credentials`, `plugin`, `logging`, `clipboard`, `config`, `terminal`.
- A static scanner that raises on a file is counted as a failure for that file and stays visible in the report.
- The module must be importable from your own Python path. A module stored inside the repository being scanned is refused.

Rules for you:

- Read text only. Never import, build or run the target, and do not use the network or an AI model. A scanner that uses AI is an AI scanner and belongs under `[[ai_scanners]]`.
- Report a call site only when the code shows it. Leave anything uncertain out. An AI scanner can still find it and [report the line](#4-report-a-call-site).
- Keep project names, file paths and version pins out of it.
- Test three things: a file where the call is present, a lookalike that must not match (the same words in a comment or a string) and a file with none. [The Go example](examples/scanners/go_calls.py) and [its test](tests/test_sources.py) show the pattern.

Register the module under `extra` in `evidence.toml`, then run `python3 -m portal qa scanners` to see it listed.

Which question a call site feeds:

| Category | Question |
|---|---|
| network | Network |
| process | Processes |
| credentials | Secrets store |
| clipboard | Personal data |
| file-write | Files |
| plugin | Dynamic code |

The other categories are counted and not yet tied to a question.

## Where the old word remains

Earlier text and data said "reader" for an AI scanner. These still do, and mean the same thing: the JSON field names `reader`, `second_reader` and `other_readers` in `brief.json` and `catalog.json`, which other programs may already read, the dual-review guide and its trial records, older trial documents, and internal module names. New text uses "AI scanner".

## What is not here yet

Static scanners for tests, documentation and screenshots were discussed and are not built. Reported call sites are not yet read from a launched AI scanner's reply, a person cannot add them in a hosted build, and the comparison of two versions (`qa diff`) does not show them. Scanner choice applies to the `portal qa` review commands. The older inventory and architecture pages still run every built-in static scanner. The published reviews use the default static scanners.
