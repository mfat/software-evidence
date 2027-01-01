"""Bounded source review. No target code, model output or coverage data is executed."""

import ast
import re

from . import qa_inventory as inv
from . import qa_protocol as protocol
from .core import require
from .language_adapters import adapter

WIDTH = 24
ROLES = ("forward", "reverse")
# Call categories and question topics of the existing inventory that touch the network,
# secrets, other programs or code loaded at run time.
SENSITIVE = frozenset(
    (
        "network",
        "listening",
        "credentials",
        "secrets-store",
        "secrets-flow",
        "process",
        "processes",
        "shell",
        "plugin",
        "dynamic-code",
        "privileges",
        "weakened-checks",
    )
)
VERDICTS = (
    "equivalent",
    "complementary",
    "contradiction",
    "missing condition",
    "missing exception",
    "overclaim",
    "unsupported",
    "unrelated",
    "uncertain",
)


def structures(path, text):
    """Emit every named syntax node except leaves, plus terminal control transfers."""
    lang = adapter(path)
    if not lang:
        return None
    if lang.name == "python":
        return sorted(
            (n.lineno, n.col_offset, type(n).__name__)
            for n in ast.walk(ast.parse(text))
            if hasattr(n, "lineno") and not isinstance(n, (ast.Name, ast.Constant))
        )
    from tree_sitter import Language, Parser

    if lang.name == "c":
        import tree_sitter_c as grammar

        spec = grammar.language()
    elif lang.name == "typescript":
        import tree_sitter_typescript as grammar

        spec = (
            grammar.language_tsx()
            if path.endswith(".tsx")
            else grammar.language_typescript()
        )
    else:
        import tree_sitter_javascript as grammar

        spec = grammar.language()
    root = Parser(Language(spec)).parse(text.encode()).root_node
    require(not root.has_error, "Invalid syntax")
    rows, stack = [], [root]
    while stack:
        node = stack.pop()
        if node != root and (
            node.named_child_count or node.type.endswith("_statement")
        ):
            rows.append((node.start_point.row + 1, node.start_point.column, node.type))
        stack.extend(reversed(node.named_children))
    return rows


