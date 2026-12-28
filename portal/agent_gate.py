"""Bind both hosted artifacts to this workflow and replay their measured results."""
import os
import stat

from . import agent, agent_model, agent_protocol, agent_verifier
from .core import BASE, decode, encode, require, sha

_LIMIT = 65536


def _artifact(raw, digest):
    require(type(raw) is bytes and 0 < len(raw) <= _LIMIT and sha(raw) == digest,
            'Unexpected artifact bytes')
    item = decode(raw)
    require(isinstance(item, dict) and encode(item) == raw, 'Noncanonical artifact')
    return item


def check_pair(key, repo, run, evidence, author: bytes, review: bytes,
               author_digest: str, review_digest: str):
    """Recompute facts without trusting either opinion or granting publication credit."""
    try:
        require(key in agent.KEYS, 'Unknown application')
        agent.validate_run(run)
        proposal = _artifact(author, author_digest)
        saved = _artifact(review, review_digest)
        for item in (proposal, saved):
            require(item['project'] == key and item['state'] == 'pending_review'
                    and encode(item['workflow']) == encode(run), 'Wrong hosted run')
        require(proposal['schema'] == agent.SCHEMA and saved['schema'] == agent_protocol.VERIFIER
                and saved['origin'] == 'github_actions' and saved['proposal_sha256'] == author_digest
                and proposal['model']['name'] in agent_model.MODELS
                and saved['model']['name'] == agent_verifier.NAME, 'Unexpected artifact pair')

        # A fresh Pages build can change timestamps. Re-select the original UTC day's
        # operation and require the exact pinned identity and all measured values.
        context, packet = agent_verifier.check_input(key, proposal, repo, run, evidence)
        actual = agent_verifier.evaluation(context, packet, saved['review'],
                                          proposal['model']['token_limit'], run)
        require(encode(actual) == review, 'Review did not reproduce with the author token limit')
        return context, packet['proposal'], actual
    except agent.ERRORS + (IndexError, OverflowError, SyntaxError):
        raise ValueError('Hosted artifacts failed identity or replay checks') from None


def _read(folder, key):
    # On the Linux runner pin the directory descriptor before opening its child.
    directory = os.open(BASE / folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(key + '.json', flags, dir_fd=directory), 'rb') as handle:
            info = os.fstat(handle.fileno())
            require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= _LIMIT, 'Invalid artifact file')
            raw = handle.read(_LIMIT + 1)
            require(len(raw) == info.st_size, 'Artifact size changed')
            return raw
    finally:
        os.close(directory)


def load_pair(key, repo, run, evidence, env):
    """Read only the named app's two files and the matching job output hashes."""
    require(key in agent.KEYS, 'Unknown application')
    try:
        return check_pair(key, repo, run, evidence, _read('author-artifact', key),
                          _read('review-artifact', key), env.get('AUTHOR_' + key.upper()),
                          env.get('REVIEW_' + key.upper()))
    except OSError:
        raise ValueError('Missing or unreadable artifact pair') from None
