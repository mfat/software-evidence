"""Optional trusted compiler adapter. The subprocess receives only a virtual file."""

import json
import os
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

BASE = Path(__file__).parent / 'compiler'


@lru_cache(maxsize=8)
def inspect(source, ext):
    exe = shutil.which('node')
    if not exe or not (BASE / 'node_modules/typescript/lib/typescript.js').is_file():
        return None
    try:
        data = subprocess.run(
            [exe, '--max-old-space-size=256', 'analyze.cjs'],
            cwd=BASE,
            input=json.dumps({'source': source, 'ext': ext}).encode(),
            env={k: os.environ[k] for k in ('SystemRoot', 'PATH') if k in os.environ},
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=12,
            check=True,
        )
        return json.loads(data.stdout)
    except (subprocess.SubprocessError, OSError, ValueError):
        return None
