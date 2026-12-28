"""Run four isolated desktop decisions in Flickterm 0.1.16 with synthetic dependencies."""
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile

# Pin whole files before extracting these inclusive, reviewed line ranges.
UNITS = {
    "src/flick-autostart.c": (
        "bbb8031faea4ed8a38d32841b3f83225840a6cb4167b3572f62847d6550095b4",
        [(128, 148)],  # portal_set
    ),
    "src/flick-hotkey.c": (
        "7a757d62aea2b85305d521c30878fceaa83e0ccabeed9b383b74c5b60d146821",
        [(46, 47), (51, 51), (342, 376)],  # portal constants, bus, register_app, portal_start
    ),
    "src/flick-instance.c": (
        "234d08f2b3698e56624bdea84eb04ae894ae240d3dbad35377d97adcfaa1f521",
        [(129, 132), (225, 263)],  # Listener, flick_instance_listen
    ),
    "src/flick-program.c": (
        "c5a321def4ba1e52cd236845bc906e6ee6a3699bdded9177ef5e24297bc0cae3",
        [(175, 182)],  # foreground
    ),
}

CASES = ("desktop-autostart", "desktop-hotkey", "desktop-instance", "desktop-foreground")


def run(temp):
    sources = {}
    for name, (pin, _) in UNITS.items():
        path = Path(name)
        if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
            return 2
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != pin:
            return 2
        sources[name] = raw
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


if __name__ == "__main__":
    try:
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            status = run(Path(directory))
    except (OSError, ValueError, subprocess.SubprocessError):
        status = 2
    raise SystemExit(status)
