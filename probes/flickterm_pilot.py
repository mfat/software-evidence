"""Run a fresh synthetic C fixture per question about Flickterm 0.1.13."""
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile

# The complete files are pinned. Only these inclusive line ranges enter gcc.
# Keep this order so the selected callers can use their actual callees.
UNITS = {
    "src/flick-pane.c": (
        "722afbd274a7e2fb3af9d72a353e43cf5ecf2aa4b368ae0e4bacdc7ddb446840",
        # local_path_from_uri, flick_pane_get_terminal, get_directory, terminate
        [(158, 193), (1177, 1181), (1195, 1205), (1315, 1324)],
    ),
    "src/flick-plugins.c": (
        "b9687684b37efd0fe9bd2635134631d4d27e8401bbb03a60e3a3cb55691ad5d2",
        # Event, tell_one, tell_new, tell, check_directory, check_terminals,
        # check_terminal and flick_plugins_tab_closed
        [(97, 176), (200, 254), (355, 366)],
    ),
    "src/flick-window.c": (
        "890eb7edb809cdced0e17e3dc4b2773c135d44724f2adfcbf84d9dcadcdc4b15",
        # new_terminal_directory, close_guest_confirmed and new_tab_activated
        [(107, 113), (264, 275), (1690, 1696)],
    ),
    "src/flick-preferences-plugins.c": (
        "47c970c1efff835b3afc9f4a06ee3d818a4207253bcb3cc96878ceb03d6106c8",
        [(308, 345)],  # Install and on_installed
    ),
    "src/flick-pane-menu.c": (
        "02e1d60ec3df7bea9dd86d8fe03a9ba48aa2d1ff14242f34be955632b24bcc00",
        [(103, 111), (154, 168)],  # open_uri and on_click
    ),
    "src/flick-diagnostics-report.c": (
        "d40767178cb48e1a4504d3a7641f75758ddb81f5150ebaa675c7c12d7970e6c1",
        [(24, 24), (361, 388)],  # ISSUES, copy, on_copy and on_report
    ),
}

CASES = (
    "plugin-terminal-added", "plugin-terminal-removed", "plugin-directory-change",
    "plugin-initial-view", "plugin-tab-closed", "plugin-install-enable",
    "new-tab-directory", "pane-termination", "terminal-link-click", "diagnostic-report-link",
)


def run(temp):
    sources = {}
    for name, (pin, _) in UNITS.items():
        path = Path(name)
        if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
            return 2
        contents = path.read_bytes()
        if sha256(contents).hexdigest() != pin:
            return 2
        sources[name] = contents

    excerpts = []
    for name, (_, ranges) in UNITS.items():
        lines = sources[name].split(b"\n")
        for start, end in ranges:
            excerpts.extend(lines[start - 1:end])
    (temp / "reviewed.inc").write_bytes(b"\n".join(excerpts) + b"\n")
    (temp / "fixture.c").write_bytes(Path(__file__).with_suffix(".c").read_bytes())
    env = {"PATH": "/usr/bin:/bin", "HOME": str(temp), "TMPDIR": str(temp)}
    build = subprocess.run(
        ["/usr/bin/gcc", "-std=c11", "-Wall", "-Werror", "fixture.c", "-o", "fixture"],
        cwd=temp, env=env, capture_output=True, timeout=20,
    )
    if build.returncode:
        return 2
    passed = True
    for case in CASES:
        result = subprocess.run([str(temp / "fixture"), case], cwd=temp, env=env,
                                capture_output=True, timeout=3)
        if result.returncode == 2:
            return 2
        ok = result.returncode == 0
        print(case, "pass" if ok else "fail")
        passed &= ok
    return 0 if passed else 1


def main():
    try:
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            return run(Path(directory))
    except (OSError, ValueError, subprocess.SubprocessError):
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
