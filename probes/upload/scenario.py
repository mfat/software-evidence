"""Instrumented SSH Pilot v6.6.10 component interaction, run only via run.py."""

import hashlib
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gio, GLib, GObject, Gtk

Adw.init()
Gio.resources_register(
    Gio.Resource.load(os.environ['PYTHONPATH'] + '/sshpilot/resources/sshpilot.gresource')
)
import sshpilot.daemon.transfer_runtime as tr
from sshpilot.file_manager_window import FileEntry, FileManagerWindow, FilePane
from sshpilot.sftp.client import OpenSSHSFTPClient

variant, run = sys.argv[1:3]
source = Path.cwd() / 'sample.bin'
remote = Path.cwd() / 'remote'
dest = remote / source.name
events = []
digest = lambda data: hashlib.sha256(data).hexdigest()


def worker():
    item = tr.TransferItem(local_path=str(source), remote_path=str(dest), recursive=False)
    record = tr._TransferRecord(
        run,
        'fixture',
        'local',
        tr.TransferDirection.UPLOAD,
        str(dest),
        str(source),
        tr.TransferConflictPolicy.OVERWRITE,
        'sample',
        'remote',
        tr.TransferState.RUNNING,
        tr.utc_now(),
        items=(item,),
    )
    args = ['/usr/lib/openssh/sftp-server']
    if variant == 'denied':
        args.append('-R')
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as peer:
        client = OpenSSHSFTPClient(peer.stdin, peer.stdout, on_close=peer.terminate)
        client.start()
        try:
            tr.TransferRuntime(None)._run_batch(record, client)
            result = 'completed'
        except tr._SftpTransferError as exc:
            if str(exc) != 'permission_denied':
                raise
            print(repr(exc), file=sys.stderr)
            result = 'rejected'
        finally:
            client.close()
    print(json.dumps([record.transfer_id, result]))


if len(sys.argv) > 3:
    worker()
    sys.exit()

remote.mkdir()
source.write_bytes(os.urandom(16384))
if variant == 'denied':
    dest.write_bytes(b'original')
before = digest(dest.read_bytes()) if dest.exists() else None
window = FileManagerWindow.__new__(FileManagerWindow)
Adw.Window.__init__(window)
left = window._left_pane = FilePane('Local')
right = window._right_pane = FilePane('Remote')
left.show_entries(str(source.parent), [FileEntry(source.name, False, source.stat().st_size, 0)])
right.show_entries(str(remote), [])
left._window = right._window = window
left._partner_pane, right._partner_pane = right, left
left._selection_model.select_item(0, True)
status = Gtk.Label()
panel = Gtk.Box()
strip = window._build_transfer_arrows()
for widget in (left, strip, right, status):
    panel.append(widget)
window.set_content(panel)
left.connect('request-operation', window._on_request_operation)
window._manager_for = lambda pane: SimpleNamespace(_lock=threading.Lock(), _sftp=True)
window._check_file_conflicts = lambda files, mode, proceed, **kw: proceed(files)
window.sync_transfer_arrows()
button = window._arrow_buttons['left']
assert button.get_sensitive() and left.get_selected_count() == 1
if variant == 'disconnected':
    handler = GObject.signal_handler_find(
        button,
        GObject.SignalMatchType.ID,
        GObject.signal_lookup('clicked', Gtk.Button),
        0,
        None,
        None,
        None,
    )
    assert handler
    button.disconnect(handler)
button.connect('clicked', lambda *_: events.append('click-delivered'))


def batch(mode, items, **kwargs):
    assert mode == 'upload' and items == [(str(source), str(dest), False)], items
    events.append('batch')
    reply = subprocess.check_output([sys.executable, __file__, variant, run, 'worker'], timeout=15)
    op, result = json.loads(reply)
    assert op == run
    events.append(result)
    if result == 'rejected':
        raise OSError('SFTP write rejected')


window._start_transfer_batch = batch


def toast(message, **kw):
    if message.startswith('Upload failed:'):
        status.set_label(message)


left.show_toast = toast
original = window._on_transfer_arrow


def observe(side):
    events.append('handler')
    original(side)


window._on_transfer_arrow = observe
loop = GLib.MainLoop()
window.present()


def click():
    if not button.get_mapped() or not button.get_width():
        return True
    ok, rect = button.compute_bounds(window)
    assert ok
    events.append('pointer')
    subprocess.run(
        [
            'xdotool',
            'mousemove',
            str(int(rect.get_x() + rect.get_width() / 2)),
            str(int(rect.get_y() + rect.get_height() / 2)),
            'click',
            '1',
        ],
        check=True,
    )
    return False


def finish():
    if 'click-delivered' not in events:
        return True
    loop.quit()
    return False


GLib.timeout_add(50, click)
GLib.timeout_add(50, finish)
GLib.timeout_add_seconds(25, loop.quit)
loop.run()
after = digest(dest.read_bytes()) if dest.exists() else None
assert set(remote.iterdir()) <= {dest}
print(
    json.dumps(
        {
            'run': run,
            'variant': variant,
            'events': events,
            'before': before,
            'after': after,
            'source': digest(source.read_bytes()),
            'error_visible': bool(status.get_label() and status.get_mapped()),
        }
    )
)
