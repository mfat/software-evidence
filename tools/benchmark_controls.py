"""Frozen v1 screen sample. Read Git blobs only, never import an application."""
import json
import subprocess
import sys
from pathlib import Path

from portal import review_scan

PINS = {'sshpilot': '82532a45b280146a6ce8b776a6fdc1264e6a3da6', 'tvhplayer': '5818ee75733b5bfac6067703a5ca33d0771932ba', 'flickterm': 'c929f518856c4e64c796c62dd1f15f86a2a18e50'}

# Whole-file registration census, including lifecycle and settings signals.
# Keys are physical registration lines (one each in this sample). Values are
# expected local definitions, or None for external/indirect callback bodies.
SCREENS = [
    ('GTK', 'dev', 'sshpilot', 'src/sshpilot/web_tab.py', {
        70: None, 72: 'WebTab._on_load_changed', 73: 'WebTab._on_uri_changed',
        81: None, 86: None, 95: 'open_url_in_browser'}),
    ('GTK', 'held', 'sshpilot', 'src/sshpilot/snippet_picker.py', {
        36: 'SnippetPicker._fill_snippets', 39: 'SnippetPicker._pick_first',
        40: None, 48: 'SnippetPicker.insert_snippet', 66: 'SnippetPicker._on_snippets_shown',
        121: None}),
    ('Qt', 'dev', 'tvhplayer', 'tvhplayer/media_info.py', {
        24: None, 32: 'MediaInfoDialog._poll', 36: 'MediaInfoDialog._timed_out',
        37: 'MediaInfoDialog._cancel'}),
    ('Qt', 'held', 'tvhplayer', 'tvhplayer/about_dialog.py', {
        41: None, 117: 'AboutDialog._toggle_license', 129: 'AboutDialog._copy', 132: None}),
    ('C', 'dev', 'flickterm', 'src/flick-preferences-shortcuts.c', {
        120: 'on_record_key', 122: 'on_recording_closed', 201: 'on_edit',
        202: 'on_reset', 217: 'on_reset_all', 222: 'on_changed'}),
    ('C', 'held', 'flickterm', 'src/flick-preferences-profiles.c', {
        82: 'on_entry_changed', 105: 'on_login_shell_changed', 148: 'on_theme_selected',
        215: 'on_remove', 272: 'on_default_selected', 280: 'on_add',
        285: 'on_profiles_changed', 286: 'on_profiles_changed'}),
]


def measure(root):
    for framework, split, project, path, expected in SCREENS:
        commit = PINS[project]
        raw = subprocess.check_output(['git', '-C', root / project, 'cat-file', 'blob', commit + ':' + path])
        functions, events = [], []
        review_scan._link(functions, events, 0, review_scan._parse(path, raw))
        remaining = dict(expected)
        result = dict(framework=framework, split=split, path=path, commit=commit,
                      expected=len(expected), correct=[], extra=[], wrong=[], unresolved=[])
        for event in events:
            line, target = event['line'], event['target']
            if line not in remaining:
                result['extra'].append(line)
                continue
            name = remaining.pop(line)
            key = 'unresolved' if target is None else (
                'correct' if name == functions[target]['name'] else 'wrong')
            result[key].append(line)
        yield dict(result, missed=sorted(remaining))


if __name__ == '__main__':
    print(json.dumps(list(measure(Path(sys.argv[1]))), indent=2))
