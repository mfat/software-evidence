"""Shared verification summary for the three portable record types."""
from html import escape as e
import re

from .core import DIGEST, require
from .project_identity import validate_origin, verdicts


CSS = """
.checks{margin:1rem 0;padding:.9rem 1rem;background:var(--pale);border-radius:9px}
.checks dl{margin:.65rem 0}.checks dt{font-size:.88rem;color:var(--dim);font-weight:500}
.checks dd{margin:0;font-weight:600}.checks details dd{margin-bottom:.5rem}
.checks .scope{margin-bottom:0}.checks p{margin:.45rem 0}
.checklist{display:grid;gap:.45rem;grid-template-columns:repeat(5,minmax(0,1fr))}
@media(max-width:810px){.checklist{grid-template-columns:repeat(2,minmax(0,1fr))}}
"""

_CHECKS = [('internal_consistency','Internal consistency'),('independent_digest','Independent digest'),
           ('source_replay','Source replay'),('behavioral_replay','Behavioral replay'),('expectation','Expectation')]
_LABELS = {'match':'Match','not_supplied':'Not supplied','not_run':'Not run','not_applicable':'Not applicable',
           'supported':'Supported','failed':'Failed','error':'Run error'}


def digest(value):
    require(isinstance(value,str) and re.fullmatch(DIGEST,value), 'Invalid checksum')
    return value


def _links(generator, origin):
    validate_origin(origin)
    if origin is None:
        require(generator['repo'] is None and generator['revision'] is None,'Unexpected local generator reference')
        return ('Local run', 'Use a trusted copy of the generator matching the SHA-256 in this record.', None)
    repo,rev,run,attempt = (origin[k] for k in ('repo','revision','run','attempt'))
    require((generator['repo'],generator['revision'])==(repo,rev),'Generator differs from the recorded run')
    root = 'https://github.com/'+repo
    return (f'<a href="{root}/actions/runs/{run}/attempts/{attempt}">GitHub run {run} · attempt {attempt}</a>',
            f'Use a trusted checkout of <a href="{root}/tree/{rev}">{repo}</a> at exactly <code>{rev}</code>.',
            f'{root}/blob/{rev}')


def panel(data, kind, expectation='not_applicable'):
    """Keep the producer's saved result separate from checks a reader can perform."""
    require(data['schema']==f'software-evidence/{kind}/2', 'Unexpected record schema')
    checks = data['verification']
    require(checks==verdicts(expectation),'Inconsistent verification results')
    rows = ''.join(f'<div><dt>{label}</dt><dd>{_LABELS[checks[key]]}</dd></div>' for key,label in _CHECKS)
    generator,scanner,env = data['generator'],data['scanner'],data['environment']
    run,checkout,tool = _links(generator,data['origin'])
    observed = data['observed_at']
    extra = ''
    if kind=='project':
        require(observed==data['snapshot']['checked_at'],'Wrong snapshot time')
        when = 'Source snapshot'
    else:
        require(env['image']==data['image'],'Inconsistent test environment')
        when = 'Primary test run finished'
        roots = ', '.join(map(e,data['project']['roots']))
        extra = f"""<dt>Registered source paths</dt><dd><code>{roots}</code></dd>
<dt>Test plan schema</dt><dd><code>{e(data['plan_schema'])}</code></dd>
<dt>Test plan SHA-256</dt><dd><code>{digest(data['plan_sha256'])}</code></dd>
<dt>Container image</dt><dd><code>{e(data['image'])}</code></dd>"""
    timestamp = 'Time unavailable'
    if observed:
        readable = observed.replace('T',' ').replace('+00:00',' UTC')
        timestamp = f'{when} · <time datetime="{e(observed)}">{e(readable)}</time>'
    publication = ''
    if tool:
        origin = data['origin']
        pin = f"{origin['repo']}@{origin['run']}.{origin['attempt']}"
        publication = ('<p>To check the publisher, run and attempt, first confirm them independently. '
                       f'Then add <code>--publication {pin}</code> to the verification command.</p>')
    return f"""<div class="checks"><strong>Checks in the saved record</strong>
<dl class="checklist">{rows}</dl>
<p class="sub">Internal consistency covers the record’s structure and calculations. The replay rows refer to fresh checks you run yourself.
Add <code>--expected HASH</code> to the verification command if you obtained the JSON file’s SHA-256 independently.</p>
<p class="sub">{timestamp} · {e(env['platform'])} · Python {e(env['python'])} · {run}</p>
<details class="scope"><summary>Record and tool identifiers</summary>{publication}<dl>
<dt>Record schema</dt><dd><code>{e(data['schema'])}</code></dd>
<dt>Generator SHA-256</dt><dd><code>{digest(generator['sha256'])}</code></dd>
<dt>Scanner version</dt><dd><code>{e(scanner['version'])}</code></dd>
<dt>Scanner SHA-256</dt><dd><code>{digest(scanner['sha256'])}</code></dd>
{extra}</dl></details></div>""",checkout,tool
