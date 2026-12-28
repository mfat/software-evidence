"""Locally reviewed input domains for generated cases. Never loaded from an artifact."""
from itertools import product
from math import prod

from .core import DATA, encode, read, require, sha

# Pins the entire ordered mapping from numeric inputs to meanings and assertions,
# including the selected functions, app commits, file hashes and driver hashes.
PLAN_SHA256 = '743590e6632f335784adb74bd1da474c13929c2fcb04779e4d66cc4bee259208'


def load_plans():
    plans = read(DATA/'generated-tests.json')
    require(sha(encode(plans)) == PLAN_SHA256, 'Generated case definitions changed')
    seen = set()
    for name, spec in plans.items():
        require(spec['record'] not in seen, 'Duplicate generated test record')
        seen.add(spec['record'])
        family = spec.get('family')
        if family == 'plugins':
            require(spec['project']=='flickterm' and spec['driver']=='probes/matrix_plugins.c'
                    and type(spec['target']) is int and 1<=spec['target']<=6,
                    'Invalid plugin test binding')
        elif family == 'subprocess':
            require(spec['project']=='sshpilot' and spec['driver']=='probes/matrix_subprocess.py'
                    and 'target' not in spec, 'Invalid subprocess test binding')
        else:
            require(family is None and 'target' not in spec and
                    spec['driver'] not in ('probes/matrix_plugins.c','probes/matrix_subprocess.py'),
                    'Unexpected generated test family')
    return plans


PLANS = load_plans()


def inputs(spec):
    axes = spec['axes']
    sizes = [len(a['values']) for a in axes]
    require(2 <= len(axes) <= 3 and all(2 <= n <= 9 for n in sizes)
            and prod(sizes) <= 16, 'Unbounded test dimensions')
    return list(product(*(range(n) for n in sizes)))


def daily_drivers():
    # Existing registry and website receipts must retain their original drivers.
    for name, s in PLANS.items():
        if name in ('registry', 'website'):
            continue
        yield s['record'], dict(record={k:s[k] for k in ('project','commit','path','line','blob')},
            **{k:s[k] for k in ('filesha256','lines','driver','driver_sha256','method','limit','facts',
                               'family','target') if k in s})


def compile_flags(adapter):
    # A proposal, artifact, source file or saved result cannot select a compiler flag.
    if 'target' not in adapter and 'family' not in adapter:
        return []
    key = adapter['record']
    match = next((p for p in PLANS.values()
                  if (p['record']==key if isinstance(key,str) else
                      all(p[k]==key[k] for k in ('project','commit','path','blob','line')))),None)
    require(match and match.get('family') in ('subprocess','plugins') and
            all(adapter.get(k)==match.get(k) for k in
                ('driver','driver_sha256','filesha256','lines','family','target')),
            'Unbound shared test target')
    if match['family']=='subprocess':
        return []
    target = match['target']
    require(type(adapter['target']) is int and type(target) is int and 1<=target<=6,
            'Unsupported plugin test target')
    return ['-DEVIDENCE_TARGET='+str(target)]
