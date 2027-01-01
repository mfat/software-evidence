"""Show verification results for a disposable synthetic project, separate from app reports."""
from html import escape as e
from pathlib import Path

from . import shell
from .core import require
from .project_identity import validate_origin
from .verification_page import _CHECKS, _LABELS

_STATES = dict(_LABELS,mismatch='Mismatch',unavailable='Unavailable')
_EDITS = ('file','tag','control','project','platform','generator')
_TRIALS = dict(good='Original answer',failed='Wrong prediction for the control',
               missing='Missing case',error='Run error',file='Source file hash',
               tag='Tag in the record',control='Predicted control value',project='Project ID',
               platform='Worker platform',generator='Generator hash',moved_tag='Tag moved in the clone',
               redated='Edited answer without a saved hash',retained='Same edit with the original hash')

CSS = """
body{overflow-wrap:anywhere}nav,main{max-width:1100px}nav{flex-wrap:wrap;padding-block:15px}
main a{text-decoration:underline;text-underline-offset:3px}
a:focus-visible,summary:focus-visible{outline-color:var(--green)}
.revision{margin:30px 0 12px}.revision strong{color:var(--green)}
h1{letter-spacing:-.035em;text-wrap:balance}p{max-width:79ch;margin:.6rem 0;color:#40574d}
.intro{font-size:1.04rem;margin:1.2rem 0 1.55rem;padding:.9rem 1.1rem;background:var(--pale);
 border-left:4px solid var(--green);max-width:none}.intro strong{display:block;color:var(--ink);margin-bottom:.2rem}
section{scroll-margin-top:12px}article{border-bottom:1px solid var(--line);padding:.85rem 0}
article:target{background:var(--pale)}article h3{font-size:1rem}
.grid{display:grid;grid-template-columns:minmax(0,1.9fr) repeat(5,minmax(0,1fr)) 4.2rem;
 gap:.55rem;align-items:center}article dl{display:contents}dl,dd{margin:0}
dt,.columns{font-size:.84rem;color:var(--dim);font-weight:550}
.columns{margin-top:1rem;padding:.6rem 0;background:var(--pale)}
.columns span:first-child{padding-left:.5rem}
article dt{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
article dd,article summary{font-size:.9rem}.muted{color:var(--dim)}
.match{color:var(--green);font-weight:600}.alert{color:#8c3318;font-weight:650}
article summary{color:var(--green);width:fit-content;margin-top:.3rem}
.exit{font:13px ui-monospace,monospace}.detail{margin:.6rem 0 0}
.hashes{margin-top:1rem}.hashes div{margin:.45rem 0}.recipe{background:var(--pale);font-size:.9rem}
@media(max-width:930px){
.columns{display:none}article .grid{grid-template-columns:minmax(0,1fr) auto;gap:.7rem}
article dl{grid-column:1/-1;grid-row:2;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.55rem}
article dt{position:static;clip-path:none;height:auto;width:auto}
article{border:1px solid var(--line);padding:1rem;border-radius:9px;margin-top:.65rem}
}
@media(max-width:510px){article dl{grid-template-columns:repeat(2,minmax(0,1fr))}}
"""


def _row(row):
    code,checks = row['scenario'],row['verification']
    fields = []
    for key,label in _CHECKS:
        value = checks[key]
        style = ('alert' if value in ('failed','error','mismatch') else
                 'match' if value in ('supported','match') else 'muted')
        fields.append(f'<div><dt>{label}</dt>'
                      f'<dd class="{style}">{_STATES[value]}</dd></div>')
    return f"""<article id="{code}">
<div class="grid"><h3>{_TRIALS[code]}</h3><dl>{''.join(fields)}</dl>
<span class="exit">Exit {e(str(row['exit_code']))}</span></div>
<details><summary>Input and CLI result</summary><div class="detail">
<p>Answer SHA-256 · <code>{e(row['sha256'])}</code></p>
<p>Reason · <code>{e(row['reason'])}</code></p></div></details></article>"""


