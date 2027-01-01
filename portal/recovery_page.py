"""Static account of controlled publication failures, separate from live status."""
from html import escape as e
import re

from . import shell
from . import project_identity as identity
from .core import DIGEST, require
from .release_page import CSS, _time


_CHECKS = (('provider_unavailable', 'Provider unavailable'),
           ('tag_moved', 'Release tag moved'),
           ('worker_disagreement', 'Workers disagreed'))
_SITES = (('source', 'Source only'), ('behavior', 'Source and behavior tests'))

_STYLE = CSS + """
h1{margin-bottom:.75rem}h3{font-size:1.1rem;letter-spacing:-.02em}
h2{margin-bottom:.55rem}.lead{font-size:1.06rem;margin-bottom:1.3rem}
article .badge{display:inline-block;margin-top:.45rem}
ol{list-style:none;margin:1rem 0;padding:0}
li{padding:0 0 .9rem 1rem;border-left:3px solid #bdd9ce}
li:last-child{padding-bottom:0}li.incident{border-color:#e1a956}
time{display:block;color:var(--muted);font-size:.9rem;font-variant-numeric:tabular-nums}
details{margin-top:.9rem}summary{font-weight:600;cursor:pointer;color:var(--green)}
summary:focus-visible{outline:3px solid var(--green);outline-offset:3px}
dd,.command{padding:.5rem .7rem;background:#f1f7f4;border-radius:.4rem}
dd{margin-top:.25rem}.command{display:block;margin:.8rem 0}
.checks{margin:0}.checks div{padding:.7rem 0}.checks div+div{border-top:1px solid var(--line)}
.checks dt{margin:0 0 .25rem;color:inherit;font-size:1rem;font-weight:650}
.checks dd{background:none;padding:0}.links{gap:.4rem .85rem}
section:last-of-type{padding-bottom:.6rem}.pair{margin-bottom:0}
"""


def _site(key, name, record):
    start, failed, restored = (identity.timestamp(record[field])
                               for field in ('checked_at', 'failed_at', 'restored_at'))
    count, pin = record['file_count'], record['manifest_sha256']
    labels = (('original_sha256', 'Original index.html'),
              ('altered_sha256', 'Changed index.html'),
              ('restored_sha256', 'Restored index.html'),
              ('manifest_sha256', 'Original SHA256SUMS'),
              ('restored_manifest_sha256', 'Restored SHA256SUMS'))
    require(type(count) is int and count > 0 and start <= failed <= restored
            and record['changed_file'] == 'index.html' and record['status'] == 'unknown'
            and all(isinstance(record[k], str) and re.fullmatch(DIGEST, record[k]) for k, _ in labels)
            and record['original_sha256'] != record['altered_sha256']
            and record['original_sha256'] == record['restored_sha256']
            and record['restored'] is True and pin == record['restored_manifest_sha256'],
            'Cannot show an unconfirmed recovery')
    hashes = ''.join(f'<dt>{label}</dt><dd><code>{record[k]}</code></dd>' for k, label in labels)
    return f"""<article><h3>{name}</h3><strong class="badge">{count} {'file' if count == 1 else 'files'} matched after recovery</strong>
<ol role="list"><li><strong>Last successful check</strong> before failure{_time(start)}</li>
<li class="incident"><strong>Changed file detected</strong>{_time(failed)}
<span class="badge warn">Unknown at failure</span></li>
<li><strong>Restored and rechecked</strong>{_time(restored)}</li></ol>
<div class="links"><a href="{key}/index.html">Open {name.lower()} site</a>
<a href="{key}/SHA256SUMS" download aria-label="SHA256SUMS for {name.lower()}">SHA256SUMS</a></div>
<details><summary>Compare SHA-256 hashes</summary><dl>{hashes}</dl></details></article>"""


@shell.dressed('../', 'tests', external=lambda report: bool(report['origin']))
def render(report):
    origin = report['origin']
    identity.validate_origin(origin)
    run = '<p>Local rehearsal. No public deployment is recorded here.</p>'
    if origin:
        url = f"https://github.com/{origin['repo']}/actions/runs/{origin['run']}/attempts/{origin['attempt']}"
        run = (f'<p>Check the <a href="{e(url)}">publication run</a> for the separate '
               'checks of both sites on GitHub Pages after deployment.</p>')
    gates = []
    for (key, label), row in zip(_CHECKS, report['failures'], strict=True):
        require(row['case'] == key and row['rejected'] is True and row['control_passed'] is True,
                'Unexpected failure check')
        scope = 'Behavior workflow only' if key == 'worker_disagreement' else 'Both workflows'
        gates.append(f'<div><dt>{label} <span class="sub">· {scope}</span></dt>'
                     f'<dd>{e(row["check"])}</dd></div>')
    require(set(report['sites']) == {key for key, _ in _SITES}, 'Missing standalone site')
    cards = ''.join(_site(key, name, report['sites'][key]) for key, name in _SITES)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Recovery drill · Software evidence</title><style>{_STYLE}</style></head><body>
<header><nav><a href="../index.html">← Software evidence</a><a href="report.json">Drill report JSON</a></nav></header>
<main><p class="sub">Publication checks · Recovery drill</p>
<h1>Can we recover the last good site?</h1>
<p class="lead">Both copies matched their original hashes after restoration.</p>
<p class="demo"><strong>Controlled drill.</strong> These simulated failures happened before deployment.
Only the local test server (loopback) served the damaged copies. The times below describe the drill.</p>
<section><h2>When a published file changes</h2>
<p>The drill changed <code>index.html</code> on each test site. The verifier detected the mismatch.
Until recovery, the site’s integrity was unknown. The drill restored the saved files and checked them
against the original list of hashes.</p><div class="pair">{cards}</div></section>
<section><h2>When a refresh fails</h2>
<p>Each check accepted the control and rejected the faulty input. The previous evidence stayed available.</p>
<dl class="checks">{''.join(gates)}</dl></section>
<section><h2>Check the public copies</h2>{run}
<p>In a trusted generator checkout, replace <code>URL</code> with the site directory ending in a slash.
Replace <code>HASH</code> with the SHA-256 of its original <code>SHA256SUMS</code> from a separately saved record.</p>
<code class="command">python3 -B -S -m portal.deployed --base URL --expected HASH</code>
<p class="sub">A match checks the listed files at that moment. It cannot establish whether the application
is safe or whether newer evidence exists.</p></section></main></body></html>""".encode()
