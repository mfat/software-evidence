"""Run a fresh synthetic C fixture per question about Flickterm 0.1.16."""
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile

# The complete files are pinned. Only these inclusive line ranges enter gcc.
# Keep this order so the selected callers can use their actual callees.
UNITS = {
    "src/flick-pane.c": (
        "a077694818d3b2dfbb83c7d0bf0007a41379af1f11e64e7a169e91832f76c1ff",
        # local_path_from_uri, flick_pane_get_terminal, get_directory, terminate
        [(163, 198), (1183, 1187), (1201, 1211), (1344, 1353)],
    ),
    "src/flick-plugins.c": (
        "b9687684b37efd0fe9bd2635134631d4d27e8401bbb03a60e3a3cb55691ad5d2",
        # Event, tell_one, tell_new, tell, check_directory, check_terminals,
        # check_terminal and flick_plugins_tab_closed
        [(97, 176), (200, 254), (355, 366)],
    ),
    "src/flick-window.c": (
        "02478bf5843848d5772bc3d557f9d7f5a25261cc4e5d5aec1b27ebdd5385f982",
        # new_terminal_directory, close_guest_confirmed and new_tab_activated
        [(108, 114), (265, 276), (1703, 1709)],
    ),
    "src/flick-preferences-plugins.c": (
        "47c970c1efff835b3afc9f4a06ee3d818a4207253bcb3cc96878ceb03d6106c8",
        [(308, 345)],  # Install and on_installed
    ),
    "src/flick-pane-menu.c": (
        "0d178d07c17c5b60a6c0c9f13cbb9ecc50d96891ecdcbb84401b70164499a65e",
        [(245, 273), (283, 312), (386, 404)],  # launch, response, decision and click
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
