"""Offline, script-free report. Untrusted source and agent text stay inert."""
from urllib.parse import quote

from .render import e

LABEL = {'coverage_gap': 'Coverage gap', 'needs_review': 'Needs review', 'citations_matched': 'Quotes match',
         'rejected': 'Rejected support', 'no_search_hits': 'No literal hits'}
STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f5f6f9;color:#162840;font:16px/1.55 system-ui}
main{max-width:920px;margin:auto;padding:2rem 1rem 5rem;overflow-wrap:anywhere}
h1,h2,h3,p{margin:.5em 0}h1{line-height:1.1}h2{font-size:1.35rem;margin-top:2rem}
h3{font-size:1.08rem}a{color:#145aba}article,header{padding:1.25rem;background:white;
border:1px solid #dbe0e8;border-radius:12px;margin:.8rem 0}header{border-top:5px solid #205ca7}
aside,small{color:#516179}summary{cursor:pointer;font-weight:600}summary:focus-visible{outline:3px solid}
details{margin:.75rem 0}pre{padding:.85rem;background:#edf2f8;white-space:pre-wrap;tab-size:4}
b{color:#8b4400}code,pre{font-size:.9rem}li{margin:.25rem 0}hr{border:0;border-top:1px solid #ddd}
@media print{body{background:white}details>*{display:block}article{break-inside:avoid}}
"""


def _source(base, path, line, end=None):
    href = base + quote(path, safe='/') + '#L' + str(line)
    if end is not None:
        href += '-L' + str(end)
    return f'<a rel="noreferrer" href="{href}">{e(path)} L{line}' + (
        f'–{end}' if end is not None else '') + '</a>'


def _card(q, a, base):
    html = [f'<article id="{q["id"]}"><aside>{e(a["status"])} · {LABEL[a["result"]]}</aside>',
            f'<h3>{e(q["question"])}</h3>']
    if a['result'] in ('needs_review', 'rejected'):
        html.append('<b>' + e(' · '.join(a['flags'])) + '</b>')
    if a['status'] == 'not_found':
        html.append('<p>The reader reported no finding. Absence remains unproven.</p>')
    if a['rejected_claims']:
        html.append(f'<p>Withheld {a["rejected_claims"]} claims with missing or mismatched quotes.</p>')
    for claim in a['claims']:
        meaning = 'meaning unreviewed'
        if 'reviewer' in claim:
            meaning = f'{claim["meaning"]} according to {claim["reviewer"]} · {claim["reason"]}'
        html.append(f'<hr><small>Agent interpretation · {e(meaning)}</small>'
                    f'<p>{e(claim["answer"])}</p><details><summary>Matched source lines</summary>')
        for r in claim['citations']:
            html.append(_source(base, r['path'], r['start'], r['end']) +
                        '<pre>' + e(r['text']) + '</pre>')
        html.append('</details>')
    html.append(f'<p><strong>Reader limits</strong> · {e(a["limits"])}</p>')
    html.append(f'<details><summary>Searches and {a["static_sites"]} static candidates</summary>'
                f'<p>{e(q["evidence"])}</p><p>{e(" · ".join(a["flags"]))}</p><ul>')
    for s in a['searches']:
        links = ', '.join(_source(base, x['path'], x['line']) for x in s['examples'])
        html.append(f'<li>{s["origin"]} · <code>{e(s["pattern"])}</code> in '
                    f'{e(", ".join(s["paths"]))} · {s["matching_files"]}/{s["files"]} files {links}</li>')
    html.append(f'</ul>{a["outside_sites"]} static candidates outside cited lines<ul>')
    for site in a['examples']:
        html.append(f'<li>{e(site["rule"])} · {_source(base, site["path"], site["line"])}</li>')
    html.append('</ul></details><a href="#method">How to repeat this check</a></article>')
    return ''.join(html)


def render(report):
    req, counts = report['request'], report['counts']
    base = 'https://github.com/' + req['repo']
    commit = req['commit']
    agent = report['agent']
    tag = req['tag'] or 'Commit only'
    html = ['<!doctype html><html lang="en"><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">""",
            f'<title>Source review · {e(req["repo"])}</title><style>{STYLE}</style><main>',
            f'<header><aside>SOFTWARE EVIDENCE / SOURCE REVIEW</aside><h1>{e(req["repo"])}</h1>',
            '<p>Compare what the reader says with the code at this revision.</p>',
            f'<a href="{base}/tree/{commit}">{e(tag)} · {commit}</a>',
            f'<p>{counts["claims"]} claims with matching quotes · '
            f'{counts["needs_review"]} searches to review · {counts["rejected"]} rejected · '
            f'{counts.get("coverage_gap", 0)} coverage gaps</p>',
            '<strong>Review every interpretation.</strong> Matching lines do not verify meaning, '
            'execution or completeness. This is not a vulnerability assessment.',
            f'<p>{report["files"]} files searched · {len(report["skipped"])} skipped · '
            '<a href="#method">How this was checked</a> · <a href="report.json">JSON</a></p>']
    if 'judgments' in report:
        html.append('<p>Reviewer judgments · ' + e(str(report['judgments'])) + '</p>')
    comparison = report.get('comparison')
    if comparison and comparison['commit'] != commit:
        html.append('<b>Review needed · supplied release differs</b><pre>python3 -m portal qa export '
                    + e(req['repo']) + ' --git CLONE --tag ' + e(comparison['tag']) +
                    ' --out next-request.json</pre>')
    elif not comparison:
        html.append('<aside>Newer releases were not checked.</aside>')
    html.append('</header>')
    group = None
    for q, a in zip(req['questions'], report['answers'], strict=True):
        if group != q['group']:
            group = q['group']
            html.append('<h2>' + {'trust': 'Trust questions', 'behavior': 'Features and tests',
                                   'custom': 'Reviewer questions'}[group] + '</h2>')
        html.append(_card(q, a, base + '/blob/' + commit + '/'))
    html.extend(['<h2 id="method">How this was checked</h2>',
                 f'<p>Reader · {e(agent["name"])} {e(agent["version"])} · Question list v1</p>',
                 '<p>Exact lines were compared with Git blobs. Case-insensitive literal searches '
                 'cover readable UTF-8 files, including tests, documentation and bundled code. '
                 'Up to five examples per search and per candidate list are shown. A hit may be unrelated.</p>',
                 '<p>Static analyzer file and call counts · ',
                 e(str(report['analyzer'])), '</p><details><summary>Skipped files</summary><ul>'])
    html.extend(f'<li>{e(x["path"])} · {e(x["reason"])}</li>' for x in report['skipped'])
    html.extend(['</ul></details><p>Use the original request, response and pinned clone.</p>',
                 '<pre>python3 -m portal qa check response.json --request request.json --git CLONE</pre>',
                 f'<small>Request SHA-256 · {req["request_sha256"]}</small></main></html>'])
    return ''.join(html)
