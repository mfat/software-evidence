"""Offline inventory tests. Calls in source samples are never evaluated."""
from textwrap import dedent
import unittest

from portal.py_inventory import RULES, scan


def rows(text):
    return scan("src/example.py", dedent(text).lstrip("\n"))


class PythonInventory(unittest.TestCase):
    def test_imports_aliases_and_scope(self):
        result = rows("""
            import subprocess as sp
            from pathlib import Path as P
            from urllib.request import urlopen as fetch
            class Reader:
                async def read(self):
                    p = P("path")
                    run = sp.run
                    run(["demo"])
                    fetch("https://example.invalid")
                    return p.read_text()
        """)
        self.assertEqual([r["symbol"] for r in result],
                         ["subprocess.run", "urllib.request.urlopen", "pathlib.Path().read_text"])
        self.assertEqual(result[0], dict(line=8, end=8, column=9, symbol="subprocess.run",
                                         rule="py.process", category="process", function="Reader.read"))
        self.assertTrue(all(r["rule"] in RULES for r in result))

    def test_character_columns_nested_calls_and_end_lines(self):
        sample = '''
            import logging
            α = "ε"; logging.info(
                open("file").read()
            ); open("other", mode="ab")
        '''
        result = rows(sample)
        self.assertEqual([(r["line"],r["end"],r["column"]) for r in result],
                         [(2,4,10),(3,3,5),(4,4,4)])
        self.assertEqual([r["category"] for r in result], ["logging","file-read","file-write"])
        self.assertEqual(result, rows(sample))
        self.assertEqual(result[0]["function"], "<module>")

    def test_unknown_modes_are_not_reads(self):
        self.assertEqual(rows('open(name, get_mode())')[0]['category'], 'file-open')

    def test_file_modes(self):
        self.assertEqual([r["rule"] for r in rows("""
            import os as system
            from pathlib import Path
            open("path")
            open("path", "r+")
            Path("path").open("x")
            system.open("path", system.O_WRONLY | system.O_CREAT)
            open("path", flag)
            open("path", **kwargs)
        """)], ["py.open.read","py.open.write","py.open.write","py.open.write",
                "py.open.dynamic","py.open.dynamic"])

    def test_credential_sites(self):
        result = rows("""
            from dataclasses import field
            from .secret_storage import password_spec
            class Record:
                secret: str = field(repr=False)
                name: str = field(repr=False)
            class Provider:
                def store(self, manager):
                    manager.store(password_spec(host, user), value)
                    self._passphrase_store(key, value)
                    self._password_store(user, value)
                    manager.store(other_spec(host, user), value)
        """)
        self.assertEqual([r["symbol"] for r in result],
                         ["dataclasses.field","manager.store","self._passphrase_store","self._password_store"])
        self.assertEqual(result[0]["rule"], "py.secret.repr")
        self.assertEqual({r["category"] for r in result}, {"credentials"})

    def test_other_categories(self):
        result = rows("""
            import importlib as plugins
            import keyring as kr
            from gi.repository import GLib
            plugins.import_module(name)
            kr.get_password("service", "account")
            GLib.spawn_async(argv)
            window.get_clipboard().set(text)
            self.terminal.feed_child(buf)
            self.settings.set_string("name", text)
            sock.connect(addr)
        """)
        self.assertEqual([r["category"] for r in result], [
            "plugin", "credentials", "process", "clipboard", "clipboard", "terminal", "config", "network"
        ])
        self.assertNotIn("service", str(result))

    def test_filters_non_operations(self):
        self.assertEqual(rows('''
            "open('example')"
            # subprocess.run(args)
            import subprocess as sp
            def f(sp, open):
                sp.run(args)
                open()
            def run():
                button.connect('clicked', handler)
                window.open()
                window.get_text()
                manager.lookup(key)
                settings.get(key)
                client.get(url)
                app.run()
            sp = Another()
            sp.run()
        '''), [])

    def test_no_execution_or_imports(self):
        result = rows('''
            from nonexistent_package import object
            raise RuntimeError("cannot execute")
            if False:
                __import__("missing")
        ''')
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["rule"], "py.import")
        with self.assertRaises(SyntaxError):
            rows("if broken(")
