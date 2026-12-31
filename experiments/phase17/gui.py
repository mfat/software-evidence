"""Small native probes, no target code or network. Use a separate interpreter per toolkit."""

import json
import sys


def qt():
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QApplication, QPushButton, QWidget

    app = QApplication([])
    root = QWidget()
    root.show()
    log = []

    def button(name):
        item = QPushButton(name, root)
        item.setObjectName(name)
        item.clicked.connect(lambda: log.append(name))
        item.show()
        return item

    first = button("expand")
    first.clicked.connect(lambda: button("late"))
    button("hidden").hide()
    button("disabled").setEnabled(False)
    shortcut = QAction("shortcut", root)
    shortcut.setObjectName("shortcut")
    shortcut.triggered.connect(lambda: log.append("shortcut"))
    root.addAction(shortcut)

    def snapshot():
        app.processEvents()
        return {
            item.objectName(): [item.isVisible(), item.isEnabled()]
            for kind in (QPushButton, QAction)
            for item in root.findChildren(kind)
        }

    initial = snapshot()
    first.click()
    after = snapshot()
    root.findChild(QPushButton, "late").click()
    shortcut.trigger()
    assert (
        len(initial) == 4 and len(after) == 5 and log == ["expand", "late", "shortcut"]
    )
    return {
        "version": app.platformName(),
        "initial": initial,
        "after": after,
        "events": log,
    }


def gtk():
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    builder = Gtk.Builder()
    events = []

    def add(key):
        builder.add_from_string(
            f'<interface><object class="GtkAction" id="{key}"><property name="name">{key}</property></object></interface>'
        )
        item = builder.get_object(key)
        item.connect("activate", lambda x: events.append(key))
        return item

    first = add("expand")
    first.connect("activate", lambda _: add("late"))
    add("hidden").set_visible(False)
    add("disabled").set_sensitive(False)

    def snapshot():
        return {
            x.get_name(): [x.get_visible(), x.get_sensitive()]
            for x in builder.get_objects()
        }

    initial = snapshot()
    first.activate()
    after = snapshot()
    builder.get_object("late").activate()
    assert len(initial) == 3 and len(after) == 4 and events == ["expand", "late"]
    return {
        "version": Gtk.get_minor_version(),
        "initial": initial,
        "after": after,
        "events": events,
    }


if __name__ == "__main__":
    print(json.dumps({"gtk": gtk, "qt": qt}[sys.argv[1]](), sort_keys=True, indent=2))
