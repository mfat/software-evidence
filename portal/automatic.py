"""Public receipts contain reproducible measurements, never draft or reviewer prose."""
from datetime import date
import re

from . import agent, agent_behavior, agent_claims, agent_protocol, agent_queue, agent_tests, generated, historical
from .core import DIGEST, OID, TAG, encode, load, require, sha

SCHEMA = 'software-evidence/automatic-receipt/1'
CITED = 'software-evidence/automatic-receipt/2'
FIELDS = set('schema project tag record run revision attempt day author_sha256 review_sha256 '
             'filesha256 checks behavior driver_sha256 advisory decision'.split())
REASONS = {
    'measured': 'A fixed test exercised the release code with simulated inputs. The checks reproduced.',
    'structure': 'Two source properties survived independent replay. No fixed behavior test covers this call.',
    'incomplete': 'The workflow did not produce a complete, successful pair of reports.',
    'mismatch': 'The saved reports could not be verified against each other and the release.',
    'single': 'There was no distinct second source assertion with a working control.',
    'failed': 'The fixed test failed or could not run successfully.',
    'unknown': 'The test driver has no matching approved interpretation.',
}


def _test(item):
    require(item['results']==dict(original='pass',control='pass')
            and item['control']['observed']!=item['property']['equals'],'Control did not discriminate')
    return dict(choice=item['choice'],sha256=sha(encode(item)),line=item['line'],
                label=item['label'],control=item['control']['description'])


def _adapter(item):
    drivers = historical.ADAPTERS if historical.is_frozen(item) else agent_behavior.ADAPTERS
    return drivers.get(item['record']['id'])


def _facts(receipt):
    adapter = _adapter(receipt)
    if not adapter or receipt['behavior']!='pass':
        return []
    result = dict(outcome='pass',drivers={adapter['driver']:receipt['driver_sha256']})
    # Same pinned interpretation as the reviewer. No draft text is read.
    return agent_protocol.observations(dict(record=receipt['record'], reviewed_behavior=result,draft={'open':''}))['observed']


def _decision(item):
    if item['behavior'] in ('error','fail'):
        return 'failed'
    if len(item['checks'])!=2:
        return 'single'
    if item['behavior']=='not_run':
        return 'structure'
    return 'measured' if _facts(item) else 'unknown'


def _claims(item):
    """Construct only those statements supported by the exact approved measurements."""
    record, file = item['record'], item['filesha256']
    if item['decision']=='measured':
        return agent_claims.behavior_claims(record,file,item['driver_sha256'],_facts(item))
    if item['decision']=='structure':
        return [agent_claims.source_claim(record,file,test) for test in item['checks']]
    return []


def base(key,record,run,day,reason):
    return dict(schema=SCHEMA,project=key,tag=load()[0]['projects'][key]['tag'],
                record={k:record[k] for k in (*agent_queue._FIELDS,'id')},
                day=day,run=run['run'],revision=run['revision'],attempt=run['attempt'],
                decision=reason,author_sha256=None,review_sha256=None,filesha256=None,
                checks=[],behavior='not_run',driver_sha256=None,advisory='unavailable')


def issue(context, author, report):
    """Only call after check_pair reconstructed both artifacts from this run."""
    rec = context['record']
    item = base(rec['project'],rec,author['workflow'],author['day'],'incomplete')
    tests = [report['source_replay']]
    if report['second_source_test'] is not None:
        tests.append(report['second_source_test'])
    observed = report['behavior_replay']
    item.update(author_sha256=sha(encode(author)),review_sha256=sha(encode(report)),
                filesha256=context['filesha256'],checks=[_test(t) for t in tests],
                behavior=observed['outcome'],driver_sha256=next(iter(observed['drivers'].values()),None),
                advisory=report['review']['judgment'])
    item['decision'] = _decision(item)
    claims = _claims(item)
    if claims:
        cited = author['claim']
        require(cited in claims and cited['id']==report['citation'] and
                author['draft']['finding']==cited['text'] and
                author['draft']['support']==cited['line'],'Unverified statement or citation')
        item.update(schema=CITED,citation=cited['id'],selection=author['draft']['observation'],
                    claims=[c['id'] for c in claims])
    validate(item)
    return item


