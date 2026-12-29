"""Check the saved rehearsal without depending on network access or today's application tags."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import core, release_history
from tools import replay_release_trial, verify_release_trial as trial


class Trial(TestCase):
    def test_real_history_is_nested_and_separate_from_current_answers(self):
        directory = Path(self.enterContext(TemporaryDirectory())) / 'site'
        core.build(directory, *core.load(), no_trust=True, with_releases=True)
        self.assertEqual(core.verify(directory)['site'], 'match')
        catalog = core.read(directory / 'catalog.json')
        self.assertIn('href="releases/index.html"', (directory / 'index.html').read_text())
        section = catalog['release_history']
        self.assertEqual(core.sha((directory / section['path']).read_bytes()), section['sha256'])
        with redirect_stdout(StringIO()):
            trial.verify(directory / 'releases')
        leaf = next((directory / 'releases/versions').glob('*/result.json'))
        leaf.write_bytes(leaf.read_bytes() + b' ')
        files = {p.relative_to(directory).as_posix(): p.read_bytes()
                 for p in directory.rglob('*') if p.is_file()}
        (directory / 'SHA256SUMS').write_bytes(core.inventory(files))
        with self.assertRaises(ValueError):
            core.verify(directory)

    def test_cannot_drop_an_original_link_or_substitute_a_newer_receipt(self):
        first = core.read(trial.PROOF / 'published-a.json')
        rows = core.decode(release_history.render(core.DATA / 'releases')['catalog.json'])['entries'][:1]
        pins = [trial.PROOF / 'manifest-a.json']
        expected = core.read(pins[0])['files']
        trial.check_receipt(first, rows, pins, expected)
        for change in ('file', 'tag', 'manifest', 'origin', 'index'):
            saved = deepcopy(first)
            if change == 'file':
                saved['url_check']['files'].popitem()
            elif change == 'tag':
                saved['missing'].remove('v4.8.0')
            elif change == 'index':
                saved['index']['index.html'] = '0' * 64
            elif change == 'manifest':
                saved['url_check']['manifests'] = [core.sha((trial.PROOF / 'manifest-b.json').read_bytes())]
            else:
                saved['publication']['repo'] = 'other/project'
            with self.subTest(change=change), self.assertRaises(ValueError):
                trial.check_receipt(saved, rows, pins, expected)

    def test_even_agreeing_worker_outcomes_must_match_the_preserved_results(self):
        website = Path(self.enterContext(TemporaryDirectory())) / 'history'
        core.write_tree(website, release_history.render(core.DATA / 'releases'), release_history.SCHEMA)
        def altered(path):
            original = core.read(path)
            if path.name == 'measurements.json':
                for record in original:
                    record['execution']['states'] = ['FF']
            return original
        with patch.object(trial, 'read', side_effect=altered), self.assertRaisesRegex(ValueError, 'two-worker'):
            trial.verify(website)

    def test_archived_replay_stops_before_network_on_wrong_generator_or_plan(self):
        with patch.object(replay_release_trial, 'clone_tag') as clone, \
             patch.object(replay_release_trial.inventory_git, '_git', return_value=b'0' * 40) as git:
            with self.assertRaisesRegex(ValueError, 'measurement revision'):
                replay_release_trial.replay(core.BASE)
            git.return_value = replay_release_trial.GENERATOR.encode()
            with patch.object(replay_release_trial, 'TRIALS', [('a', '1' * 64)]), \
                    self.assertRaisesRegex(ValueError, 'approved plan'):
                replay_release_trial.replay(core.BASE)
            clone.assert_not_called()
