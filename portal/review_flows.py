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


def routes(entries, adj, owners, gaps, depth=16, limit=1024, budget=50000):
    effects, reverse = defaultdict(list), [[] for _ in owners]
    for i, owner in enumerate(owners):
        if owner is not None:
            effects[owner].append(i)
    forward = []
    for i, entry in enumerate(entries):
        start = entry[-1]
        hits, missing, partial = [], [], False
        if start is not None:
            paths, partial = walk(start, adj, depth, limit)
            for node, path in paths.items():
                if gaps.get(node):
                    missing.append(node)
                for effect in effects[node]:
                    if not budget:
                        partial = True
                        break
                    hits.append([effect, path])
                    reverse[effect].append(i)
                    budget -= 1
        forward.append({'hits': hits, 'gaps': missing, 'truncated': partial})
    return forward, reverse
