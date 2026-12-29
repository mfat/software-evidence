"""Screen a standalone reader publication for recognizable disclosures without echoing matches."""
import argparse
from pathlib import Path
import re

from portal import behavior_vectors, core, project_site


# Heuristics supplement the exact synthetic markers in tests/test_reader_privacy.py.
_PRIVATE = re.compile(
    rb'gh[pousr]_[0-9a-zA-Z]{28,}|github_pat_[a-zA-Z0-9_]{28,}|sk-[0-9a-zA-Z_-]{20,}|'
    rb'AIza[a-zA-Z0-9_-]{33,}|AKIA[A-Z0-9]{16}|-----BEGIN [^\n]*PRIVATE KEY-----|'
    rb'OPENAI_API_KEY|ANTHROPIC_API_KEY|GEMINI_API_KEY|GITHUB_TOKEN|'
    rb'(?i:authorization\s*[:=]\s*(?:basic|bearer)\s+|(?:https?|rtsps?)://[^\s/"<>:]+:[^\s/"<>@]+@|'
    rb'/home/[^/]+/|/users/[^/]+/|/tmp/|/workspace/|[a-z]:\\+Users\\+)'
)
# The public vocabulary explicitly includes synthetic userinfo examples.
_EXAMPLES = [value.encode() for value in behavior_vectors.vocabulary().values()
             if isinstance(value, str) and '@example.invalid/' in value]


def check(raw):
    for example in _EXAMPLES:
        raw = raw.replace(example, b'')
    core.require(not _PRIVATE.search(raw), 'Possible private material detected. Inspect locally.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, required=True)
    args = parser.parse_args()
    try:
        files = core._read_tree(args.site, project_site.FORMAT)
        for raw in files.values():
            check(raw)
    except (OSError, TypeError, ValueError, KeyError, RecursionError):
        raise SystemExit('Reader privacy or inventory check failed. Inspect locally.') from None
    print('Screened', len(files.keys() - {'.nojekyll'}), 'public files including SHA256SUMS',
          core.sha(files['SHA256SUMS']))


if __name__ == '__main__':
    main()
