"""Bounded syntax landmarks for the offline reader. Never infer execution."""
import ast
from bisect import bisect_left, bisect_right
from collections import defaultdict
from typing import NamedTuple

from .language_adapters import adapter


class Branch(NamedTuple):
    start: int
    end: int
    header: int
    arm: str
    exit: tuple[int, str] | None
    after: int | None


def _exit(node):
    if isinstance(node, (ast.Return, ast.Raise)):
        return node.lineno, type(node).__name__
    return None


def _python(source):
    # Python AST treats "elif" as a nested If in orelse. Propagate the
    # outer next sibling so every arm links to the same continuation.
    lines = source.split('\n')
    tree = ast.parse(source)
    after = {}
    for parent in ast.walk(tree):
        for _, body in ast.iter_fields(parent):
            if not isinstance(body, list):
                continue
            for i, node in enumerate(body):
                if not isinstance(node, ast.If):
                    continue
                if i+1 < len(body):
                    after[node] = body[i+1].lineno
                elif (isinstance(parent, ast.If) and body is parent.orelse
                      and lines[node.lineno-1].lstrip().startswith('elif')):
                    after[node] = after.get(parent)
                last = node.body[-1]
                yield Branch(node.lineno, last.end_lineno, node.lineno, 'if',
                             _exit(last),
                             after.get(node))
                if node.orelse:
                    first, last = node.orelse[0], node.orelse[-1]
                    if isinstance(first, ast.If) and lines[first.lineno-1].lstrip().startswith('elif'):
                        continue
                    yield Branch(first.lineno, last.end_lineno, node.lineno, 'else',
                                 _exit(last),
                                 after.get(node))


def _braces(source, path, language):
    from tree_sitter import Language, Parser
    if language == 'c':
        import tree_sitter_c
        grammar = tree_sitter_c.language()
    elif language == 'typescript':
        import tree_sitter_typescript as ts
        grammar = ts.language_tsx() if path.endswith('.tsx') else ts.language_typescript()
    else:
        import tree_sitter_javascript
        grammar = tree_sitter_javascript.language()
    tree = Parser(Language(grammar)).parse(source.encode())
    if tree.root_node.has_error:
        return
    stack = [tree.root_node]
    while stack:
        node = stack.pop()
        stack.extend(reversed(node.named_children))
        if node.type != 'if_statement' or not node.parent:
            continue
        following = node.next_named_sibling
        if node.parent.type not in ('program', 'statement_block', 'compound_statement'):
            following = None
        while following and following.type == 'comment':
            following = following.next_named_sibling
        for field, arm in [('consequence', 'if'), ('alternative', 'else')]:
            part = node.child_by_field_name(field)
            if part is None:
                continue
            if part.type == 'else_clause':
                part = next((v for v in part.named_children if v.type != 'comment'), None)
                if not part:
                    continue
            start = node.start_point.row if arm == 'if' else part.start_point.row
            end = part.end_point.row
            # A citation has no column. Don't assign a shared line to either arm.
            if arm == 'else' and start == node.child_by_field_name('consequence').end_point.row:
                start += 1
            if arm == 'if' and node.child_by_field_name('alternative') is not None:
                if node.child_by_field_name('alternative').start_point.row == end:
                    end -= 1
            last = part
            if part.type in ('statement_block', 'compound_statement'):
                last = next((v for v in reversed(part.named_children) if v.type != 'comment'), None)
            exit_point = None
            if last and last.type in ('return_statement', 'throw_statement'):
                exit_point = (last.start_point.row+1, last.type.split('_')[0].capitalize())
            yield Branch(start+1, end+1, node.start_point.row+1, arm, exit_point,
                         following.start_point.row+1 if following else None)


def landmarks(files, answers):
    """Index only cited lines. Return line numbers, never extra source text."""
    wanted = defaultdict(set)
    for answer in answers:
        for claim in answer['claims']:
            for ref in claim['citations']:
                wanted[ref['path']].update(range(ref['start'], ref['end']+1))
    result = {}
    for path, numbers in wanted.items():
        language = adapter(path)
        source = files[path][1]
        if not language or len(source) > 250000 or '\r' in source.replace('\r\n', ''):
            continue
        if language.name not in ('python', 'javascript', 'typescript', 'c'):
            continue
        try:
            branches = list(_python(source) if language.name == 'python' else
                            _braces(source, path, language.name))
        except (ImportError, SyntaxError, ValueError, RecursionError, OverflowError):
            continue
        # Sweep ordered citations rather than visiting every line in every branch.
        ordered = sorted(numbers)
        spans = [(b, bisect_left(ordered, b.start), bisect_right(ordered, b.end))
                 for b in branches if b.end >= b.start]
        # Avoid a quadratic index for deeply nested or heavily minified input.
        if sum(end-start for _, start, end in spans) > 32 * len(numbers):
            continue
        for b, start, end in spans:
            for i in range(start, end):
                result.setdefault((path, ordered[i]), []).append(b)
    return result
