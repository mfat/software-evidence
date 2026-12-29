"""Rehearse recovery on private HTTP copies of two verified standalone sites."""
import argparse
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from portal import deployed, project_identity as identity, project_site, recovery, recovery_page
from portal.core import encode, require, sha
from portal.recovery_site import ALTERED, SCHEMA
from tools import recovery_failures


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextmanager
def _serve(directory):
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(_Quiet, directory=directory)) as server:
        thread = Thread(target=server.serve_forever, args=(.05,), daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}/'
        finally:
            server.shutdown()
            thread.join()


def _recover(live, artifact, good):
    base, pin, hashes = good['base'], good['manifest_sha256'], good['files']
    last = deployed.verify(base, pin)
    require(last['files'] == hashes, 'Refresh failure displaced the last good site')
    changed = live / 'index.html'
    changed.write_bytes(ALTERED)
    damaged = sha(changed.read_bytes())
    require(damaged == sha(ALTERED) != hashes['index.html'], 'Unexpected altered bytes')
    rejected = artifact.parent / 'rejected'
    try:
        deployed.verify(base, pin, keep=rejected)
    except ValueError as exc:
        if str(exc) != 'Deployed file hash mismatch: index.html':
            raise
        failed_at = deployed.now()
    else:
        raise ValueError('Verifier accepted the changed file')
    require(not rejected.exists(), 'Damaged site promoted')

    restored = artifact.parent / 'restored'
    require(recovery.restore(artifact, pin, restored) == good, 'Last good receipt changed')
    live.rename(artifact.parent / 'damaged')
    restored.rename(live)
    after = deployed.verify(base, pin)
    require(after['files'] == hashes and after['manifest_sha256'] == pin, 'Restored hashes differ')
    return dict(manifest_sha256=pin, file_count=len(hashes), checked_at=last['checked_at'],
                failed_at=failed_at, restored_at=after['checked_at'], status='unknown', restored=True,
                changed_file='index.html', original_sha256=hashes['index.html'], altered_sha256=damaged,
                restored_sha256=after['files']['index.html'], restored_manifest_sha256=after['manifest_sha256'])


def run(source, behavior, *, actions=False):
    reports, tests = project_site.read_site(source, with_tests=True)
    pins = {k: r['project'] for k, r in reports.items()}
    measured, results = project_site.read_site(behavior, registry=pins, with_tests=True)
    require(not tests and results, 'Expected source-only and behavior publications in that order')
    origin = identity.origin() if actions else None
    if actions:
        identity.check_revision(origin)
    where = next(iter(reports.values()))['origin']
    require(where == next(iter(measured.values()))['origin'] and (not actions or origin == where),
            'Mismatched workflow origin')
    with TemporaryDirectory(prefix='recovery-drill-') as tmp:
        root = Path(tmp).resolve()
        live = root / 'live'
        saved = {}
        with _serve(live) as base:
            for name, path, data, records in [('source', source, reports, tests),
                                              ('behavior', behavior, measured, results)]:
                pin = sha((Path(path) / deployed.MANIFEST).read_bytes())
                require(project_site.save(live / name, data, records) == pin, 'Site changed during validation')
                artifact = root / name / 'artifact'
                artifact.mkdir(parents=True)
                good = deployed.verify(base + name + '/', pin, keep=artifact / 'site')
                (artifact / 'receipt.json').write_bytes(encode(good))
                saved[name] = artifact, good
            failures = recovery_failures.run()
            sites = {name: _recover(live / name, *saved[name]) for name in saved}
    report = dict(schema=SCHEMA, origin=origin, failures=failures, sites=sites)
    recovery_page.render(report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--behavior', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True, help='New JSON file outside both sites')
    parser.add_argument('--actions', action='store_true')
    args = parser.parse_args(argv)
    deployed._new_target(args.out)
    require(not any(args.out.resolve().is_relative_to(path.resolve()) for path in (args.source, args.behavior)),
            'Write the drill report outside both sites')
    report = run(args.source, args.behavior, actions=args.actions)
    with args.out.open('xb') as stream:
        stream.write(encode(report))
    print('Both private sites matched every original hash after recovery.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from None
