"""Script-free queue and drill-down into both readers' evidence."""
from .qa_page import STYLE, _source, e


def render(report):
    plan = report['assignment']
    req = plan['brief']['request']
    url = 'https://github.com/' + req['repo'] + '/blob/' + req['commit'] + '/'
    counts = plan['counts']
    readers = report['readers']
    parts = ['<!doctype html><html lang="en"><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">""",
             f'<title>Investigation · {e(req["repo"])}</title><style>{STYLE}</style><main><header>',
             '<small>SOFTWARE EVIDENCE / SOURCE INVESTIGATION</small>',
             f'<h1>{e(req["repo"])}</h1><code>{req["commit"]}</code>',
             f'<p>{counts["operations"]} calls · {counts["text"]} text candidates · '
             f'{counts["groups"]} groups · {len(readers)} readers</p>',
             '<p>All assignments accounted for. Claims remain interpretations. '
             'Source matches do not establish completeness, safety or execution.</p>',
             '<a href="#questions">Questions</a> · <a href="#groups">Operations</a> · '
             '<a href="#discovery">Independent findings</a> · <a href="report.json">JSON</a></header>']
    def link(key):
        return f'<a href="#{key}">{key}</a>'

    for key, title in [('queue','Review disputes'), ('gaps','Coverage gaps'), ('leads','Additional leads')]:
        rows = report[key]
        parts.append(f'<h2>{title} · {len(rows)}</h2>')
        if not rows:
            if key == 'queue':
                parts.append('<p>No conflicting relevance decisions.</p>' if len(readers)==2
                             else '<p>One reader only. No disagreement test was possible.</p>')
            continue
        parts.append('<details' + (' open' if key == 'queue' else '') + '><summary>Inspect</summary><ul>')
        for row in rows:
            if 'group' in row:
                label = link(row['group']) + ' · sites ' + ', '.join(map(str,row['members']))
            elif 'reader' in row:
                ix = next(i for i,r in enumerate(readers) if r['reader']==row['reader'])
                target = str(ix)+row['discovery'] if 'discovery' in row else 'q-'+row['topic']
                label = e(row['reader']) + f' · <a href="#{target}">{e(row["topic"])}</a>'
            else:
                label = str(row['count'])
            parts.append(f'<li>{label} · {e(row["reason"])}</li>')
        parts.append('</ul></details>')
    parts.append('<h2 id="questions">Questions</h2>')
    for q in req['questions']:
        parts.append(f'<article id="q-{q["id"]}"><h3>{e(q["question"])}</h3>')
        for i,r in enumerate(readers):
            a = r['questions'][q['id']]
            if a['action'] == 'cite':
                value = ', '.join(link(str(i)+k if k.startswith('D') else k) for k in a['refs'])
            elif a['action'] == 'search':
                s = a['search']
                value = f'Searched <code>{e(s["pattern"])}</code> · {s["matching_files"]}/{s["files"]} files. Absence unknown.'
            else:
                value = 'Open · ' + e(a['limit'])
            parts.append(f'<p>{e(r["reader"])} · {value}</p>')
        parts.append('</article>')
    parts.append('<h2 id="discovery">Independent findings</h2>')
    for i,r in enumerate(readers):
        if r['discovery']['limit']:
            parts.append(f'<p>{e(r["reader"])} · {e(r["discovery"]["limit"])}</p>')
        for j,d in enumerate(r['discovery']['findings'],1):
            ref = d['citation']
            parts.append(f'<article id="{i}D{j}"><aside>{e(r["reader"])} · D{j} · {d["topic"]} · '
                         f'{d["overlap"]}</aside><p>{e(d["statement"])}</p><details>'
                         '<summary>Source</summary>' + _source(url,ref['path'],ref['start'],ref['end']) +
                         f'<pre>{e(ref["text"])}</pre></details></article>')
    parts.append('<h2 id="groups">Operations and text candidates</h2>')
    for i,t in enumerate(plan['groups'],1):
        k = f'G{i}'
        parts.append(f'<article id="{k}"><h3>{k} · {e(t["category"] or t["topic"])} · {e(t["scope"])}</h3>')
        for r in readers:
            g = r['groups'][k]
            parts.append(f'<p>{e(r["reader"])} · {g["status"]} · {e(g["reason"])}</p>')
            for sub, entry in g.get('overrides',{}).items():
                parts.append(f'<p>{sub} · {entry["status"]} · {e(entry["reason"])}</p>')
        parts.append(f'<details><summary>{len(t["sites"])} sites · {t["kind"]}</summary><ol>')
        for s in t['sites']:
            parts.append('<li>'+_source(url,s['path'],s['line'],s['end'])+' · '+
                         e(s.get('symbol') or ', '.join(s['patterns']))+'</li>')
        parts.append('</ol></details></article>')
    parts.append('<details><summary>Files outside analysis</summary><ul>')
    for row in plan['brief']['skipped']:
        parts.append(f'<li>{e(row["path"])} · {e(row["reason"])}</li>')
    for p in plan['parse_failures']:
        parts.append(f'<li>{e(p)} · Parser unavailable or failed</li>')
    return ''.join(parts)+'</ul></details></main></html>'
