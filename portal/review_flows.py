"""Shared forward and reverse reachability over candidate calls."""

from collections import defaultdict, deque


def cycles(adj):
    # Iterative Kosaraju avoids Python recursion limits on large call graphs.
    reverse = defaultdict(set)
    for u, targets in adj.items():
        for v in targets:
            reverse[v].add(u)
    visited, order = set(), []
    for start in sorted(adj):
        stack = [(start, False)]
        while stack:
            node, done = stack.pop()
            if done:
                order.append(node)
            elif node not in visited:
                visited.add(node)
                stack.append((node, True))
                stack.extend((v, False) for v in sorted(adj.get(node, ()), reverse=True))
    groups = []
    while order:
        start = order.pop()
        if start not in visited:
            continue
        members, stack = [], [start]
        visited.remove(start)
        while stack:
            node = stack.pop()
            members.append(node)
            for v in reverse[node]:
                if v in visited:
                    visited.remove(v)
                    stack.append(v)
        if len(members) > 1 or start in adj.get(start, ()):
            groups.append(sorted(members))
    return sorted(groups)


def walk(start, adj, depth, limit):
    paths = {start: [start]}
    queue = deque([start])
    partial = False
    while queue:
        node = queue.popleft()
        for v in sorted(adj.get(node, ())):
            if v in paths:
                continue
            if len(paths[node]) > depth or len(paths) >= limit:
                partial = True
                continue
            paths[v] = paths[node] + [v]
            queue.append(v)
    return paths, partial


def guarded_walk(start, adj, depth, limit, rules, fn):
    # Revisit a definition only for distinct restrictions on the incoming edge.
    paths = {(start, frozenset()): [start]}
    todo = deque(paths)
    partial = False
    while todo:
        node, blocked = todo.popleft()
        path = paths[node, blocked]
        targets = adj.get(node, ())
        if blocked:
            targets = {
                t for j, (_, _, t) in enumerate(fn[node]['calls']) if t is not None and j not in blocked
            }
        for target in sorted(targets):
            key = (target, rules.get((node, target), frozenset()))
            if key in paths:
                continue
            if len(path) > depth or len(paths) >= limit:
                partial = True
                continue
            paths[key] = path + [target]
            todo.append(key)
    return paths, partial


def routes(
    entries, adj, owners, gaps, depth=16, limit=1024, budget=50000, *, excluded=(), fn=(), sites=()
):
    rules = defaultdict(set)
    for caller, owner, site, _ in excluded:
        rules[caller, owner].add(site)
    rules = {key: frozenset(v) for key, v in rules.items()}
    effects, reverse = defaultdict(list), [[] for _ in owners]
    for i, owner in enumerate(owners):
        if owner is not None:
            effects[owner].append(i)
    forward = []
    for i, entry in enumerate(entries):
        start = entry[-1]
        hits, missing, partial = [], [], False
        if start is not None:
            if rules:
                paths, partial = guarded_walk(start, adj, depth, limit, rules, fn)
            else:
                plain, partial = walk(start, adj, depth, limit)
                paths = {(n, ()): p for n, p in plain.items()}
            seen = set()
            for (node, blocked), path in paths.items():
                if gaps.get(node) and node not in missing:
                    missing.append(node)
                for effect in effects[node]:
                    if effect in seen or blocked and sites[effect] in blocked:
                        continue
                    seen.add(effect)
                    if not budget:
                        partial = True
                        break
                    hits.append([effect, path])
                    reverse[effect].append(i)
                    budget -= 1
        forward.append({'hits': hits, 'gaps': missing, 'truncated': partial})
    return forward, reverse
