"""Call-specific source evidence is descriptive, reproducible and deliberately narrow."""
from textwrap import dedent
import unittest

from portal.curated_py_facts import FACTS, facts
from portal.curated_py import scan


def checked(sample):
    sample = dedent(sample).lstrip("\n")
    calls = scan("sample.py", sample)
    result = facts(sample, calls)
    for row in calls:
        key = (row["line"], row["column"], row["symbol"])
        if key in result:
            assert FACTS[result[key]][0] == row["category"]
    return list(result.values())


class PythonFacts(unittest.TestCase):
    def test_process_paths(self):
        self.assertEqual(checked("""
            import subprocess as sp
            from subprocess import PIPE as pipe
            sp.Popen(command, shell=False)
            sp.call(args=command, shell=True)
            sp.run(argv, check=True, timeout=5)
            sp.Popen(command, stdin=pipe, stdout=pipe, stderr=pipe)
            sp.Popen(command, **options)
            sp.Popen(command, shell=0)
            sp.Popen(command, shell=flag)
            sp.Popen(command, shell=False, **opts)
            sp.Popen(*args, shell=False)
            sp.run([command])
        """), ["py.process.shell-off", "py.process.shell-on", "py.process.checked-run",
               "py.process.pipes", "py.process.argv"])

    def test_ambiguous_commands(self):
        self.assertEqual(checked("""
            import subprocess as sp
            def work(sp):
                sp.Popen(argv, shell=False)
            sp.run(cmd, check=1, timeout=True)
            sp.run(cmd, check=True, timeout=-1)
            sp.Popen(argv, False, shell=False)
            sp.Popen(argv, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.STDOUT)
            sp.Popen(argv, shell=not True)
            sp = custom()
            sp.Popen(argv, shell=False)
        """), [])

    def test_secret_specs_are_not_interchangeable(self):
        self.assertEqual(checked("""
            from ..secret_storage import password_spec as spec
            manager.store(spec(canonical, user), password)
            manager.lookup(spec(host, user))
            manager.delete(spec(self._plugin_secret_host(plugin_id), key))
            self._secret_manager_factory().store(self._spec(profile_id, account), value)
            self._password_lookup(connection_id)
            self._passphrase_store(item.key, value)
            manager.store(spec(user, host), value)
            manager.store(spec(canonical, user))
            manager.lookup(spec(host / folder, user))
            self._password_lookup(unrelated)
            self._passphrase_store(connection_id, value)
            self._secret_manager_factory(x).delete(self._spec(profile_id, account))
        """), ["py.credentials.login-store", "py.credentials.login-lookup",
               "py.credentials.plugin-delete", "py.credentials.profile-store",
               "py.credentials.password-lookup", "py.credentials.passphrase-store"])

    def test_secret_fields_and_keyring(self):
        self.assertEqual(checked("""
            from dataclasses import field as f
            from keyring import set_password
            class Record:
                secret: str = f(repr=False)
                public: str = f(repr=False)
                password: str = f(repr=0)
            set_password(service, name, value)
            set_password(service, name)
        """), ["py.credentials.omit-repr", "py.credentials.keyring-store"])

    def test_socket_families_and_calls(self):
        self.assertEqual(checked("""
            import socket as s
            from socket import SOCK_STREAM as stream
            s.socket(s.AF_UNIX, stream)
            sock = s.socket(type=stream, family=s.AF_INET6)
            sock.bind((host, port))
            s.socket(s.AF_INET, s.SOCK_DGRAM)
            s.socket(family, stream)
            s.create_connection((target, port), timeout=0.2)
            s.create_connection(address, timeout=2)
            transport.recv(1, s.MSG_PEEK)
            transport.recv(100, s.MSG_PEEK)
            sock.bind((host,))
            transport.sendall(_ASKPASS_LENGTH.pack(len(secret)) + bytes(secret))
            transport.sendall(_ASKPASS_LENGTH.pack(len(other)) + bytes(secret))
            transport.sendall(_ASKPASS_LENGTH.pack(len(secret)) + bytes(secret / other))
        """), ["py.network.unix-stream", "py.network.ipv6-stream", "py.network.address-bind",
               "py.network.stream", "py.network.connect-timeout", "py.network.peek",
               "py.network.framed-answer"])

    def test_module_loading(self):
        self.assertEqual(checked("""
            from importlib import import_module as load
            load(BUILTIN_PACKAGE)
            load(f"{BUILTIN_PACKAGE}.{child.name}")
            load("sealed.plugin")
            spec.loader.exec_module(module)
            other.exec_module(module)
            spec.loader.exec_module(unknown)
            load(f"{other}.{child.name}")
            load(f"{BUILTIN_PACKAGE}:{child.name}")
            load(f"{BUILTIN_PACKAGE}.{child.name!r}")
            load(dynamic_name)
        """), ["py.plugin.builtin-package", "py.plugin.builtin-child", "py.plugin.literal",
               "py.plugin.exec-module"])

    def test_no_emission_of_arguments_and_no_execution(self):
        sample = 'import subprocess\nraise RuntimeError()\nsubprocess.run("sensitive-sentinel", shell=True)'
        self.assertEqual(checked(sample), ["py.process.shell-on"])
        self.assertNotIn("sensitive-sentinel", str(FACTS))
        self.assertNotIn("sensitive-sentinel", str(facts(sample, scan("sample", sample))))

    def test_exact_join_and_multiple_calls(self):
        text = "import subprocess as sp\r\nα='ê'; sp.run(cmd, shell=False); sp.run(\r\ncmd, shell=True)"
        first, second = scan("sample.py", text)
        self.assertEqual(facts(text, [first,second]),
                         {(2,8,"subprocess.run"):"py.process.shell-off",
                          (2,34,"subprocess.run"):"py.process.shell-on"})
        self.assertEqual(facts(text, []), {})
        for key, change in [("line",1),("column",9),("end",3),
                            ("symbol","sp.run"),("rule","py.import"),("category","network")]:
            with self.subTest(key=key):
                self.assertEqual(facts(text, [dict(first, **{key: change})]), {})
        self.assertEqual(facts(text.replace("shell=True", "shell=other"), [second]), {})
