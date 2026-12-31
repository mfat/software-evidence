"""Static links remain usable without scripting or an external server."""

import itertools
from collections import Counter, defaultdict
from html import escape as esc


def jump(key, text):
    return f'<a href="#{key}">{esc(text)}</a>'


def panel(key, title, body):
    return f'<details id="{key}"><summary>{esc(title)}</summary>{body}</details>'


def navigation(index, source):
    graph = index['graph']
    entries, effects = graph['entries'], graph['effects']
    functions = index['functions']
    reverse = graph['reverse']
    out = [
        '<section id="paths"><h2>What can each action reach?</h2>',
        (
            '<p>Candidate calls from source. Branches may exclude a path. A registration can be inactive. '
            'External calls, dynamic receivers and service boundaries can hide additional effects.</p>'
        ),
    ]
    scope = graph['scope']
    out.append(
        '<h3>Source scope</h3><p>Path-based estimates. All operations remain visible. Documented API candidates come from Python names and docstrings. Library APIs are possible entry points, with no evidence of execution.</p><ul>'
    )
    for group, (files, count) in scope['counts'].items():
        out.append(f'<li>{esc(group)} · {files} files · {count} operations</li>')
    reached = len({k for _, k in scope['first']})
    out.append(f'</ul><p>{reached} operations have a path entirely within first-party candidates.</p>')
    meta = index['facts']['semantic']
    out.append(
        f'<p>{len(meta["edges"]):,} additional candidate call links · {len(meta["external"]):,} probable library calls excluded from internal gaps · {len(meta["unsupported"])} files without semantic analysis.</p>'
    )
    access = meta.get("python_access", {}).get("inferred", {})
    if access:
        counts = Counter(access.values())
        out.append(f'<h3>Can callers reach these Python definitions?</h3><p>Of {len(access)} inferred starts, '
                   f'{counts["explicit"]} also have export or registration evidence, {counts["layout"]} have only package layout evidence '
                   f'and {counts["unconfirmed"]} lack either. None proves successful import or execution. '
                   'Use the wheel check to confirm distribution contents.</p>')
    if meta.get('jedi'):
        worker=meta['jedi']
        out.append(f'<p>Jedi factory inference · {esc(worker["status"])} · {worker["queries"]} receiver queries · {worker["omitted"]} omitted · {worker["linked"]} candidate links</p>')
    if meta.get('typescript'):
        rows = []
        for path, status, repairs, sites in meta['typescript']:
            rows.append(
                '<li>'
                + source(path, 1)
                + ' · '
                + esc(status)
                + f' · {len(sites)} Node candidates'
                + ''.join(' · ' + source(path, n, kind + ' ' + api) for n, _, api, kind in sites)
                + (
                    ' · partial Tree-sitter recovery at '
                    + ', '.join(source(path, n, 'L' + str(n)) for n in repairs)
                    if repairs
                    else ''
                )
                + '</li>'
            )
        out.append(panel('compiler', 'TypeScript compiler evidence', '<ul>' + ''.join(rows) + '</ul>'))
    if meta.get('c_guards') is False:
        out.append('<p>Optional C branch analysis unavailable.</p>')
    if meta.get('excluded'):
        rows = []
        for caller, owner, j, line in meta['excluded']:
            f, g = functions[caller], functions[owner]
            rows.append(
                '<li>'
                + source(f['path'], f['line'], f['name'])
                + ' → '
                + source(g['path'], line, 'condition')
                + ' excludes '
                + source(g['path'], g['calls'][j][0], g['calls'][j][1])
                + '</li>'
            )
        out.append(
            panel(
                'restrictions',
                'Candidate branch exclusions · ' + str(len(rows)),
                '<p>Simple literal arguments and direct writes only. Aliasing, macros or other side effects may change the result.</p><ul>'
                + ''.join(rows)
                + '</ul>',
            )
        )
    if graph['frameworks']:
        out.append('<h3>Framework and runtime evidence</h3><ul>')
        for label, record in sorted(graph['frameworks'].items()):
            refs = [source(path, line) for path, line in record['source'][:3]]
            refs.extend(esc(path) for path in record['declarations'][:3])
            out.append('<li>' + esc(label) + ' · ' + ', '.join(refs) + '</li>')
        out.append('</ul>')
    if graph['wrappers']:
        rows = []
        for i, k, path in graph['wrappers']:
            chain = ' → '.join(
                source(functions[j]['path'], functions[j]['line'], functions[j]['name']) for j in path
            )
            rows.append('<li>' + chain + ' → ' + jump('op-' + str(k), effects[k][3]) + '</li>')
        out.append(
            panel(
                'wrappers',
                'Possible single-call wrappers · ' + str(len(rows)),
                '<p>Each step has one indexed call. Inspect control flow and arguments before assuming delegation.</p><ul>'
                + ''.join(rows)
                + '</ul>',
            )
        )
    counts = Counter(graph['reasons'])
    counts.pop('attributed', None)
    if counts:
        out.append(
            '<h3>Why operations lack a trigger</h3><ul>'
            + ''.join(f'<li>{count:,} · {esc(label)}</li>' for label, count in counts.most_common())
            + '</ul><p>Name matches are search hints. They do not establish which function ran.</p>'
        )
    for caller, site, receiver, line in meta['ipc']:
        f, g = functions[caller], functions[receiver]
        out.append(
            '<p>Declared IPC · '
            + source(f['path'], f['calls'][site][0])
            + ' → '
            + source(g['path'], line, g['name'])
            + ' · delivery unverified. Traversal stops here.</p>'
        )
    buckets = defaultdict(list)
    for i, (kind, path, line, label, target) in enumerate(entries):
        result = graph['forward'][i]
        body = source(path, line) + ' · ' + esc(scope['files'].get(path, 'manifest'))
        if target is None:
            body += '<p>Unresolved entry point. Check the callback binding.</p>'
        else:
            f = functions[target]
            body += ' → ' + source(f['path'], f['line'], f['name'])
        if kind in ("typed API candidate","documented API candidate") and str(target) in access:
            body += '<p>External access evidence · ' + esc(access[str(target)]) + '</p>'
        if result['truncated']:
            body += '<p>Incomplete traversal. A depth, node or witness limit was reached.</p>'
        for effect, route in result['hits']:
            _, _, _, name, category, _, _, _ = effects[effect]
            steps = []
            for a, b in itertools.pairwise(route):
                f = functions[a]
                site = next(row for row in f['calls'] if row[2] == b)
                steps.append(source(f['path'], site[0], site[1]))
            steps.append(jump('op-' + str(effect), category + ' · ' + name))
            body += '<p>' + ' → '.join(steps) + '</p>'
        if result['gaps']:
            missing = []
            for n in result['gaps'][:6]:
                f = functions[n]
                line_no, symbol, _ = f['calls'][graph['gaps'][str(n)][0]]
                missing.append(source(f['path'], line_no, symbol))
            body += (
                '<p>Unresolved calls in '
                + str(len(result['gaps']))
                + ' definitions. Examples include '
                + ', '.join(missing)
                + '. See report JSON for all sites.</p>'
            )
        buckets[kind].append(
            panel(
                'trigger-' + str(i),
                f'{label} · {path}:{line} · {len(result["hits"])} possible effects',
                body,
            )
        )
    for k, rows in sorted(buckets.items()):
        out.append(panel('entry-' + str(len(out)), k + ' · ' + str(len(rows)), ''.join(rows)))
    if not entries:
        out.append('<p>No supported entry registration found. Inspect operations below.</p>')
    out.append('</section><section id="effects"><h2>What can trigger an operation?</h2>')
    unmatched = sum(not ids for ids in reverse)
    out.append(
        f'<p>{unmatched} of {len(effects)} operation candidates lack a discovered trigger. '
        'This does not establish that the code is unreachable. Argument hints follow simple '
        'local assignments only. Line numbers identify evidence in the same file.</p>'
    )
    buckets.clear()
    unknown = []
    for i, (_, path, line, name, category, owner, site, value) in enumerate(effects):
        body = source(path, line) + ' · ' + esc(scope['files'][path])
        if category == 'local method (effect unknown)':
            body += '<p>The inventory matched a file API by spelling. The resolved local method needs separate review.</p>'
        if owner is None:
            body += '<p>Unknown owner, including module code or unmatched spans.</p>'
        else:
            f = functions[owner]
            body += ' · ' + source(path, f['line'], f['name'])
        if value:
            kind, lines, parent = value
            body += (
                '<p>First argument · '
                + esc(kind)
                + ' '
                + ' → '.join(source(path, n, 'L' + str(n)) for n in lines)
            )
            if parent:
                body += ' · enclosing control ' + source(path, parent, 'L' + str(parent))
            body += '</p>'
        if reverse[i]:
            body += (
                '<p>Possible triggers · '
                + ', '.join(jump('trigger-' + str(j), entries[j][3]) for j in reverse[i])
                + '</p>'
            )
        else:
            body += '<p>' + esc(graph['reasons'][i]) + '. Inspect callers and skipped scope.</p>'
            unknown.append(jump('op-' + str(i), f'{name} · {path}:{line}'))
        buckets[category].append(
            panel(
                'op-' + str(i),
                f'{name} · {path}:{line} · {len(reverse[i])} triggers',
                body,
            )
        )
    out.append(
        panel(
            'unattributed',
            'Unattributed operations · ' + str(unmatched),
            '<br>'.join(unknown),
        )
    )
    for k, rows in sorted(buckets.items()):
        out.append(panel('category-' + str(len(out)), k + ' · ' + str(len(rows)), ''.join(rows)))
    out.append(
        '</section><section id="components"><h2>Which components depend on each other?</h2>'
        '<p>Directory groups reflect source structure. Dependencies follow candidate calls. Shared helpers have at least five distinct callers.</p>'
    )
    for i, (name, group) in enumerate(sorted(graph['components'].items())):
        body = ''.join(
            f'<p>{label} · {esc(", ".join(group[field]) or "None found")}</p>'
            for label, field in [
                ('Calls', 'out'),
                ('Called by', 'incoming'),
                ('Skipped', 'skipped'),
            ]
        )
        body += '<p>' + ' · '.join(source(path) for path in group['files']) + '</p>'
        body += (
            '<p>'
            + ' · '.join(jump('trigger-' + str(j), entries[j][3]) for j in group['triggers'])
            + '</p>'
        )
        body += (
            '<p>' + ' · '.join(jump('op-' + str(j), effects[j][3]) for j in group['effects']) + '</p>'
        )
        for j, count in group['shared']:
            f = functions[j]
            body += '<p>' + source(f['path'], f['line'], f['name']) + f' · {count} callers</p>'
        out.append(
            panel(
                f'part-{i}',
                f'{name} · {len(group["files"])} files · {len(group["effects"])} effects',
                body,
            )
        )
    out.append(
        panel(
            'pairs',
            'Suggested file pairs · ' + str(len(graph['suggestions'])),
            '<p>Experimental grouping by mutual strongest call and import relationships. '
            'Labels come from filenames. This grouping does not affect paths.</p>'
            + ''.join(
                '<p>' + esc(label) + ' · ' + source(a) + ' ↔ ' + source(b) + '</p>'
                for label, a, b, _ in graph['suggestions']
            ),
        )
    )
    out.append(
        panel(
            'cycles',
            'Recursive groups · ' + str(len(graph['cycles'])),
            ''.join(
                '<p>'
                + ', '.join(
                    source(functions[j]['path'], functions[j]['line'], functions[j]['name'])
                    for j in cycle
                )
                + '</p>'
                for cycle in graph['cycles']
            ),
        )
    )
    out.append('</section><section id="evidence"><h2>Which paths have supporting evidence?</h2>')
    for feature, links in zip(index['profile'].get('features', []), graph['transitions']):
        out.append(
            '<p>' + esc(feature['title']) + ' · ' + esc(' → '.join(links) or 'single step') + '</p>'
        )
    for m, manifest in enumerate(index['manifests']):
        if manifest.get('packages') is not None:
            names, omitted = manifest['packages']
            out.append(
                panel(
                    'deps-' + str(m),
                    manifest['path'] + ' · declared dependencies',
                    '<p>'
                    + esc(', '.join(names) or 'No supported package declarations')
                    + ' · '
                    + str(omitted)
                    + ' unparsed. Versions and transitive dependencies unverified.</p>',
                )
            )
    artifacts = index['artifacts']
    if 'workflow' in artifacts:
        out.append(
            '<p>Supplied upload component trial · destination bytes matched. Read-only write failed '
            'and preserved original bytes. Disconnecting the arrow prevented upload. '
            'Instrumented worker and local SFTP peer. Production IPC and login remain unverified.</p>'
        )
    for row in artifacts.get('jobs', {}).get('runs', []):
        feature = row['feature']
        label = 'repository' if feature is None else index['profile']['features'][feature]['title']
        out.append(
            '<p>Supplied '
            + esc(
                row['kind']
                + ' · '
                + row['tool']
                + ' '
                + row['version']
                + ' · '
                + label
                + ' · '
                + row['status']
            )
            + '</p>'
        )
    out.append(
        '<p>Source paths and line hits do not verify outcomes. External jobs are supplied records. An empty scan cannot establish safety.</p></section>'
    )
    return ''.join(out)
