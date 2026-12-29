"""Offline receipt for a single verify-answer invocation, including a stopped replay."""
from html import escape
from pathlib import Path
import re

from .core import DIGEST, require
from .projects import pin
from .verification_page import _CHECKS, _LABELS

_LABEL = dict(_LABELS,mismatch='Mismatch',unavailable='Unavailable')
_OUTCOMES = {
    'supported': ('Expectation supported','The example and control both met their predictions.'),
    'failed': ('Expectation failed','The same failure occurred again. At least one prediction was wrong.'),
    'error': ('Run error','The same run error occurred again. The answer remains unknown.'),
}
_STOPPED = {
    'missing_case': 'Missing case. The record lacks a required case or its result.',
    'digest_mismatch': 'The file differs from the independently supplied digest.',
    'source_unavailable': 'The verifier could not reproduce the source from the tagged clone.',
    'replay_unavailable': 'The isolated runner could not return a complete result.',
    'replay_mismatch': 'The new outcomes differed from the saved outcomes.',
    'publication_mismatch': 'The publisher, run or attempt differs from the selected publication.',
    'generator_mismatch': 'The generator differs from the recorded version.',
    'file_unavailable': 'The verifier could not read the answer file.',
    'plan_unavailable': 'The registration or approved test plan is unavailable.',
    'project_mismatch': 'The project differs from the approved registration.',
    'control_mismatch': 'The control differs from the approved example.',
    'platform_mismatch': 'The recorded platform differs from the approved test platform.',
    'file_mismatch': 'The source file differs from the approved file.',
    'tag_mismatch': 'The release tag differs from the approved tag.',
}
_CSS = """
main{max-width:780px;padding-block:2rem;overflow-wrap:anywhere}
h1{font-size:clamp(1.65rem,5vw,2.2rem);margin:.55rem 0 1rem;letter-spacing:-.03em}
h2{font-size:1.13rem;letter-spacing:-.02em}
.notice{background:var(--pale);border-left:4px solid var(--green);padding:1rem;margin-bottom:1rem}
.notice p{margin-top:.3rem}.warning{background:#fff5e2;border-color:#92410b}
.warning h2{color:#833605}dl{margin:0 0 1rem}
dl div{display:flex;justify-content:space-between;gap:.5rem;border-bottom:1px solid var(--line);padding:.55rem 0}
dd{margin:0;font-weight:600}.identifiers div{display:block;border:0}
.identifiers dt{font-size:.85rem;color:var(--dim)}.identifiers dd{font-weight:400}
"""


def _identifiers(result):
    # No source text, test inputs, free-form messages, paths or links in a receipt.
    fields=[]
    for field,label in [('sha256','Answer file SHA-256'),('id','Answer ID')]:
        value=result.get(field)
        if isinstance(value,str) and re.fullmatch(DIGEST,value):
            fields.append((label,value))
    if result['verification']['internal_consistency']=='match' and 'pin' in result:
        project=pin(result['pin'])
        fields.extend([('Repository and tag',project['repo']+' · '+project['tag']),
                       ('Release commit',project['commit'])])
    if not fields:
        return ''
    lines=''.join(f'<div><dt>{k}</dt><dd><code>{escape(v)}</code></dd></div>' for k,v in fields)
    return f'<section><h2>Record identifiers</h2><dl class="identifiers">{lines}</dl></section>'


def render(result):
    """Only verifier states and validated identifiers enter this document."""
    checks=result['verification']
    stopped='error' in result
    outcome=checks['expectation']
    if stopped:
        title='Verification stopped'
        heading='Answer unverified'
        detail=_STOPPED.get(result.get('reason'),'The verifier could not confirm this record.')
        scope='Any expectation shown comes from the saved record. This check did not confirm the answer.'
    else:
        require(outcome in _OUTCOMES and result['status']==outcome
                and all(checks[k]=='match' for k in ('internal_consistency','source_replay','behavioral_replay'))
                and checks['independent_digest'] in ('match','not_supplied'),
                'Inconsistent replay result')
        title='Replay matched'
        heading,detail=_OUTCOMES[outcome]
        scope=('The replay compared every approved case for this function. '
               'The expectation covers only the selected example and control.')
    warning=' warning' if stopped or outcome!='supported' else ''
    rows=''.join(f'<div><dt>{label}</dt><dd>{_LABEL[checks[key]]}</dd></div>' for key,label in _CHECKS)
    css=Path(__file__).with_name('explorer.css').read_text(encoding='utf-8')+_CSS
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{title} · {heading} · Answer verification</title><style>{css}</style></head>
<body><main><p class="sub">Answer verification · Exit code {int(stopped)}</p>
<h1>{title}</h1><div class="notice{warning}"><h2>{heading}</h2><p>{detail}</p></div>
<section><h2>Verification checks</h2><dl>{rows}</dl><p>{scope}</p></section>
{_identifiers(result)}</main></body></html>""".encode()