def _run(origin):
    validate_origin(origin)
    if origin is None:
        return '', 'Local run', 'Use a trusted copy of the generator matching the SHA-256 below.'
    root = 'https://github.com/'+origin['repo']
    revision,run,attempt = origin['revision'],origin['run'],origin['attempt']
    return ('<a class="home" href="../projects/index.html">← Repository reports</a>',
            f'<a href="{root}/actions/runs/{run}/attempts/{attempt}">GitHub run {run} · attempt {attempt}</a>',
            f'Review the <a href="{root}/blob/{revision}/tools/verification_trials.py">trial code</a>. '
            f'Use a trusted copy of <a href="{root}/tree/{revision}">{origin["repo"]}</a> at <code>{revision}</code>.')


# A local run is not part of the published site and links nowhere else.
@shell.dressed(lambda report: '../' if report['origin'] else None, 'tests',
               external=lambda report: bool(report['origin']))
def render(report):
    """Render already checked trial results. Never reconstruct a verdict from the exit code."""
    rows = {row['scenario']:row for row in report['trials']}
    require(rows.keys()==_TRIALS.keys() and len(report['trials'])==len(rows),'Unexpected trial selection')
    back,run,checkout = _run(report['origin'])
    observed = report['observed_at']
    when = observed.replace('T',' ').replace('+00:00',' UTC')
    columns = ''.join(f'<span>{label}</span>' for _,label in _CHECKS)
    stopped = sum(rows[k]['exit_code']==1 and rows[k]['verification']['behavioral_replay']=='not_run'
                  for k in _EDITS)

    def group(*keys):
        return ('<div class="grid columns" aria-hidden="true"><span>Trial</span>'+columns+
                '<span>CLI</span></div>'+''.join(_row(rows[key]) for key in keys))

    css = Path(__file__).with_name('explorer.css').read_text(encoding='utf-8')+CSS
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Verification trials · Software evidence</title><style>{css}</style></head>
<body><header><nav>{back}<a href="#repeat">Repeat the trials</a>
<a class="download" href="report.json" download>Download JSON ↓</a></nav></header>
<main><div class="revision"><strong>Synthetic trials</strong> · <time datetime="{e(observed)}">{e(when)}</time> · {run}</div>
<h1>Can the verifier catch altered evidence?</h1>
<p class="intro"><strong>The verifier rejected {stopped} of {len(_EDITS)} single-field changes before replay.</strong>
These trials test the verifier using a temporary Git repository. Application results are reported separately.</p>
<section><h2>What a matching replay means</h2>
<p>A fresh clone supplies the source. A behavioral match means the same outcomes occurred again.
The example predicts true for <code>on</code> and false for <code>off</code>. One function returns true for both.
Another raises an error on <code>off</code>. A missing case stops verification before replay.</p>
<p class="sub">Exit 0 means the requested checks agreed. Exit 1 means verification stopped or found a difference.</p>
{group('good','failed','missing','error')}</section>
<section><h2>One change at a time</h2>
<p>Each of the first six trials changes one field in the original answer. With no separate hash supplied, the verifier must detect the change from the record and trusted inputs.
The last trial keeps the answer intact and moves the tag to a different commit in the clone.</p>
{group(*_EDITS,'moved_tag')}</section>
<section><h2>Why keep a separate hash?</h2>
<p>These trials change the observation time and rebuild the report, catalog and site hashes.
The synthetic timestamps are fixed so separate runs can reproduce the input files.
The recorded behavior still agrees with a fresh run. Comparing the edited answer with the original SHA-256 reveals the change.</p>
{group('redated','retained')}
<dl class="hashes"><div><dt>Original answer SHA-256</dt><dd><code>{e(rows['good']['sha256'])}</code></dd></div>
<div><dt>Edited answer SHA-256</dt><dd><code>{e(rows['redated']['sha256'])}</code></dd></div></dl></section>
<section id="repeat"><h2>Repeat the trials</h2>
<p>{checkout} Run this command in the generator directory with Git, Python 3.12 and Docker on a disposable Linux x86-64 machine.</p>
<code class="recipe">python3 -B -m tools.verification_trials --out trial-results</code>
<dl class="hashes"><div><dt>Generator SHA-256</dt><dd><code>{e(report['generator_sha256'])}</code></dd></div>
<div><dt>Synthetic project commit</dt><dd><code>{e(report['fixture_commit'])}</code></dd></div>
<div><dt>Worker platform and image</dt><dd><code>{e(report['platform'])}</code> · <code>{e(report['image'])}</code></dd></div></dl>
</section><footer>These results cover the listed changes only. They cannot authenticate a publisher or establish application safety.</footer>
</main></body></html>""".encode()