def validate(item, run=None):
    """Reject arbitrary extra fields, paths, promotions and self-asserted behavior."""
    require(type(item) is dict and item.get('schema') in (SCHEMA,CITED),'Bad receipt shape')
    cited = item['schema']==CITED
    require(set(item)==(FIELDS | {'citation','claims','selection'} if cited else FIELDS),'Bad receipt shape')
    key = item['project']
    rec = item['record']
    require(key in agent.KEYS and set(rec)=={'id',*agent_queue._FIELDS}
            and rec['rule'] is rec['observation'] is None and re.fullmatch(TAG,item['tag'])
            and re.fullmatch(OID,rec['commit']) and re.fullmatch(OID,rec['blob'])
            and re.fullmatch(DIGEST,rec['span_sha256'])
            and re.fullmatch(r'[a-zA-Z0-9_./-]{1,255}',rec['path'])
            and not set(rec['path'].split('/')).intersection({'','.','..'})
            and all(re.fullmatch(r'[a-zA-Z0-9_().<>]{1,180}',rec[k]) for k in ('function','symbol'))
            and all(type(rec[k]) is int and 0 < rec[k] < 10**8 for k in ('line','end','column'))
            and rec['line']<=rec['end'] and rec['topic'] in generated.TOPICS,'Bad source identity')
    agent_queue._check_record(rec,key,rec['commit'])
    origin = dict(repo=agent.REPO,**{k:item[k] for k in ('run','attempt','revision')})
    agent.validate_run(origin)
    pin = load()[0]['projects'][key]
    current = (item['tag'],rec['commit'])==(pin['tag'],pin['commit'])
    if run is not None:
        require(origin==run and current,'Unexpected workflow or release')
    else:
        require(current or historical.is_frozen(item),'Unexpected historical record')
    require(date.fromisoformat(item['day']).isoformat()==item['day'] and item['decision'] in REASONS,
            'Invalid day or decision')
    checks = item['checks']
    require(type(checks) is list and len(checks)<=2 and type(item['advisory']) is str,'Bad check array')
    if cited:
        require(item['decision'] in ('structure','measured'),'Withheld evidence cannot carry a citation')
    if item['decision'] in ('incomplete','mismatch'):
        require(not checks and item['behavior']=='not_run' and item['advisory']=='unavailable'
                and all(item[k] is None for k in ('author_sha256','review_sha256','filesha256','driver_sha256')),
                'Unverified run cannot contain claims')
        return
    require(item['advisory'] in agent_protocol.JUDGMENTS and checks
            and all(re.fullmatch(DIGEST,item[k]) for k in ('author_sha256','review_sha256','filesha256'))
            and item['review_sha256']!=item['author_sha256'],'Missing paired reports')
    for check in checks:
        require(set(check)=={'choice','sha256','line','label','control'}
                and type(check['choice']) is int and 1<=check['choice']<=6
                and type(check['line']) is int and 0<check['line']<10**8
                and re.fullmatch(DIGEST,check['sha256'])
                and all(re.fullmatch(r'[A-Za-z0-9 ._,()<>=!&*+\-]{1,768}',check[k])
                        for k in ('label','control')),'Bad source check')
    require(len({c['choice'] for c in checks})==len(checks)==len({c['sha256'] for c in checks}),
            'Duplicated source assertion')
    adapter = _adapter(item)
    if adapter:
        require(all(rec[k]==v for k,v in adapter['record'].items())
                and adapter['filesha256']==item['filesha256']
                and item['behavior'] in ('pass','fail','error')
                and re.fullmatch(DIGEST,item['driver_sha256']),'Unexpected fixed test')
    else:
        require(item['behavior']=='not_run' and item['driver_sha256'] is None,'No approved driver')
    require(item['decision']==_decision(item),'Publication exceeds the measurements')
    if cited:
        expected = [c['id'] for c in _claims(item)]
        require(expected and len(expected)==len(set(expected)) and item['claims']==expected
                and type(item['selection']) is int and 1<=item['selection']<=len(expected)
                and item['citation']==expected[item['selection']-1],'Unverified observation IDs')
        if item['decision']=='structure':
            require(item['citation']==expected[0],'Source draft selected a different check')
    elif run is not None:
        require(item['decision'] not in ('structure','measured'),'New findings require observation IDs')


def replay(item, repo, *, sources=None):
    """Verify a saved measurement without a model, network or the expiring artifacts."""
    validate(item)
    key = item['project']
    frozen = historical.is_frozen(item)
    row = dict(item['record'],state='unresolved',note=None)
    if frozen:
        context = agent_queue._prepare_pinned(row,repo,historical.RELEASES[key][1],sources=sources)
    else:
        context = agent_queue.prepare(row,repo,sources=sources)
    require(context['record']==item['record'],'Different source record')
    if not item['checks']:
        return 'withheld'
    require(context['filesha256']==item['filesha256'],'Different release file')
    for saved in item['checks']:
        actual = agent_tests.exercise(context,saved['choice'])
        require(encode(_test(actual))==encode(saved),'Source assertion or control did not replay')
    if item['decision'] in ('failed','unknown'):
        return 'withheld'
    result = (agent_behavior._run_adapter(context,repo,_adapter(item)) if frozen
              else agent_behavior.run(context,repo))
    require(result['outcome']==item['behavior'] and next(iter(result['drivers'].values()),None)
            ==item['driver_sha256'],'Behavior outcome or driver did not replay')
    return status(item)


def status(item):
    return {'measured':'behavior','structure':'source_only'}.get(item['decision'],'withheld')


def entry(item, pin):
    validate(item)
    rec = item['record']
    state = status(item)
    adapter = _adapter(item)
    checks = item['checks']
    if state=='behavior':
        facts = _facts(item)
        limit = adapter['limit']
    elif state=='source_only':
        facts = [c['label'] for c in checks]
        limit = agent_tests.SCOPE
    else:
        facts = []
        limit = 'This attempt establishes no behavior. Inspect the run before drawing a conclusion.'
    extra = {}
    if item['schema']==CITED:
        extra['claims'] = [dict(c,cited=c['id']==item['citation']) for c in _claims(item)]
        extra['open_question'] = agent_claims.question(adapter['driver'] if adapter else None)
    reason = REASONS[item['decision']]
    if state=='behavior' and adapter.get('integration'):
        extra['integration'] = adapter['integration']
        reason = 'A local integration test exercised the release code. The checks reproduced.'
    return dict(**extra,**{k:item[k] for k in ('project','tag','day','run','attempt','revision','behavior','advisory')},
                **{k:rec[k] for k in ('id','commit','path','line','symbol')},
                status=state,reason=reason,findings=facts,limit=limit,
                checks=checks,receipt_sha256=sha(encode(item)),
                current=pin['commit']==rec['commit'] and pin['tag']==item['tag'],
                driver=adapter['driver'] if adapter and item['driver_sha256'] else None)
