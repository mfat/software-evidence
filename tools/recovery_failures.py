"""Isolated publication failures. No external API, worker or target code runs."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import URLError

from portal import behavior, behavior_agent, project_identity, projects, refresh, trials
from portal.core import encode, require, sha
from portal.recovery_site import CASES
from tools.verification_trials import PAIR, SOURCE, TIME, _git


def _reject(case, expected, attempt):
    """Only the expected gate may stop a trial. Infrastructure failures must escape."""
    try:
        attempt()
    except ValueError as error:
        if str(error) != expected:
            raise ValueError('Unexpected failure during ' + case) from None
        return dict(case=case, check=CASES[case], rejected=True, control_passed=True)
    raise ValueError('Invalid publication accepted during ' + case)


def _provider(pin):
    repo = pin['repo']
    routes = {
        '': dict(private=False, full_name=repo, default_branch='main'),
        'git/ref/tags/v1': dict(object=dict(type='commit', sha=pin['commit'])),
        'branches/main': dict(commit=dict(sha=pin['commit'])),
        'releases/latest': dict(tag_name='v1'),
    }

    def transport(name, route):
        require(name == repo, 'Wrong provider fixture')
        if route == 'branches/main' and offline:
            raise URLError('Synthetic provider outage')
        return routes[route]

    # Retain the project's real retry and error handling, substituting just I/O and delays.
    offline = False
    with patch.object(refresh, 'github', transport), patch.object(projects, 'sleep'):
        good = projects.observe(pin)
        require(good['latest_commit'] == good['commit'] == pin['commit'], 'Provider control failed')
        offline = True
        return _reject('provider_unavailable',
                       'GitHub unavailable for ' + repo, lambda: projects.observe(pin))


def _tag(pin, root):
    snapshot = dict(projects.observe(pin, root), checked_at=TIME)
    report = projects.collect(pin, snapshot, root)

    def replay():
        return projects.verify(report, pin['id'], root)

    require(replay()['verification']['source_replay'] == 'match', 'Tag control failed')
    # Same bytes, different revision. A content-only comparison would miss this.
    _git(root, 'commit', '--allow-empty', '-qm', 'Another revision')
    _git(root, 'update-ref', 'refs/tags/v1', 'HEAD', pin['commit'])
    require(projects.local_tag(root, 'v1') != pin['commit'], 'Tag did not move')
    return _reject('tag_moved', 'Local release tag mismatch', replay)


def _workers(pin, root):
    entries = list(behavior.release_files(pin, root))
    target = behavior.chosen(pin, entries, 'switch.py:enabled')
    request = behavior_agent.request(pin, target)
    reply = dict(request_sha256=sha(encode(request)), pairs=[PAIR])
    draft = behavior_agent.draft(pin, target, request, reply)
    plan = behavior.discover(pin, entries, drafts=[draft], examples_only=True)
    key = pin['id']

    def receipt(states):
        result = dict(plan_sha256=sha(encode(plan)), states=[states])
        return encode(dict(schema=behavior.RECEIPT, origin=None,
                           generator_sha256=project_identity.generator_digest(), projects={key: result}))

    def agree(primary, reverse):
        return behavior.agreed({key: plan}, None, primary, sha(reverse), observed_at=TIME)[key]

    # Both synthetic receipts are valid on their own, including a measured failure.
    good, failed = receipt('PP'), receipt('PF')
    require(agree(good, good)['counts']['pass'] == 2 and agree(failed, failed)['counts']['fail'] == 1,
            'Worker control failed')
    return _reject('worker_disagreement',
                   'Independent behavior runs disagreed', lambda: agree(good, failed))


def run():
    with TemporaryDirectory(prefix='recovery-trials-') as tmp:
        root = Path(tmp)
        _git(root, 'init', '-q', '--template=', '--object-format=sha1', '-b', 'main')
        (root / 'switch.py').write_bytes(SOURCE)
        _git(root, 'add', 'switch.py')
        _git(root, 'commit', '-qm', 'Synthetic release')
        _git(root, 'tag', 'v1')
        pin = projects.register('example/fixture', tag='v1', local=root)
        require(pin['commit'] == trials.FIXTURE, 'Unexpected synthetic release')
        provider = _provider(pin)
        workers = _workers(pin, root)
        return [provider, _tag(pin, root), workers]
