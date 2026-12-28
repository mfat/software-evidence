"""Only synthetic functions are loaded by these tests. No application is imported."""
from textwrap import dedent
from unittest import TestCase
from unittest.mock import patch

from portal.behavior_extract import select


class BehaviorExtract(TestCase):
    def pick(self, source, contract='web-address'):
        return select(dedent(source).encode(), 'sample', contract)

    def test_loads_only_selected_function(self):
        source = '''\
            from module_that_does_not_exist import other
            raise Exception("no module execution")
            def sample(s: str) -> bool:
                """Check the prefix."""
                return (s or "").strip().casefold().startswith(("http://","https://"))
            def helper():
                raise RuntimeError()
        '''
        unit = self.pick(source)
        self.assertEqual((unit.line,unit.end,unit.dependencies),(3,5,['bool','str']))
        function = unit.load()
        self.assertTrue(function(' HTTP://example.invalid/ '))
        self.assertFalse(function('test'))
        self.assertEqual(function.__globals__['__builtins__'],{})
        self.assertEqual(set(function.__globals__),{'bool','str','sample','__builtins__'})

    def test_required_regexes_only_and_no_eager_evaluation(self):
        source = r'''
            import re
            DORMANT = re.compile('[')
            HIDE = re.compile('(?i)pass=[^ ]+')
            def sample(value):
                text = HIDE.sub('hidden', str(value))
                return text
        '''
        with patch('portal.behavior_extract.re.compile',side_effect=AssertionError):
            unit = self.pick(source,'redact-text')
        self.assertEqual(unit.dependencies,['HIDE','re','str'])
        self.assertEqual(unit.load()('a PASS=sample z'),'a hidden z')
        self.assertNotIn('DORMANT',unit.load().__globals__)
        self.assertNotIn('re',unit.load().__globals__)
        with self.assertRaises(ValueError):
            self.pick(source,'web-address')

    def test_backreferences_preserve_labels_without_import_access(self):
        source = r"""
            import re
            HIDE = re.compile(r'(?i)(pass=)[^ ]+')
            def sample(value):
                return HIDE.sub(r'\1hidden', str(value))
        """
        fn=self.pick(source,'redact-text').load()
        self.assertEqual(fn('a PASS=sample z'),'a PASS=hidden z')
        self.assertEqual(fn.__globals__['__builtins__'],{})
        self.assertNotIn('re',fn.__globals__)

    def test_vetted_standard_library_dependencies(self):
        source = '''
            import ipaddress
            from urllib.parse import urlsplit, urlencode
            def sample(text):
                info = urlsplit(text)
                host = info.hostname or ''
                if not host or info.username is not None or info.password is not None:
                    return 'no'
                try:
                    local = ipaddress.ip_address(host).is_loopback
                except ValueError:
                    local = host.lower().rstrip('.') == 'localhost'
                return 'local' if local else ''
        '''
        unit = self.pick(source,'public-url-error')
        self.assertEqual(unit.dependencies,['ValueError','ipaddress','urlsplit'])
        check = unit.load()
        self.assertEqual(check('https://[::1]/'),'local')
        self.assertEqual(check('https://user@example.invalid/'),'no')
        self.assertEqual(check('https://example.invalid/'),'')
        self.assertNotIn('urlencode',check.__globals__)
        loop = self.pick('''
            from urllib.parse import urlparse
            def sample(url):
                return urlparse(url).hostname == 'localhost'
        ''','loopback-url')
        self.assertTrue(loop.load()('http://localhost/'))

    def test_connector_requires_injection_and_has_no_live_fallback(self):
        source = '''
            import socket
            def sample(port, connector=None):
                try:
                    with (connector or socket.create_connection)(('127.0.0.1',port),timeout=1):
                        return True
                except OSError:
                    return False
        '''
        unit=self.pick(source,'connection-ready')
        self.assertEqual(unit.dependencies,['OSError','socket'])
        fn=unit.load()
        self.assertIsNone(fn.__globals__['socket'].create_connection)
        with self.assertRaises(TypeError):
            fn(8080)
        def refused(address,timeout):
            self.assertEqual((address,timeout),(('127.0.0.1',8080),1))
            raise ConnectionRefusedError
        self.assertFalse(fn(8080,refused))
        for before,after in [
                ('connector or socket.create_connection','socket.create_connection'),
                ('connector or socket.create_connection','socket.create_connection or connector'),
                ('or socket.create_connection','or socket.socket'),
                ('connector=None','connector=other()'),
                ('return True','return connector(port)'),
                ('with (connector','connector = port\n                    with (connector')]:
            with self.subTest(change=after), self.assertRaises(ValueError):
                self.pick(source.replace(before,after),'connection-ready')

    def test_unsupported_expressions_never_execute(self):
        for body in [
                'return open(text)', 'return __import__("os")', 'return text.__class__',
                'return eval(text)', 'return text.format(text)', 'return text.lower(*text)',
                'return text.lower(**text)', 'return (lambda: text)()', 'return text + text',
                'return [x for x in text]', 'return f"{text}"', 'return text[0]',
                'return globals()', 'return shell.run(text)', 'return sample(text)',
                'import os\n    return text', 'text.x = text\n    return text',
                'while text: return text', 'def nested(): return text',
                'yield text', 'return str.__call__(text)', 'return other',
                'try: return text\n    except: return None',
                'try: return text\n    except ValueError as error: return error',
                'return (ref := text)', 'return str(text, encoding=text)']:
            with self.subTest(body=body), self.assertRaises(ValueError):
                self.pick('def sample(text):\n    '+body)

    def test_ambiguous_names_and_dynamic_definitions_fail_closed(self):
        good = 'def sample(text): return str(text)\n'
        for source in [
                'from unknown import *\n'+good, 'str = other\n'+good,
                good+'if True: sample = other\n', good+'del sample\n', good+good,
                good+'from other import f as sample\n',
                good+'def other():\n    global sample\n    sample = 0\n',
                good+'try: pass\nexcept Exception as sample: pass\n',
                good+'match other:\n    case sample: pass\n',
                '@dynamic\n'+good, 'async '+good, 'class Obj:\n    '+good,
                'def sample(text=other()): return text',
                'def sample(text: dynamic()) -> str: return text',
                'def sample(*args): return True', 'def sample(text, **kw): return text',
                'def sample(text, *, key): return text', 'def sample(text, next): return text',
                'def sample(text):\n    str = text\n    return str(text)',
                'def sample(text):\n'+'    text = text\n'*100+'    return text',
                'def sample(text): return urlparse(text)',
                'from fake import urlparse\ndef sample(text): return urlparse(text)',
                'from .urllib.parse import urlparse\ndef sample(text): return urlparse(text)',
                'import ipaddress\nipaddress.ip_address = other\ndef sample(s): return ipaddress.ip_address(s)']:
            with self.subTest(source=source[:80]), self.assertRaises(ValueError):
                self.pick(source)

    def test_reject_dynamic_pattern_inputs(self):
        target = "\ndef sample(t): return PAT.sub('replacement',t)"
        for prefix in ['PAT=re.compile("x")','import fake as re\nPAT=re.compile("x")',
                       'import re\nPAT=re.compile(other())','import re\nPAT=re.compile("x",re.I)',
                       'import re\nPAT=re.compile("x")\nPAT=re.compile("y")',
                       'import re\nPAT=re.compile("x")\nre.compile=dynamic',
                       'import re\nif True: PAT=re.compile("x")']:
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                self.pick(prefix+target,'redact-text')

    def test_input_limits_and_unsupported_contract(self):
        source = b'def sample(s): return True\n'
        for value in (source.decode(),b'\xff',b'\0',source+b' '*1024**2,b'\r'+source,b'def not-valid(s): pass'):
            with self.assertRaises(ValueError):
                select(value,'sample','web-address')
        for name,contract in [('sample','unknown'),('sample.attr','web-address'),('sample','connection-ready')]:
            with self.assertRaises(ValueError):
                select(source,name,contract)
