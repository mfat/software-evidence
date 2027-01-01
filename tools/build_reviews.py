"""Rebuild the selected source reviews from Git objects into one standalone directory."""
import argparse
from pathlib import Path
import subprocess
import tempfile

from portal import core, projects, qa_site


def fetch(repo, tags, directory):
    """A clone without a working tree that holds only the selected release tags."""
    projects._repo(repo)
    directory.mkdir(parents=True)
    run = dict(cwd=directory, check=True, timeout=900)
    subprocess.run(['git', 'init', '-q', '--bare', '.'], **run)
    for tag in sorted(tags):
        projects._tag(tag)
        subprocess.run(['git', 'fetch', '-q', '--depth', '1', '--no-tags', f'https://github.com/{repo}.git',
                        f'refs/tags/{tag}:refs/tags/{tag}'], **run)
    return directory


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='New output directory')
    parser.add_argument('--clones', type=Path, help='Existing clones named OWNER__REPO. Default: fetch the tags')
    parser.add_argument('--runtime', type=Path, help='Folder of runtime reports named SLUG.json, from tools.run_reviews_runtime')
    args = parser.parse_args(argv)
    plan = qa_site.selection()
    tags = {}
    for row in plan['reviews']:
        tags.setdefault(row['repo'], set()).update({row['tag'], row.get('latest_tag', row['tag'])})
    for row in plan['comparisons']:
        tags.setdefault(row['repo'], set()).update({row['old_tag'], row['tag']})
    with tempfile.TemporaryDirectory() as tmp:
        clones = {}
        for repo, wanted in sorted(tags.items()):
            name = repo.replace('/', '__')
            clones[repo] = args.clones / name if args.clones else fetch(repo, wanted, Path(tmp) / name)
        observed = {}
        if args.runtime and args.runtime.is_dir():
            for row in plan['reviews']:
                path = args.runtime / (row['slug'] + '.json')
                if path.is_file() and path.stat().st_size <= 8 * 1024 * 1024:
                    try:
                        observed[row['slug']] = core.decode(path.read_bytes())
                    except ValueError:
                        print('Ignored an unreadable runtime report for', row['slug'])
        files = qa_site.assemble(clones, runtime=observed)
        shown = [r['slug'] for r in core.decode(files['catalog.json'])['reviews'] if r['runtime_scanners']]
        print('Runtime reports shown for:', ', '.join(shown) or 'none', '· supplied:', ', '.join(sorted(observed)) or 'none')
    args.out.mkdir(mode=0o755)
    for name, raw in files.items():
        target = args.out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    core._read_tree(args.out, qa_site.FORMAT)
    print('Built', len(files), 'review files', core.sha(files['SHA256SUMS']))


if __name__ == '__main__':
    main()
