# Linux desktop checks

[Read the live results](https://mfat.github.io/software-evidence/desktop/) · [Download the report](https://mfat.github.io/software-evidence/desktop/report.json) · [Inspect the workflow](.github/workflows/pages.yml)

Each Pages refresh tests two published x86_64 Linux AppImages. Two separate read-only runners test both applications, in opposite application order. Each starts with a new desktop and home directory. They must agree on the ordered steps and outcome for each app before publication. These checks are separate from the source inventory, simulations, local integration cases and AI drafts.

| Release | Driver | Observations required |
|---|---|---|
| SSH Pilot v6.6.10 | [Keyboard and shell checks](probes/desktop_sshpilot.py) | Focused window, fullscreen on and off, two real local Bash terminals, keyboard input routed back to the original shell |
| Flickterm v0.1.16 | [Terminal tab checks](probes/desktop_flickterm.py) | Shell title, typed input, separate second tab, input routed both ways and continued use after the second shell exits |

The [controller](probes/desktop_session.py) uses a private Xvfb display, Openbox window manager and D-Bus session. It waits for observable changes and sends keyboard events through xdotool. A synthetic shell startup file records markers and process identities in the disposable home. The drivers compare them with the intended shell. SSH Pilot can show a shell prompt before the tab has keyboard focus. Before typing each command the driver waits up to eight seconds for that particular Bash process to acknowledge Ctrl+G twice through a temporary Readline binding. It requests the second acknowledgement after the [delayed focus callbacks](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/src/sshpilot/window_tabs.py#L3037-L3125) have had 550 ms to run. Only the nonprinting readiness key can repeat. Each shortcut and test command is sent once. This measures input after focus settles and does not test how early keystrokes are handled during a tab transition.

An app that simply opens a window cannot earn credit for later checks.

The [runner](portal/desktop.py) pins each release filename, byte length and SHA-256 separately from the related source commit. It verifies the download on the host and again inside the container, extracts the AppImage without FUSE and launches its packaged AppRun. This exercises the shipped program. It does not prove correspondence between the package and source, nor does it test the FUSE mounting path.

## Repeat the checks

Use a disposable x86_64 Linux machine with Docker and Python 3.12. Obtain a trusted checkout of this repository at the evidence revision listed in the report. Inspect the two drivers, [image recipe](probes/desktop.Dockerfile) and release pins first. Building the test environment and downloading the packages require network access.

```sh
docker build -f probes/desktop.Dockerfile -t software-evidence-desktop probes
python3 -B -m portal.desktop --project sshpilot --download
python3 -B -m portal.desktop --project flickterm --download
```

To replay offline with the environment already built and verified downloads on disk, use these commands.

```sh
python3 -B -m portal.desktop --project sshpilot --appimage /path/to/sshpilot-6.6.10-linux-x86_64.AppImage
python3 -B -m portal.desktop --project flickterm --appimage /path/to/flickterm-x86_64.AppImage
```

Do not run the individual drivers on your own display. The controller expects an empty temporary home. Docker runs the application unprivileged with a read-only root, temporary writable storage, no capabilities, no external network and no mounted host paths. It receives the verified bytes through standard input. Sessions use software rendering. A test can use local loopback inside its own container. The Debian base is pinned by digest. Distribution packages can change between image builds.

## Verify a report

1. Check the `desktop_tests` digests in [catalog.json](https://mfat.github.io/software-evidence/catalog.json) against the downloaded report and HTML.
2. In the linked GitHub run compare the two desktop jobs’ `Desktop tests SHA-256` values. These identify the canonical JSON of the report's `execution` field, including a final newline. Use `portal.core.encode` from the matching revision to reproduce it. Check the driver hashes, run, attempt, revision and asset digests.
3. Repeat the steps on a separate machine. A local command returns nonzero if the scenario fails. The site labels a failed assertion or timeout, a run error and any later unrun steps separately. Only completed steps carry an observation. Missing or altered assets, malformed results and disagreeing runners prevent a new publication.

The machines use the same test code and can share a mistaken expectation. Checks are limited to the actions shown. They do not cover remote sign-in, stored secrets, plugins, other desktop sessions, Windows or macOS. No screenshots, terminal contents, raw app output or personal data are published.