def prepare(req, root, paths=()):
    plan, files = inv.assign(req, root)
    selected = set(paths) or set(files)
    require(selected and selected <= files.keys(), "Unknown or empty scope")
    tasks, status, hints = [], {}, {}
    for group in plan["groups"]:
        for site in group["sites"]:
            hints.setdefault((site["path"], (site["line"] - 1) // WIDTH), []).append(
                [site["line"], group["kind"], group["category"] or group["topic"]]
            )
    for path in sorted(selected):
        oid, text, _ = files[path]
        lines = text.split("\n")
        buckets = {}
        try:
            rows = structures(path, text)
            status[path] = "parsed" if rows is not None else "unsupported"
        except (ValueError, SyntaxError, RecursionError, OverflowError):
            rows, status[path] = [], "parse failure"
        except ImportError:
            # Keep the windows assignable and say why there are no syntax rows.
            rows, status[path] = [], "parser not installed"
        for line, col, kind in rows or ():
            buckets.setdefault((line - 1) // WIDTH, []).append([line, col, kind])
        for offset in range(0, len(lines), WIDTH):
            chunk = lines[offset : offset + WIDTH]
            if any(s.strip() for s in chunk):
                tasks.append(
                    {
                        "id": len(tasks),
                        "path": path,
                        "blob": oid,
                        "scope": inv.role(path),
                        "start": offset + 1,
                        "lines": chunk,
                        "syntax": buckets.get(offset // WIDTH, []),
                        "hits": hints.get((path, offset // WIDTH), []),
                    }
                )
                require(len(tasks) <= inv.MAX_SITES, "Split review scope")
    require(tasks, "No reviewable text")
    data = {
        "version": 1,
        "request": req,
        "assignment": plan["assignment_sha256"],
        "tasks": tasks,
        "parsing": status,
        "skipped": plan["brief"]["skipped"],
        "failures": plan["parse_failures"],
        "outside": sorted(files.keys() - selected),
        "inventory": plan["counts"],
    }
    return dict(data, binding=inv.digest(data))


def valid_text(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 2048


def source(pack):
    return {
        (t["path"], t["start"] + i): s
        for t in pack["tasks"]
        for i, s in enumerate(t["lines"])
    }


def excerpt(lines, path, start, end):
    require(
        type(start) is type(end) is int
        and 0 < start <= end < start + 64
        and isinstance(path, str),
        "Invalid range",
    )
    require(
        all((path, i) in lines for i in range(start, end + 1)), "Range outside review"
    )
    quote = "\n".join(lines[path, i] for i in range(start, end + 1))
    require(quote.strip(), "Blank evidence")
    return quote


def find(pack, draft):
    """Seal neutral ranges before interpretation. Replay literal searches in scope."""
    protocol.fields(draft, "binding role reader units")
    require(
        draft["binding"] == pack["binding"]
        and draft["role"] in ROLES
        and valid_text(draft["reader"]),
        "Wrong assignment",
    )
    units = draft["units"]
    require(
        isinstance(units, list) and len(units) == len(pack["tasks"]), "Missing units"
    )
    lines, refs, searches = source(pack), [], {}
    for task, row in zip(pack["tasks"], units, strict=True):
        protocol.fields(row, "id status limits ranges searches")
        require(
            type(row["id"]) is int
            and row["id"] == task["id"]
            and valid_text(row["limits"]),
            "Wrong unit",
        )
        require(
            row["status"] in ("found", "not_found", "partial")
            and isinstance(row["ranges"], list)
            and (row["status"] != "found" or row["ranges"])
            and (row["status"] != "not_found" or not row["ranges"]),
            "Invalid finding",
        )
        require(
            isinstance(row["searches"], list) and (row["searches"] or row["ranges"]),
            "Missing search",
        )
        for term in row["searches"]:
            require(valid_text(term), "Invalid search")
            if term not in searches:
                searches[term] = sum(term in s for s in lines.values())
        for item in row["ranges"]:
            protocol.fields(item, "start end note")
            require(
                valid_text(item["note"])
                and type(item["start"]) is int
                and type(item["end"]) is int
                and task["start"]
                <= item["start"]
                <= item["end"]
                < task["start"] + len(task["lines"]),
                "Invalid finding range",
            )
            refs.append(
                dict(
                    item,
                    unit=row["id"],
                    path=task["path"],
                    quote=excerpt(lines, task["path"], item["start"], item["end"]),
                )
            )
    return {"draft": draft, "refs": refs, "searches": searches}


def interpret(seal, reply, lines):
    protocol.fields(reply, "seal claims unresolved")
    require(
        reply["seal"] == inv.digest(seal)
        and isinstance(reply["claims"], list)
        and isinstance(reply["unresolved"], dict),
        "Wrong finding digest",
    )
    used = set()
    for c in reply["claims"]:
        protocol.fields(
            c,
            "refs subject property condition value polarity confidence limits challenge counter",
        )
        require(
            all(
                valid_text(c[k])
                for k in (
                    "subject",
                    "property",
                    "condition",
                    "value",
                    "limits",
                    "challenge",
                )
            )
            and c["polarity"] in ("yes", "no")
            and c["confidence"] in ("high", "medium", "low"),
            "Invalid claim",
        )
        require(
            isinstance(c["refs"], list)
            and c["refs"]
            and all(type(i) is int and 0 <= i < len(seal["refs"]) for i in c["refs"]),
            "Missing evidence",
        )
        used.update(c["refs"])
        if c["counter"] is not None:
            ref = c["counter"]
            protocol.fields(ref, "path start end quote")
            require(
                excerpt(lines, ref["path"], ref["start"], ref["end"]) == ref["quote"],
                "Bad counterexample",
            )
    remaining = {str(i) for i in range(len(seal["refs"])) if i not in used}
    require(
        set(reply["unresolved"]) == remaining
        and all(map(valid_text, reply["unresolved"].values())),
        "Unaccounted finding",
    )
    return reply["claims"]


def norm(value):
    return " ".join(value.split())


def relation(a, b):
    # Preserve case and code punctuation. Only identical propositions can be negated.
    def same(k):
        return norm(a[k]) == norm(b[k])

    if not same("subject") or not same("property"):
        return "unmatched"
    if not same("condition"):
        return "condition differs"
    if not same("value"):
        return "outcome differs"
    return "same tuple" if same("polarity") else "contradiction"


def pairs(readings):
    """Align by structured identity or common evidence. Preserve unmatched claims."""
    index = {}

    def keys(c, refs):
        yield ("tuple", norm(c["subject"]), norm(c["property"]))
        for i in c["refs"]:
            r = refs[i]
            for n in range(r["start"], r["end"] + 1):
                yield ("line", r["path"], n)

    (left, lrefs), (right, rrefs) = readings
    for j, c in enumerate(right):
        for key in keys(c, rrefs):
            index.setdefault(key, []).append(j)
    for i, c in enumerate(left):
        for j in sorted({j for k in keys(c, lrefs) for j in index.get(k, ())}):
            yield {"id": f"{i}/{j}", "signal": relation(c, right[j])}


def observed(pack, coverage):
    """Import externally collected coverage.py JSON wrapped with commit and blob IDs."""
    if coverage is None:
        return set()
    protocol.fields(coverage, "commit blobs report")
    require(coverage["commit"] == pack["request"]["commit"], "Wrong runtime revision")
    blobs = {t["path"]: t["blob"] for t in pack["tasks"]}
    report = coverage["report"]
    require(
        isinstance(report, dict) and isinstance(report.get("files"), dict),
        "Expected coverage.py files",
    )
    files = report["files"]
    require(
        files
        and coverage["blobs"] == {p: blobs.get(p) for p in files}
        and files.keys() <= blobs.keys(),
        "Wrong runtime source",
    )
    lines = source(pack)
    hits = set()
    for path, row in files.items():
        require(
            isinstance(row, dict) and isinstance(row.get("executed_lines"), list),
            "Missing runtime lines",
        )
        for n in row["executed_lines"]:
            require(type(n) is int and (path, n) in lines, "Unknown runtime line")
            hits.add((path, n))
    return hits


def compare(pack, inputs, coverage=None, judgments=None):
    lines = source(pack)
    hits = observed(pack, coverage)
    readings, queue, people, evidence = [], [], [], []
    require(len(inputs) == 2, "Two readers required")
    for role, (draft, reply) in zip(ROLES, inputs, strict=True):
        seal = find(pack, draft)
        require(
            draft["role"] == role and draft["reader"] not in people,
            "Give the forward reader first, then the reverse reader, with different names",
        )
        people.append(draft["reader"])
        claims = interpret(seal, reply, lines)
        readings.append((claims, seal["refs"]))
        evidence.append({"seal": seal, "reply": reply})
        for unit in draft["units"]:
            if unit["status"] != "found":
                queue.append([role, "unit", unit["id"], unit["status"]])
        for ref in reply["unresolved"]:
            queue.append([role, "finding", ref, "unresolved"])
        for i, c in enumerate(claims):
            reasons = []
            if c["confidence"] != "high":
                reasons.append("confidence")
            if c["counter"]:
                reasons.append("counterexample candidate")
            if re.search(
                r"\b(always|all|never|every|only|none|unconditionally)\b",
                " ".join(c[k] for k in ("subject", "property", "condition", "value")),
                re.IGNORECASE,
            ):
                reasons.append("absolute wording")
            touched = set()
            for idx in c["refs"]:
                ref = seal["refs"][idx]
                # Only a hint on a cited line counts. A hint elsewhere in the window says
                # nothing about this claim.
                if any(
                    h[2] in SENSITIVE and ref["start"] <= h[0] <= ref["end"]
                    for h in pack["tasks"][ref["unit"]]["hits"]
                ):
                    reasons.append("sensitive candidate")
                touched.update(
                    (ref["path"], n) for n in range(ref["start"], ref["end"] + 1)
                )
            evidence[-1].setdefault("runtime_lines", []).append(sorted(touched & hits))
            if reasons:
                queue.append([role, "claim", i, sorted(set(reasons))])
    binding = inv.digest([pack["binding"], inputs])
    decisions = {}
    if judgments is not None:
        protocol.fields(judgments, "binding reviewer decisions")
        require(
            judgments["binding"] == binding
            and valid_text(judgments["reviewer"])
            and judgments["reviewer"] not in people,
            "Invalid reviewer",
        )
        decisions = judgments["decisions"]
        require(type(decisions) is dict, "Invalid judgments")
    matches = []
    seen = set()
    for pair in pairs(readings):
        key = pair["id"]
        seen.add(key)
        if key in decisions:
            decision = decisions[key]
            protocol.fields(decision, "verdict reason")
            require(
                decision["verdict"] in VERDICTS and valid_text(decision["reason"]),
                "Invalid decision",
            )
            pair["decision"] = decision
        if pair["signal"] != "same tuple" or (
            key in decisions and decisions[key]["verdict"] != "equivalent"
        ):
            queue.append(["pair", key, pair["signal"]])
        matches.append(pair)
        require(len(matches) <= inv.MAX_SITES, "Split ambiguous comparison")
    require(decisions.keys() <= seen, "Unknown decision")
    for side, (claims, _) in enumerate(readings):
        paired = {int(k.split("/")[side]) for k in seen}
        queue.extend(
            [ROLES[side], "claim", i, "unpaired"]
            for i in range(len(claims))
            if i not in paired
        )
    # Keep raw pair signals for replay. A compatible review moves low-risk pairs
    # out of the residual list, but cannot dismiss a direct polarity conflict.
    residual = [
        item
        for item in queue
        if item[0] != "pair"
        or item[2] == "contradiction"
        or decisions.get(item[1], {}).get("verdict")
        not in ("equivalent", "complementary", "unrelated")
    ]
    quoted = {
        (refs[i]["path"], n)
        for claims, refs in readings
        for c in claims
        for i in c["refs"]
        for n in range(refs[i]["start"], refs[i]["end"] + 1)
    }
    leads = []
    for task in pack["tasks"]:
        missing = sorted(
            {
                row[0]
                for group in ("syntax", "hits")
                for row in task[group]
                if (task["path"], row[0]) not in quoted
            }
        )
        if missing:
            leads.append({"unit": task["id"], "path": task["path"], "lines": missing})
    return {
        "residual": residual,
        "unquoted": leads,
        "binding": binding,
        "readers": evidence,
        "pairs": matches,
        "judgments": judgments,
        "queue": queue,
        "scope": {k: v for k, v in pack.items() if k != "tasks"},
        "runtime": inv.digest(coverage) if coverage else None,
        "warning": "Agreement is not verification. Coverage is supplied line evidence only.",
    }
