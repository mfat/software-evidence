"""Compare a path as read from visible HTML with the agent download."""
import argparse
from html.parser import HTMLParser
from pathlib import Path

from portal import project_paths, projects
from portal.core import DATA, encode, read, require, sha


class Reader(HTMLParser):
    """Collect text and links. The page has no embedded copy of the answer."""
    def __init__(self, raw):
        super().__init__()
        self.fields, self.steps, self.operation = {}, [], {}
        self.item = self.fields
        self.links, self.tags = [], []
        self.field = None
        self.feed(raw.decode())
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        attrs = dict(attrs)
        if tag == 'li':
            self.item = {}
            self.steps.append(self.item)
        if attrs.get('id') == 'operation':
            self.item = self.operation
        if attrs.get('class') == 'limits':
            self.item = self.fields
        if tag == 'a':
            self.links.append(attrs['href'])
            if attrs.get('class') == 'citation':
                self.item['url'] = attrs['href']
        if attrs.get('class') in ('question', 'role', 'function', 'name', 'file', 'line', 'column',
                                  'argument', 'limits', 'state', 'recipe'):
            self.field = attrs['class']

    def handle_data(self, text):
        if self.field:
            self.item[self.field] = self.item.get(self.field, '') + text

    def handle_endtag(self, tag):
        self.field = None
        if tag in ('li', 'section'):
            self.item = self.fields

    def recover(self):
        def point(data):
            row = data.copy()
            row['path'] = row.pop('file')
            for key in ('line', 'column', 'argument'):
                if key in row:
                    row[key] = int(row[key])
            if 'role' in row:
                row['role'] = row['role'].lower().replace('assignment', 'assign')
            return row
        return [point(step) for step in self.steps], point(self.operation)


def compare(html, record):
    reader = Reader(html)
    steps, operation = reader.recover()
    require('script' not in reader.tags and 'path.json' in reader.links
            and (steps, operation) == (record['steps'], record['operation'])
            and reader.fields['question'] == record['question']
            and reader.fields['limits'] == record['limits']
            and reader.fields['recipe'] == record['replay']
            and reader.fields['state'].lower().replace(' ', '_') == record['review']['state'],
            'The visible path and downloaded answer disagree')
    pin = record['project']
    for commit in (pin['commit'], record['review']['commit']):
        require(f"https://github.com/{pin['repo']}/tree/{commit}" in reader.links,
                'Missing revision link')
    # Only release facts belong in the repeatable record. Each publication
    # compares the review state above against its own branch observation.
    return dict(project=pin, question=reader.fields['question'], steps=steps, operation=operation,
                limits=reader.fields['limits'], runtime=record['runtime'],
                dependencies={r['path']: r['sha256'] for r in record['dependencies']})


def check(site, registry, paths):
    pins = projects.registry(registry)
    selected = project_paths.selections(pins, paths)
    rows = {}
    for key, selection in selected.items():
        folder = site / key
        record = read(folder / 'path.json')
        require(record['project'] == pins[key] and record['selection'] == selection
                and record == read(folder / 'report.json')['source_path'],
                'Wrong project, selection or embedded path')
        rows[key] = compare((folder / 'path.html').read_bytes(), record)
        print(key, len(rows[key]['steps']), 'steps, HTML and JSON agree,', record['review']['state'])
    return dict(schema='software-evidence/path-comparison/1', projects=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, required=True)
    parser.add_argument('--registry', type=Path, default=DATA/'projects')
    parser.add_argument('--paths', type=Path, default=DATA/'paths')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', type=Path)
    mode.add_argument('--out', type=Path)
    args = parser.parse_args()
    result = encode(check(args.site, args.registry, args.paths))
    if args.check:
        require(args.check.read_bytes() == result, 'Release paths differ from the saved comparison')
    if args.out:
        with args.out.open('xb') as output:
            output.write(result)
    print('release_paths_sha256', sha(result))


if __name__ == '__main__':
    main()
