"""Check the nested rehearsal against the pre-publication measurements and every prior manifest."""
import argparse
from pathlib import Path

from portal import release_history as history
from portal.core import BASE, DATA, _read_tree, decode, encode, read, require, sha

PROOF = BASE / 'evidence' / '3a'


def verify(site):
    files = _read_tree(site, history.SCHEMA)
    require(files == history.render(DATA / 'releases'), 'Archive differs from the selected publications')
    catalog = decode(files['catalog.json'])
    entries = catalog['entries']
    require(catalog['demo'] and 'v4.8.0' in catalog['missing'] and b'Unavailable' in files['index.html'],
            'The gap must remain visible')
    pins = sorted(PROOF.glob('manifest-*.json'))
    require(1 <= len(entries) == len(pins) <= 3, 'Missing release or saved manifest')
    observations = read(PROOF / 'measurements.json')
    expected = {}
    for name, row, pin in zip('abc', entries, pins):
        require(pin.name == 'manifest-' + name + '.json', 'Unexpected checkpoint')
        root = 'versions/' + row['id'] + '/'
        expected.update({k: sha(v) for k, v in files.items() if k.startswith(root)})
        require(pin.read_bytes() == encode(dict(schema=history.MANIFEST, files=expected)),
                'Earlier URLs differ from checkpoint ' + name)
        docs = {key: decode(files[root + key + '.json']) for key in history.DOCS}
        stage = 'b' if name == 'c' else name
        plan = read(BASE / 'fixtures' / 'release-history' / (stage + '.json'))
        forward, = [r for r in observations if r['name'] == stage and not r['reverse']]
        reverse, = [r for r in observations if r['name'] == stage and r['reverse']]
        require(docs['plan'] == plan and row['tag'] == plan['project']['tag']
                and sha(encode(docs)) == forward['sha256']
                and docs['result']['origin'] == forward['origin'] == reverse['origin']
                and row['observed_at'] == forward['observed_at']
                and forward['execution'] == reverse['execution']
                and forward['execution']['plan_sha256'] == sha(encode(plan)),
                'Publication differs from the two-worker trial')
        require((name != 'c' and row['kind'] == 'release') or
                (name == 'c' and row['corrects'] == entries[1]['id']), 'Wrong corrected record')
        print(name, row['tag'], row['kind'], row['id'], len(expected), 'immutable URLs retained')
    require(expected == history.manifest(files)['files'], 'Unaccounted version')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, required=True)
    verify(parser.parse_args().site)
