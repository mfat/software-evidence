"""Compile only the pinned GLib guard and test it across independent processes."""
from hashlib import sha256
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

PINS = {
    "flick-plugins-guard.c": "1d1c1435d44166b687b134dac56651b53251be730c4b349749534c13b77ce457",
    "flick-plugins-guard.h": "a132600a71665385b8d4e6ac7f8d17ef48661764a6c71a682d4c83ed20b0b95f",
}
CASES = (
    ("plugin-clean-start", ("clean", "finish", "clean")),
    ("plugin-interrupted-start", ("clean", "interrupt", "tripped", "tripped")),
    ("plugin-reset", ("clean", "interrupt", "tripped", "reset", "clean")),
)


def run(argv, *, timeout=5, env=None):
    return subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True,
                          timeout=timeout, env=env, check=False)


def check(temp):
    origin = Path.cwd()
    for name, digest in PINS.items():
        path = origin / name
        if path.is_symlink() or not path.is_file() or sha256(path.read_bytes()).hexdigest() != digest:
            return 2
    flags = run(["pkg-config", "--cflags", "--libs", "glib-2.0 >= 2.72"])
    if flags.returncode:
        return 2
    helper = temp / "guard-test"
    driver = Path(__file__).resolve().with_name("flickterm.c")
    built = run(["cc", "-std=c11", "-I", str(origin), str(driver), str(origin / "flick-plugins-guard.c"),
                 "-o", str(helper), *shlex.split(flags.stdout.decode())], timeout=25)
    if built.returncode:
        return 2
    passed = True
    for case, operations in CASES:
        state = temp / case
        state.mkdir(mode=0o700)
        env = dict(os.environ, XDG_STATE_HOME=str(state))
        ok = all(run([str(helper), op], env=env).returncode == 0 for op in operations)
        print(case, "pass" if ok else "fail")
        passed &= ok
    return 0 if passed else 1


def main():
    try:
        with tempfile.TemporaryDirectory(dir=Path.cwd(), prefix="guard-") as temp:
            return check(Path(temp))
    except (OSError, ValueError, subprocess.SubprocessError):
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
