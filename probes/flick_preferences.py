"""Run a fresh synthetic C fixture per question about Flickterm 0.1.13."""
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile

# Include only on_switch, on_details_response, Install and on_installed.
UNITS = {
    "src/flick-preferences-plugins.c": (
        "47c970c1efff835b3afc9f4a06ee3d818a4207253bcb3cc96878ceb03d6106c8",
        [(97, 109), (144, 167), (308, 345)],
    ),
}
CASES = (
    "plugin-switch-rejected", "plugin-disable-before-removal",
    "plugin-removal-refresh", "plugin-install-cancel",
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
