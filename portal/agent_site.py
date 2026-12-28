"""Publish only inert requests selected from this build's pinned release queues."""
from datetime import date

from . import agent_claims, agent_page, agent_protocol, agent_queue, agent_tests, matrix
from .core import DIGEST, decode, encode, require, sha
from .inventory_git import repositories
import re


def collect(data, records):
    pins = {k:dict(main_sha=v['commit']) for k,v in data['projects'].items()}
    with repositories(data,pins,fetch=True) as roots:
        return {key:agent_queue.prepare(r,roots[key]) for key,r in records.items() if r}


def restore(files):
    return {k:decode(files[f'agents/{k}.json'])['source'] for k in agent_page.APPS
            if f'agents/{k}.json' in files}


def _packet(context, files):
    if matrix.PATH not in files:
        return agent_protocol.request(context)
    daily = decode(files[matrix.PATH])['execution']['daily']
    measured = agent_claims.measure(context,None,agent_tests.options(context),daily=daily)
    return agent_protocol.measured_request(context,measured)


def add(files, data, snapshot, inputs, *, daily=False):
    evidence = decode(files['architecture/evidence.json'])
    day = max(date.fromisoformat(v['checked_at'][:10]) for v in snapshot.values())
    records = {key:agent_queue.select(evidence,key,day) for key in agent_page.APPS}
    contexts = inputs(data,records) if callable(inputs) else inputs
    require(contexts.keys()=={k for k,r in records.items() if r},'Incomplete request inputs')
    packets,refs = {},{}
    for key,row in records.items():
        packets[key] = None
        if row is None:
            continue
        context = contexts[key]
        rec = context['record']
        require(rec['id']==row['id'] and all(row[k]==v for k,v in rec.items())
                and re.fullmatch(DIGEST,context['filesha256']),'Stale request')
        packet = packets[key] = _packet(context,files)
        path = f'agents/{key}.json'
        raw = files[path] = encode(packet)
        refs[key] = dict(path=path,sha256=sha(raw),id=rec['id'])
    html = files['agents/index.html'] = agent_page.render(packets,daily=daily)
    return dict(page='agents/index.html',sha256=sha(html),requests=refs,day=day.isoformat())


def verify_git(files, project, git):
    path = f'agents/{project}.json'
    if path not in files:
        return
    record = decode(files[path])['record']
    context = agent_queue.prepare(dict(record,state='unresolved',note=None),git)
    require(encode(_packet(context,files))==files[path],'Published request does not match Git')
