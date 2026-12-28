"""Construct statements from replayable checks. Model output may only select one."""
import re

from . import agent_behavior, agent_tests
from .core import BASE, encode, require, sha


def observations(proposal):
    """Translate only the assertions of these exact, freshly replayed test drivers."""
    checked = proposal['reviewed_behavior']
    facts, overlaps = [], []
    if checked['outcome']=='pass':
        if checked['drivers']=={'probes/agent_website.c':
                                '2f607c885343ff2bbb2be75c10027048bfdd68d484a7fe6d5b08d8424fd8301f'}:
            facts = ['Website with plugin details requested one launch of the plugin address.',
                     'Website without plugin details requested zero launches.',
                     'Close with plugin details was tested. It requested zero launches.']
            if re.search(r'\bclose\b',proposal['draft']['open'],re.I):
                overlaps.append('The open question mentions Close. The test already measured launch requests for Close.')
        elif checked['drivers']=={'probes/agent_registry.py':
                                  '746b1e4255c95775245f52568868576d0a842a9a9a2bc9abdbeb4463d243daae'}:
            facts = ['HEAD read the simulated body zero times. GET read it once.',
                     'Each call supplied 15 as the timeout. No delay or timeout failure was simulated.']
        elif checked['drivers']=={'probes/agent_terminal.py':
                                  '0c04950f30412a2916908e3bae1d2e2911d9782aafebc9ed9a279ffd10544f32'}:
            facts = ['The macOS path requested a new Ghostty session with the command and merged environment, then requested activation.',
                     'A launch error returned failure and skipped activation.']
        elif checked['drivers']=={'probes/agent_tools.py':
                                  '0b1c191d1aac3d9e74da34e38f1695704a0deb110ba4d64e3370a32cc2716373'}:
            facts = ['With a tool path, only verbose mode requested the sshpass version. The request specified a two-second timeout.',
                     'With no tool path, even verbose mode skipped the request.']
        elif checked['drivers']=={'probes/agent_catalog.c':
                                  '1eaf56f849d969c9e95eb043071e0f5d2acfca3869992d7d29635db13f59f6bc'}:
            facts = ['The default request allowed HTTPS. The local override allowed HTTPS and local files.',
                     'Both specified 60 seconds and 10 MiB. A simulated failed transfer returned an error and no data.']
        elif checked['drivers']=={'probes/agent_hotkey.c':
                                  'd9ace3659bb71f137065a21171ea334adf8beb20e601a8c1f6c1173acf334c86'}:
            facts = ['The shortcut helper requested Close once for an active session and skipped Close without one.',
                     'It dropped the connection. Stopping again sent no further requests.']
        else:
            # A reusable driver can cover several decisions. A matching program
            # digest alone cannot tell which one the run actually exercised.
            rec = proposal.get('record', {})
            adapter = agent_behavior.ADAPTERS.get(rec.get('id'))
            if (adapter and 'driver_sha256' in adapter and
                    all(rec.get(k)==v for k,v in adapter['record'].items()) and
                    checked['drivers']=={adapter['driver']:adapter['driver_sha256']}):
                facts = list(adapter['facts'])
    return dict(observed=facts,possible_overlap=overlaps)


def _claim(record, filesha256, kind, text, line, proof):
    # The same driver, text or line on another release is a different observation.
    statement = dict(kind=kind, text=text, line=line)
    binding = dict(schema='software-evidence/observation/1', record=record['id'],
                   file=filesha256, proof=proof, statement=statement)
    return dict(statement,id=sha(encode(binding)))


def behavior_claims(record, filesha256, driver, facts):
    return [_claim(record,filesha256,'behavior',text,record['line'],driver) for text in facts]


def source_claim(record, filesha256, test):
    return _claim(record,filesha256,'source',test['label'],test['line'],test['sha256'])


def published_behavior(context, daily):
    """Rebuild a checked result at site build time without running app code."""
    record = context['record']
    adapter = agent_behavior.ADAPTERS.get(record['id'])
    if not adapter:
        return agent_behavior._run_adapter(context,None,None)
    report = daily[record['id']]
    require(report['outcome'] in ('pass','fail','error') and
            all(record[k]==v for k,v in adapter['record'].items())
            and context['filesha256']==adapter['filesha256']
            and sha((BASE/adapter['driver']).read_bytes())==report['driver_sha256'],
            'Unbound published measurement')
    return dict(outcome=report['outcome'],drivers={adapter['driver']:report['driver_sha256']},
                method=adapter['method'],limit=adapter['limit'],
                **{k:adapter[k] for k in ('integration',) if k in adapter})


def measure(context, repo, options, *, daily=None):
    """Run every offered source control and the single allowlisted behavior suite first."""
    record, file = context['record'], context['filesha256']
    checks, assertions = {}, {}
    for option in options:
        t = agent_tests.exercise(context,option['id'])
        require(t['record']==record['id'] and t['filesha256']==file
                and t['results']==dict(original='pass',control='pass')
                and t['control']['observed']!=t['property']['equals'], 'Unconfirmed source observation')
        checks[t['choice']] = t
        assertions[t['choice']] = source_claim(record,file,dict(t,sha256=sha(encode(t))))
    require(checks,'No source observations')
    behavior = agent_behavior.run(context,repo) if daily is None else published_behavior(context,daily)
    facts = observations(dict(record=record,reviewed_behavior=behavior,draft={'open':''}))['observed']
    claims = behavior_claims(record,file,next(iter(behavior['drivers'].values()),None),facts)
    return dict(checks=checks,sources=assertions,behavior=behavior,claims=claims)


def bind(answer, evidence):
    choice, selection = answer['choice'],answer['observation']
    claims = evidence['claims']
    require(type(choice) is int and choice in evidence['checks'] and
            type(selection) is int and 1<=selection<=max(1,len(claims)),
            'Unsupported observation selection')
    fact = claims[selection-1] if claims else evidence['sources'][choice]
    scope = evidence['behavior']['limit'] if claims else agent_tests.SCOPE
    return dict(answer, support=fact['line'], finding=fact['text'], limit=scope), fact


# Fixed questions only. Model-written language never enters a public record.
QUESTIONS = {
    'probes/integration_guard.c': 'How does recovery work when a real plugin fails during startup?',
    'probes/integration_bus.c': 'How would the installed desktop portal respond to a shortcut request?',
    'probes/integration_openssh.py': 'What happens when the full application uses this configuration for a login?',
    'probes/integration_ipc.py': 'Do separate installed client and daemon processes behave the same way?',
    'probes/agent_registry.py': 'How does the client handle a real server that stalls before sending a reply?',
    'probes/matrix_filelink.c': 'Which application, if any, does the desktop actually start after the request?',
    'probes/agent_website.c': 'What happens if there is no browser registered on the desktop?',
    'probes/matrix_subprocess.py': 'How does the installed command respond when its credential service is unavailable?',
    'probes/matrix_plugins.c': 'How do real plugins behave when the application changes state?',
}


def question(driver):
    if driver:
        return QUESTIONS.get(driver,'What happens when the simulated services are replaced with real ones?')
    return 'Under which conditions does this call run, and what does its recipient actually receive?'
