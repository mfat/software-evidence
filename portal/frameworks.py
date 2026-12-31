"""Fixed framework names only. A dependency declaration alone cannot create a trigger."""

import ast
import re
from collections import Counter

from .review_values import dotted

PACKAGES = {
    'flask': 'Flask',
    'celery': 'Celery',
    'fastapi': 'FastAPI',
    'django': 'Django',
    'click': 'Click',
    'atexit': 'Python exit',
    'quart': 'Quart',
    'typer': 'Typer',
    'argparse': 'argparse',
    'pygobject': 'GObject',
    'pyqt6': 'Qt',
    'pyqt5': 'Qt',
    'pyside6': 'Qt',
    'pyside2': 'Qt',
    'aiohttp': 'aiohttp',
    'starlette': 'Starlette',
    'bottle': 'Bottle',
}
IMPORTS = {**PACKAGES, 'gi': 'GObject', 'gi.repository.Gtk': 'GTK', 'gi.repository.GLib': 'GLib'}
HEADERS = {
    'gtk/gtk.h': 'GTK',
    'glib.h': 'GLib',
    'gio/gio.h': 'GIO',
    'pthread.h': 'POSIX threads',
    'event2/event.h': 'libevent',
    'event.h': 'libevent',
    'uv.h': 'libuv',
}
FACTORIES = {
    'flask.Flask': 'Flask',
    'quart.Quart': 'Quart',
    'quart.Blueprint': 'Quart',
    'celery.Celery': 'Celery',
    'flask.Blueprint': 'Flask',
    'fastapi.FastAPI': 'FastAPI',
    'fastapi.APIRouter': 'FastAPI',
    'typer.Typer': 'Typer',
    'bottle.Bottle': 'Bottle',
    'aiohttp.web.RouteTableDef': 'aiohttp',
    'starlette.applications.Starlette': 'Starlette',
}
WEB = {'route', 'post', 'get', 'put', 'patch', 'delete', 'options', 'head', 'websocket', 'api_route'}
DIRECT = {
    'celery.shared_task',
    'django.dispatch.receiver',
    'atexit.register',
    'click.command',
    'click.group',
    'bottle.route',
    'bottle.get',
    'bottle.post',
    'bottle.put',
    'bottle.delete',
}


def python(tree, unit):
    aliases = {}
    writes = Counter()
    for stmt in tree.body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)) and not getattr(stmt, 'level', 0):
            for a in stmt.names:
                key = a.asname or a.name.partition('.')[0]
                value = (
                    stmt.module + '.' + a.name
                    if isinstance(stmt, ast.ImportFrom)
                    else a.name
                    if a.asname
                    else key
                )
                aliases[key] = value
                writes[key] += 1
                root = value.partition('.')[0]
                label = IMPORTS.get(value) or IMPORTS.get(root.lower())
                if label:
                    unit.frameworks.append([label, stmt.lineno])
        elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            for target in stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]:
                if isinstance(target, ast.Name):
                    writes[target.id] += 1
        elif isinstance(stmt, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            writes[stmt.name] += 1

    def qualified(expr):
        base, _, rest = dotted(expr).partition('.')
        if base in aliases and writes[base] == 1:
            return aliases[base] + ('.' + rest if rest else '')

    operations = {
        'Quart': WEB | {'before_serving', 'after_serving', 'before_request', 'after_request'},
        'Celery': {'task'},
        'Typer': {'command', 'callback'},
        'Flask': WEB | {'before_request', 'after_request', 'teardown_request',
                        'teardown_appcontext', 'errorhandler', 'context_processor'},
        'FastAPI': WEB | {'on_event', 'exception_handler', 'middleware'},
    }
    instances = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            call = stmt.value
            slot = {'atexit.register': 0, 'signal.signal': 1}.get(qualified(call.func))
            if slot is not None and len(call.args) > slot:
                arg = call.args[slot]
                if isinstance(arg, ast.Name) and writes[arg.id] == 1:
                    if any(isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
                           and fn.name == arg.id and fn.lineno < stmt.lineno for fn in tree.body):
                        unit.roots.append(('registered callback', arg.id, call.lineno))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and qualified(node.func) == 'argparse.ArgumentParser':
            unit.frameworks.append(['argparse', node.lineno])
    for stmt in tree.body:
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)) and isinstance(stmt.value, ast.Call):
            factory = FACTORIES.get(qualified(stmt.value.func))
            if factory:
                for target in stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]:
                    if isinstance(target, ast.Name) and writes[target.id] == 1:
                        instances[target.id] = factory
        if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in stmt.decorator_list:
            expr = dec.func if isinstance(dec, ast.Call) else dec
            full = qualified(expr)
            root, _, method = dotted(expr).partition('.')
            label = instances.get(root)
            if full == 'atexit.register' and isinstance(dec, ast.Call):
                continue
            if full == 'django.dispatch.receiver' and not isinstance(dec, ast.Call):
                continue
            if full in DIRECT:
                label = PACKAGES[full.partition('.')[0]]
            elif not label or method not in operations.get(label, WEB):
                continue
            unit.roots.append((label + ' decorator', stmt.name, dec.lineno))
            if label == 'FastAPI':
                for value in (*stmt.args.defaults,*stmt.args.kw_defaults):
                    if (isinstance(value,ast.Call) and qualified(value.func)=='fastapi.Depends'
                            and len(value.args)==1 and isinstance(value.args[0],ast.Name)
                            and writes[value.args[0].id]==1):
                        unit.roots.append(('FastAPI provider',value.args[0].id,value.lineno))


def headers(text):
    return [
        [HEADERS[m[1]], i]
        for i, line in enumerate(text.splitlines(), 1)
        if (m := re.fullmatch(r'\s*#\s*include\s*<([\w./-]+)>\s*', line)) and m[1] in HEADERS
    ]


def summary(rows, manifests):
    found = {}
    for path, label, line in rows:
        found.setdefault(label, {'source': [], 'declarations': []})['source'].append([path, line])
    for manifest in manifests:
        if manifest.get('packages'):
            for package in manifest['packages'][0]:
                if label := PACKAGES.get(package):
                    found.setdefault(label, {'source': [], 'declarations': []})['declarations'].append(
                        manifest['path']
                    )
    return found
