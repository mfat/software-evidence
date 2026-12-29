"""Compare a pair of archived observations without running a test or refreshing dates."""
from . import projects, release_history
from .core import encode, require, sha

SCHEMA = 'software-evidence/release-pair/1'


def _dependencies(side, evidence):
    """Exclude release-specific IDs, URLs, request hashes, clocks and publisher wording."""
    source, cases = side['source'], side['cases']
    plan, answer = evidence['plan'], evidence['answer']
    target, = [t for t in plan['targets'] if (t['path'], t['function']) ==
               (source['path'], source['function'])]
    selected = {case['id'] for case in cases}
    values = dict(
        component=side['component'],
        source_file=source['sha256'],
        function_body=source['span_sha256'],
        dependencies=source['dependencies'],
        examples=[[case['control'], case['input']] for case in cases],
        expectations=[case['expected'] for case in cases],
        other_checks=[c for c in target['cases'] if c['id'] not in selected],
        runtime=answer['environment'],
        runner=plan['programs'],
        generator=answer['generator']['sha256'],
        scanner=answer['scanner'],
    )
    return {key: sha(encode(value)) for key, value in values.items()}


def _side(chain, tag):
    rows = [node for node in chain if node[2]['tag'] == tag]
    if not rows:
        return dict(tag=tag, status='unavailable'), {}
    # The chain validator requires the evidence of every correction to match
    # its predecessor. Only take the wording and its date from the latest row.
    original, pack, record, _ = rows[0]
    latest = rows[-1][2]
    answer = pack['evidence']['answer']
    source = answer['source']
    side = dict(tag=tag, commit=record['commit'], status=record['status'],
                observed_at=record['observed_at'], original=original, latest=latest['id'],
                statement=latest['statement'], reason=latest['reason'], published_at=latest['published_at'],
                component=dict(path=source['path'], function=source['function']),
                source=source, cases=answer['cases'], limit=answer['limit'])
    return side, _dependencies(side, pack['evidence'])


def compare(archive, before, after):
    """Compare recorded pass/fail labels for matching examples, never infer actual returns."""
    require(projects._tag(before) != projects._tag(after), 'Choose two different releases')
    chain = release_history._load(archive)
    require(chain, 'No archived releases')
    first = chain[0][2]
    left, old = _side(chain, before)
    right, new = _side(chain, after)
    report = dict(schema=SCHEMA, project=first['project'], question=first['question'], demo=first['demo'],
                  before=left, after=right, outcomes='unavailable', changes=[], review=[])
    if not old or not new:
        return report
    for key in old:
        if old[key] != new[key]:
            report['changes'].append(key)
            report['review'].append(dict(state='open', dependency=key,
                                         before_sha256=old[key], after_sha256=new[key]))
    if (set(report['changes']) & {'component', 'examples', 'expectations'}
            or 'error' in (left['status'], right['status'])):
        report['outcomes'] = 'not_comparable'
    else:
        a, b = ([c['outcome'] for c in side['cases']] for side in (left, right))
        report['outcomes'] = 'same' if a == b else 'changed'
    return report
