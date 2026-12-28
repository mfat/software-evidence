"""Build a public reader and verifiable JSON from the independently checked data branch."""
import os
import re

from . import automatic, automatic_archive, automatic_page
from .core import BASE, OID, decode, encode, require, sha


def load_history():
    tip, items = automatic_archive.read_archive(BASE)
    require((tip or 'empty')==os.environ['CHECKED_HISTORY'],'Archive changed since the probe job')
    return tip, items


def restore(files):
    summary = decode(files['automatic/report.json'])
    return summary['archive_commit'], [decode(raw) for path,raw in files.items()
                                       if path.startswith('automatic/records/')]


def add(files, data, history):
    tip, items = history
    require((not items and tip is None) or (items and re.fullmatch(OID,tip)),'Missing archive identity')
    records, seen = [], set()
    evidence = decode(files['architecture/evidence.json'])
    projects = data['projects']
    calls = {k:{r['id']:r for r in evidence['projects'][k]['release']['records']} for k in projects}
    for item in items:
        key = item['project']
        row = automatic.entry(item,projects[key])
        ident = key, row['run'], row['attempt']
        require(ident not in seen,'Duplicate receipt identity')
        seen.add(ident)
        if row['current']:
            rec = calls[key][row['id']]
            require(all(rec[k]==v for k,v in item['record'].items()),'Unbound source record')
        records.append(row)
        files['automatic/records/'+row['receipt_sha256']+'.json'] = encode(item)
    records.sort(key=lambda r:(r['day'],r['run'],r['attempt'],r['project']),reverse=True)
    report = dict(schema='software-evidence/automatic/1',archive_commit=tip,entries=records,
                  receipt_path='automatic/records/{receipt_sha256}.json',
                  interpretation='Only the displayed measurements apply. Drafts, model opinions and security assessments are never approved.')
    raw = files['automatic/report.json'] = encode(report)
    html = files['automatic/index.html'] = automatic_page.render(report)
    return dict(path='automatic/report.json',sha256=sha(raw),page='automatic/index.html',
                page_sha256=sha(html),archive_commit=tip,count=len(items))
