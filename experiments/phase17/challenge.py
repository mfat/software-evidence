"""Small adversarial lexical controls. Input is a trusted fixture."""

import ast
import json
import sys
from pathlib import Path

from code2flow.engine import map_it
from pyan.analyzer import CallGraphVisitor

from portal import review_scan
from tools.compare_python_graphs import extract


def run(tsv):
    path = Path(__file__).with_name("decoys.py")
    text = path.read_text()
    _, cst = extract(text)
    graph = CallGraphVisitor.from_sources([(text, "unit")])
    pyan = {
        (a.ast_node.lineno, b.ast_node.lineno)
        for a, items in graph.uses_edges.items()
        for b in items
        if a.defined
        and b.defined
        and all(isinstance(n.ast_node, ast.FunctionDef) for n in (a, b))
    }
    _, _, calls = map_it([str(path)], "py", True, [], [], [], [], False, None)
    flow = {(e.node0.line_number, e.node1.line_number) for e in calls}
    joern = {
        (int(a), int(b))
        for _, a, b in (s.split("\t") for s in tsv.read_text().splitlines())
        if int(b)
    }
    unit = review_scan._parse("decoys.py", path.read_bytes())
    functions = []
    review_scan._link(functions, [], 0, unit)
    native = {
        (f["line"], functions[j]["line"])
        for f in functions
        for _, _, j in f["calls"]
        if j is not None
    }
    pairs = {
        "direct": (6, 3),
        "left": (23, 20),
        "right": (30, 27),
        "reference": (9, 3),
        "shadow": (12, 3),
        "dead": (15, 3),
        "wrong_left": (23, 27),
        "wrong_right": (30, 20),
        "isolated": (33, 3),
    }
    return {
        name: [k for k, p in pairs.items() if p in edges]
        for name, edges in [
            ("native_lexical", native),
            ("libcst", cst),
            ("pyan", pyan),
            ("code2flow", flow),
            ("joern", joern),
        ]
    }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
