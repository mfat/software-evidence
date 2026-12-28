"""Locally reviewed input domains for generated cases. Never loaded from an artifact."""
from itertools import product
from math import prod

from .core import DATA, encode, read, require, sha

# Pins the entire ordered mapping from numeric inputs to meanings and assertions,
# including the selected functions, app commits, file hashes and driver hashes.
PLAN_SHA256 = '58c1b01d7267bf9ef80f38325a0bf89159d52058737c276d9c5cb7553b9f97b3'


def load_plans():
    plans = read(DATA/'generated-tests.json')
    require(sha(encode(plans)) == PLAN_SHA256, 'Generated case definitions changed')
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
    for name in ('bitwarden', 'rescan'):
        s = PLANS[name]
        yield s['record'], dict(record={k:s[k] for k in ('project','commit','path','line','blob')},
            **{k:s[k] for k in ('filesha256','lines','driver','driver_sha256','method','limit','facts')})
