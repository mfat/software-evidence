"""Fixed call-site reference set from three pinned releases. None = no internal target."""

import json
import sys
from pathlib import Path

CASES = {
    'sshpilot': {
        'src/sshpilot/actions.py': [
            (560, 'SshCopyIdWindow', 'sshcopyid_window.py:SshCopyIdWindow.__init__')
        ],
        'src/sshpilot/main.py': [
            (
                325,
                'self._update_accelerators_enabled_flag',
                'main.py:SshPilotApplication._update_accelerators_enabled_flag',
            ),
            (
                362,
                'self._create_advanced_config_at_action',
                'main.py:SshPilotApplication._create_advanced_config_at_action',
            ),
            (488, 'self.quit', 'main.py:SshPilotApplication.quit'),
            (690, 'self._load_app_style', 'main.py:SshPilotApplication._load_app_style'),
        ],
        'src/sshpilot/window.py': [
            (5867, 'SshCopyIdWindow', 'sshcopyid_window.py:SshCopyIdWindow.__init__'),
            (6751, 'SshCopyIdWindow', 'sshcopyid_window.py:SshCopyIdWindow.__init__'),
        ],
        'src/sshpilot/sshcopyid_window.py': [(88, 'self.set_transient_for', None)],
    },
    'tvhplayer': {
        'tvhplayer/tvhplayer.py': [
            (8222, 'MediaInfoDialog', 'media_info.py:MediaInfoDialog.__init__'),
            (8625, 'AboutDialog', 'about_dialog.py:AboutDialog.__init__'),
            (11241, 'TVHeadendClient', 'tvhplayer.py:TVHeadendClient.__init__'),
        ],
        'tvhplayer/media_info.py': [
            (50, 'self._finish', 'media_info.py:MediaInfoDialog._finish'),
            (60, 'self._finish', 'media_info.py:MediaInfoDialog._finish'),
            (63, 'self._cancel', 'media_info.py:MediaInfoDialog._cancel'),
            (64, 'self.view.setPlainText', None),
            (67, 'self._poll_timer.stop', None),
        ],
    },
    'flickterm': {
        'src/main.c': [
            (11, 'flick_startup_mark', 'flick-application.c:flick_startup_mark'),
            (12, 'flick_diagnostics_init', 'flick-diagnostics.c:flick_diagnostics_init'),
            (13, 'flick_bundle_setup', 'flick-bundle.c:flick_bundle_setup'),
            (15, 'flick_application_new', 'flick-application.c:flick_application_new'),
            (17, 'g_application_run', None),
            (
                18,
                'flick_application_get_exit_status',
                'flick-application.c:flick_application_get_exit_status',
            ),
        ],
        'src/flick-application.c': [
            (913, 'flick_diagnostics_start', 'flick-diagnostics.c:flick_diagnostics_start'),
            (925, 'gdk_display_get_default', None),
        ],
    },
}


def measure(site):
    result = {}
    for project, files in CASES.items():
        doc = json.loads((site / project / 'report.json').read_bytes())
        pin = json.loads((Path('data/projects') / (project + '.json')).read_bytes())
        if doc['release']['commit'] != pin['commit']:
            raise ValueError('Wrong release')
        review = doc['review']
        fns = review['functions']
        answers = []
        for path, rows in files.items():
            for line, name, want in rows:
                matches = [
                    idx
                    for f in fns
                    if f['path'] == path
                    for l, s, idx in f['calls']
                    if (l, s) == (line, name)
                ]
                if len(matches) != 1:
                    raise ValueError((path, line, name, matches))
                idx = matches[0]
                got = None if idx is None else Path(fns[idx]['path']).name + ':' + fns[idx]['name']
                answers.append([path, line, name, want, got])
        good = sum(w == g and w is not None for *_, w, g in answers)
        linked = sum(g is not None for *_, w, g in answers)
        positive = sum(w is not None for *_, w, g in answers)
        graph = review['graph']
        result[project] = {
            'commit': pin['commit'],
            'correct': sum(w == g for *_, w, g in answers),
            'true_links': good,
            'links': linked,
            'expected_links': positive,
            'precision': good / linked if linked else None,
            'recall': good / positive,
            'operations': len(graph['effects']),
            'attributed': sum(map(bool, graph['reverse'])),
            'sites': answers,
        }
    return result


if __name__ == '__main__':
    print(json.dumps(measure(Path(sys.argv[1])), indent=2))
