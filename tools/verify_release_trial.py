"""Check the nested rehearsal against the pre-publication measurements and every prior manifest."""
import argparse
from pathlib import Path

from portal import behavior, project_identity as identity, release_history as history
from portal.core import BASE, DATA, _read_tree, decode, encode, read, require, sha

PROOF = BASE / 'evidence' / '3a'


def check_receipt(saved, rows, pins, expected):
    """The saved public comparison must cover every URL known at that stage."""
    publication = saved['publication']
    check = saved['url_check']
    identity.validate_origin({k: publication[k] for k in ('revision', 'repo', 'run', 'attempt')})
    catalog = dict(schema=history.SCHEMA, project=rows[0]['project'], question=rows[0]['question'],
                   entries=rows, demo=True, missing=saved['missing'])
    require(saved['schema'] == 'software-evidence/release-publication-check/1'
            and publication['repo'] == 'mfat/software-evidence'
            and check['schema'] == 'software-evidence/release-url-check/1'
            and check['base'] == 'https://mfat.github.io/software-evidence/releases/'
            and check['refresh'] is None
            and identity.timestamp(check['checked_at']) >= rows[-1]['published_at']
            and saved['entries'] == [row['id'] for row in rows]
            and saved['missing'] == (['v4.8.0', 'v4.9.1'] if len(rows) == 1 else ['v4.8.0'])
            and saved['index'] == {'catalog.json': sha(encode(catalog)),
                                   'index.html': sha(history.release_page.index(catalog))}
            and check['manifests'] == [sha(p.read_bytes()) for p in pins]
            and check['files'] == expected, 'Incomplete or mismatched public URL check')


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
    receipts = sorted(PROOF.glob('published-*.json'))
    require(len(pins) - 1 <= len(receipts) <= len(pins), 'Missing earlier public check')
    expected = {}
    for name, row, pin in zip('abc', entries, pins):
        require(pin.name == 'manifest-' + name + '.json', 'Unexpected checkpoint')
        root = 'versions/' + row['id'] + '/'
        expected.update({k: sha(v) for k, v in files.items() if k.startswith(root)})
        require(pin.read_bytes() == encode(dict(schema=history.MANIFEST, files=expected)),
                'Earlier URLs differ from checkpoint ' + name)
        i = 'abc'.index(name)
        if i < len(receipts):
            require(receipts[i].name == 'published-' + name + '.json', 'Unexpected public check')
            saved = read(receipts[i])
            check_receipt(saved, entries[:i+1], pins[:i+1], expected)
            if i+1 < len(entries):
                require(saved['url_check']['checked_at'] <= entries[i+1]['published_at'],
                        'The next entry predates the original URL check')
        docs = {key: decode(files[root + key + '.json']) for key in history.DOCS}
        stage = 'b' if name == 'c' else name
        plan = read(BASE / 'fixtures' / 'release-history' / (stage + '.json'))
        forward, = [r for r in observations if r['name'] == stage and not r['reverse']]
        reverse, = [r for r in observations if r['name'] == stage and r['reverse']]
        codes = {label: code for code, label in behavior.STATES.items()}
        states = [''.join(codes[case['outcome']] for case in g['cases']) for g in docs['result']['results']]
        require(docs['plan'] == plan and row['tag'] == plan['project']['tag']
                and sha(encode(docs)) == forward['sha256']
                and docs['result']['origin'] == forward['origin'] == reverse['origin']
                and row['observed_at'] == forward['observed_at']
                and forward['execution'] == reverse['execution']
                and forward['execution'] == dict(plan_sha256=sha(encode(plan)), states=states),
                'Publication differs from the two-worker trial')
        require((name != 'c' and row['kind'] == 'release') or
                (name == 'c' and row['corrects'] == entries[1]['id']), 'Wrong corrected record')
        # Each worker used its own observation clock. Reproduce the other
        # worker's complete digest by changing those four timestamps only.
        for field in ('report', 'answer', 'result'):
            docs[field]['observed_at'] = reverse['observed_at']
        docs['report']['snapshot']['checked_at'] = reverse['observed_at']
        require(sha(encode(docs)) == reverse['sha256'], 'Reverse worker evidence disagrees')
        print(name, row['tag'], row['kind'], row['id'], len(expected), 'immutable URLs retained')
    require(expected == history.manifest(files)['files'], 'Unaccounted version')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, required=True)
    verify(parser.parse_args().site)
