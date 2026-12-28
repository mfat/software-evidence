"""Measure plugin lifecycle decisions in Flickterm 0.1.16 with synthetic objects."""
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile

SOURCE = Path("src/flick-plugins.c")
PIN = "b9687684b37efd0fe9bd2635134631d4d27e8401bbb03a60e3a3cb55691ad5d2"
# Inclusive, reviewed ranges in the plugin-enabled build, in dependency order.
RANGES = (
    (16, 17), (23, 32), (35, 41),  # engine, Addins and guard state
    (45, 62),                     # on_settled, loading
    (66, 94),                     # addin_load, addin_unload
    (297, 352),                   # addins_unload, on_window_removed, flick_plugins_attach
    (377, 402),                   # app_addin_unload, on_shutdown
    (495, 520),                   # follow_setting, resume
    (713, 739),                   # flick_plugins_set_enabled
    (771, 777), (786, 791),       # app_addin_of, flick_plugins_create_preferences
)
CASES = (
    "plugin-attach-window", "plugin-load-context", "plugin-close-window",
    "plugin-detached", "plugin-disable-order", "plugin-app-shutdown",
    "plugin-settle-timer", "plugin-resume", "plugin-preferences", "plugin-paused-choice",
)


def run(temp):
    if SOURCE.parent.is_symlink() or SOURCE.is_symlink() or not SOURCE.is_file():
        return 2
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != PIN:
        return 2
    lines = raw.split(b"\n")
    excerpt = [line for start, end in RANGES for line in lines[start - 1:end]]
    (temp / "reviewed.inc").write_bytes(b"\n".join(excerpt) + b"\n")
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


if __name__ == "__main__":
    try:
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            status = run(Path(directory))
    except (OSError, ValueError, subprocess.SubprocessError):
        status = 2
    raise SystemExit(status)
