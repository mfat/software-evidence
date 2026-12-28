"""Immutable bindings for older daily receipts. Never add these to the active queue."""
import re

from .core import DATA, DIGEST, encode, require, sha

# At most one earlier commit per app shares the read-only inventory fetch.
RELEASES = {'flickterm': ('v0.1.13', '0caea0ef1734c2a1b643c4f415d61abacfc8ec13')}
ADAPTERS = {
    '65d9dd927736f7e1fdb66d9c58f61a23255d6f83ef9430d3237b89f63cb595c4': dict(
        record=dict(project='flickterm', commit=RELEASES['flickterm'][1],
                    path='src/flick-preferences-plugins.c',
                    blob='30eff2ce21f15b608ba0a9c8cd2b1d364200ec04', line=153),
        filesha256='47c970c1efff835b3afc9f4a06ee3d818a4207253bcb3cc96878ceb03d6106c8',
        lines=(144, 167), driver='probes/agent_website.c',
        driver_sha256='2f607c885343ff2bbb2be75c10027048bfdd68d484a7fe6d5b08d8424fd8301f',
        method='Simulate choosing Website in the plugin details dialog. Check that the launcher '
               'receives the plugin address once. Repeat without plugin information and with Close. '
               'Neither should request a launch.',
        limit='A fake launcher records the request. No plugin, browser or graphical interface runs.'),
}


def _digests():
    lines = (DATA / 'automatic-frozen.txt').read_text(encoding='ascii').splitlines()
    require(lines and len(set(lines)) == len(lines) and all(re.fullmatch(DIGEST, d) for d in lines),
            'Invalid historical receipt list')
    return frozenset(lines)


FROZEN = _digests()


def is_frozen(item):
    key = item['project']
    return (RELEASES.get(key) == (item['tag'], item['record']['commit'])
            and sha(encode(item)) in FROZEN)
