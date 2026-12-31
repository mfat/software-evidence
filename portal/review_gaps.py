"""Explain graph boundaries without treating spelling hints as edges."""

from collections import defaultdict


def classify(functions, events, entries, effects, reverse, external=(), excluded=()):
    external = set(map(tuple, external))
    incoming = set()
    spellings = set()
    adjacency = defaultdict(set)
    for i, fn in enumerate(functions):
        for j, (_, name, target) in enumerate(fn['calls']):
            if target is None:
                if name != 'dynamic' and (i, j) not in external:
                    spellings.add(name.rsplit('.', 1)[-1])
            else:
                adjacency[i].add(target)
                incoming.add(target)
    callbacks = {
        ev['callback'].rsplit('.', 1)[-1]
        for ev in events
        if ev['target'] is None and ev['callback'] != 'dynamic'
    }
    todo = [entry[-1] for entry in entries if entry[-1] is not None]
    reached = set()
    while todo:
        node = todo.pop()
        if node not in reached:
            reached.add(node)
            todo.extend(adjacency[node] - reached)

    restricted = {(owner, site) for caller, owner, site, _ in excluded if caller in reached}

    def reason(owner, site):
        if (owner, site) in restricted:
            return 'conditional site excluded on candidate paths'
        if owner is None:
            return 'no unique call owner'
        if owner in reached:
            return 'analysis limit'
        if owner in incoming:
            return 'disconnected caller chain'
        name = functions[owner]['name'].rsplit('.', 1)[-1]
        if name in callbacks:
            return 'unresolved callback name match'
        if name in spellings:
            return 'unresolved call name match'
        return 'no indexed caller or name match'

    return [
        'attributed' if links else reason(effect[5], effect[6] if len(effect) > 6 else None)
        for effect, links in zip(effects, reverse, strict=True)
    ]
