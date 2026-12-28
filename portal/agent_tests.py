"""Bounded source assertions on the inert, column-preserving view from agent_queue.

Only a menu number is selectable. A second parse after one local edit must
produce a different observation at the same selector. A parse error, missing
selector or changed record alone never counts as a successful control.
"""

from dataclasses import dataclass
import re
from typing import NamedTuple

from .core import DIGEST, require

SCHEMA = 'software-evidence/agent-test/1'
SCOPE = ('Checks the spelling and structure of the sanitized source excerpt. '
         'Nearby lines need not run together. No application code runs.')
# The queue has already removed comments and replaced literals. Quoted tokens
# are opaque here too. Only short, plain identifiers may appear in a report.
_TOKEN = re.compile(r'''(?:[bBrRuUfF]{0,2})(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')|'''
                    r'\w+|->|!=|==|>=|<=|&&|\|\||\*\*|:=|[^\s]')
_NAME = re.compile(r'[A-Za-z_][A-Za-z_0-9]{0,98}')
_ODD = re.compile(r'[a-fA-F0-9]{17}|[0-9]{7}|(?:gh[pousr]_|github_pat_|sk_live_|AKIA)[a-zA-Z0-9_]{8}')
_PAIRS = {'(': ')', '[': ']', '{': '}'}
_INVERSE = {'==': '!=', '!=': '==', '<': '>', '>': '<', '<=': '>=', '>=': '<='}
_FLAGS = {'True': 'False', 'False': 'True', 'TRUE': 'FALSE', 'FALSE': 'TRUE'}


class Token(NamedTuple):
    word: str
    line: int
    column: int


def _name(word):
    return _NAME.fullmatch(word) and word != '_' and not _ODD.search(word)


def _tokens(lines):
    return {n: [Token(m[0], n, m.start() + 1) for m in _TOKEN.finditer(text)]
            for n, text in lines.items()}


def _group(tokens, start):
    """Split written argument expressions, ignoring delimiters inside groups."""
    stack = [')']
    args, arg = [], []
    for i in range(start + 1, len(tokens)):
        token = tokens[i]
        word = token.word
        if word in _PAIRS:
            stack.append(_PAIRS[word])
        elif word in _PAIRS.values():
            if word != stack.pop():
                return None
            if not stack:
                return args + ([arg] if arg else []), i
        elif len(stack) == 1:
            # Lambda parameters can contain ungrouped commas. Accept only the
            # unambiguous single-parameter form used by button callbacks.
            if word == 'lambda' and not (i + 2 < len(tokens) and _name(tokens[i + 1].word)
                                          and tokens[i + 2].word == ':'):
                return None
            if word in ('for', 'yield', ';'):
                return None
            if word == ',':
                if not arg:
                    return None
                args.append(arg)
                arg = []
                continue
        arg.append(token)
    return None


def _call(tokens, language):
    """Resolve a direct call or a method on a call, following the recorded column."""
    i = 0
    while i < len(tokens) and _name(tokens[i].word):
        i += 1
        if i < len(tokens) and tokens[i].word == '(':
            parsed = _group(tokens, i)
            if not parsed:
                return None
            args, end = parsed
            if language == 'c' or end + 1 == len(tokens) or tokens[end + 1].word != '.':
                return tokens[i], args, tokens[end]
            i = end + 1
        if language != 'python' or i >= len(tokens) or tokens[i].word != '.':
            break
        i += 1
    return None


def _path(tokens):
    if (not tokens or len(tokens) > 9 or len(tokens) % 2 == 0
            or any(not _name(t.word) for t in tokens[::2])
            or any(t.word not in ('.', '->') for t in tokens[1::2])):
        return None
    value = ''.join(t.word for t in tokens)
    return value if len(value) <= 100 else None


def _invocation(tokens):
    """Exact outer call, optionally enclosing one identifiable argument path."""
    start = next((i for i, t in enumerate(tokens) if t.word == '('), 0)
    name = _path(tokens[:start])
    group = _group(tokens, start) if name else None
    if group and group[1] == len(tokens) - 1:
        return name, tokens[start - 1], group[0]
    return None


def _other(token):
    return 'alternate' if token.word != 'alternate' else 'different'


@dataclass(frozen=True)
class Observation:
    kind: str
    selector: dict
    value: dict
    label: str
    token: Token
    replacement: str
    description: str

    def instruction(self):
        return dict(kind=self.kind, **self.selector, equals=self.value)


def _argument(pos, tokens, language):
    keyword = None
    if (language == 'python' and len(tokens) >= 3 and _name(tokens[0].word)
            and tokens[1].word == '='):
        keyword, tokens = tokens[0], tokens[2:]
    start = f'The {keyword.word} keyword' if keyword else f'Argument {pos}'
    selector = dict(position=pos)
    value = dict(keyword=keyword.word) if keyword else {}
    name = _path(tokens)
    nested = _invocation(tokens)
    if name:
        where = tokens[-1]
        value.update(reference=name)
        label = f'{start} is written as {name}.'
        replacement = _FLAGS.get(name, _other(where))
    elif nested:
        func, where, args = nested
        path = _path(args[0]) if len(args) == 1 else None
        value.update(call=func)
        if path:
            value.update(argument=path)
        label = f'{start} calls {func}' + (f' with {path}.' if path else '.')
        replacement = _other(where)
    elif keyword and len(tokens) == 1 and re.fullmatch(r'[0-9]{1,3}', tokens[0].word):
        where = tokens[0]
        positive = int(where.word) > 0
        value.update(positive_integer=positive)
        label = f'{start} is written as ' + ('a positive integer.' if positive else 'zero.')
        replacement = '0' if positive else '1'
    elif keyword:
        where = keyword
        replacement = _other(where)
        label = f'Argument {pos} names the {keyword.word} keyword.'
    else:
        return None
    return Observation('argument', selector, value, label, where, replacement,
                       f'Change one token in argument {pos} to {replacement}.')


def _assignment(rows, first, pos, name):
    """A name in common is a textual link only. Do not infer reaching definitions."""
    for n in range(first - 1, first - 10, -1):
        if n not in rows:
            break
        line = rows[n]
        if line and line[-1].word == ';':
            line = line[:-1]
        at = next((i for i, t in enumerate(line) if t.word == '='), 0)
        if (not at or line[at - 1].word != name
                or any(t.word in ('.', '->', ',', ';', '=') for t in line[:at - 1])):
            continue
        call = _invocation(line[at + 1:])
        if not call:
            continue
        func, token, args = call
        value = dict(name=name, call=func)
        label = f'An earlier line assigns {name} from {func}'
        inner = _invocation(args[0]) if len(args) == 1 else None
        if inner:
            value.update(nested_call=inner[0])
            label += f' using {inner[0]}'
        use = f'Argument {pos}' if pos else 'The object before the dot'
        slot = dict(position=pos) if pos else dict(receiver=True)
        return Observation('assignment', dict(line=n, **slot), value,
                           f'{label}. {use} uses the same name.', token, _other(token),
                           'Change the earlier function name while keeping the target call intact.')
    return None


def _decision(line):
    """Read a nearby comparison, without claiming that it guards this call."""
    active = False
    for i, t in enumerate(line):
        if t.word in ('if', 'elif', 'while'):
            active = True
        if t.word in (';', ':', '{'):
            active = False
        if not active or t.word not in _INVERSE or i < 2 or i + 1 >= len(line):
            continue
        if line[i - 2].word not in ('if', 'elif', 'while', '(', '&&', '||', 'and', 'or'):
            continue
        if i + 2 < len(line) and line[i + 2].word not in (')', ':', 'else', '&&', '||', 'and', 'or'):
            continue
        left, right = line[i - 1].word, line[i + 1].word
        if right.startswith(('"', "'")):
            right = 'a quoted value'
        elif not _name(right):
            continue
        if _name(left):
            return Observation('comparison', dict(line=t.line, column=t.column),
                               dict(left=left, operator=t.word, right=right),
                               f'A nearby condition compares {left} with {right} using {t.word}.',
                               t, _INVERSE[t.word], 'Switch the comparison operator on this line.')
    return None


def _truth_test(line, language):
    """Only a complete single-line condition on a name or one direct call."""
    if len(line) < 3 or line[0].word not in ('if', 'elif', 'while'):
        return None
    if language == 'c':
        if line[1].word != '(' or line[-1].word != ')':
            return None
        body, op = line[2:-1], '!'
    else:
        if line[-1].word != ':':
            return None
        body, op = line[1:-1], 'not '
    if not body:
        return None
    token = body[0]
    negative = token.word == op.strip()
    expression = body[1:] if negative else body
    call = _invocation(expression)
    name = call[0] if call else _path(expression)
    if not name:
        return None
    value = dict(name=name, call=bool(call), negated=negative)
    subject = f'the result of {name}' if call else name
    label = 'negates' if negative else 'directly tests'
    edit = ' ' * len(token.word) if negative else op + token.word
    return Observation('condition', dict(line=token.line), value,
                       f'A nearby condition {label} {subject}.', token, edit,
                       'Toggle the negation of this condition.')


def _observations(ctx, lines):
    first, last = ctx['target']
    language = ctx['language']
    start, end = ctx['function']
    rows = _tokens({n: s for n, s in lines.items() if start <= n <= end})
    col = ctx['record']['column']
    tokens = [t for n in range(first, last + 1) for t in rows[n]
              if n != first or t.column >= col]
    if not tokens or tokens[0].column != col:
        return []
    if language == 'c' and tokens[0].word != ctx['record']['symbol']:
        return []
    call = _call(tokens, language)
    if not call or call[2].line != last:
        return []
    opening, args, _ = call
    assignments, comparisons, arguments = [], [], []
    if language == 'python' and tokens[1].word == '.' and tokens[3] == opening:
        receiver = _assignment(rows, first, None, tokens[0].word)
        if receiver:
            assignments.append(receiver)
    for pos, arg in enumerate(args[:24], 1):
        check = _argument(pos, arg, language)
        if check:
            arguments.append(check)
        if len(arg) == 1 and _name(arg[0].word):
            assignment = _assignment(rows, first, pos, arg[0].word)
            if assignment:
                assignments.append(assignment)
    for n in sorted(set(ctx['decisions']) & rows.keys(), key=lambda n: (abs(first - n), n)):
        if abs(first - n) <= 12:
            decision = _decision(rows[n]) or _truth_test(rows[n], language)
            if decision:
                comparisons.append(decision)
    # A literal-only or empty call can still be checked at its exact column.
    arity = Observation('arity', {}, dict(count=len(args)),
                        f'The call has {len(args)} written argument expression' + ('.' if len(args) == 1 else 's.'), opening,
                        '(alternate, ' if args else '(alternate',
                        'Insert one synthetic argument at the start of this call.')
    arguments.sort(key=lambda o: ('keyword' not in o.value, 'call' not in o.value))
    return assignments[:1] + comparisons[:1] + arguments + [arity]


def _source(ctx):
    record = ctx['record']
    require(ctx['language'] in ('python', 'c') and 0 < len(ctx['lines']) <= 100
            and len(ctx['decisions']) <= 100 and re.fullmatch(DIGEST, ctx['filesha256'])
            and re.fullmatch(DIGEST, record['id']), 'Unexpected source context')
    lines = dict(ctx['lines'])
    first, last = ctx['target']
    start, end = ctx['function']
    require(len(lines) == len(ctx['lines']) and 1 <= start <= first <= last <= end
            and 0 < record['column'] and [first, last] == [record['line'], record['end']]
            and last - first < 100 and all(n in lines for n in range(first, last + 1))
            and sum(len(text) for text in lines.values()) <= 4096,
            'Invalid or incomplete source excerpt')
    return lines


def _trial(ctx, lines, selected):
    t = selected.token
    changed = dict(lines)
    text = lines[t.line]
    offset = t.column - 1
    changed[t.line] = text[:offset] + selected.replacement + text[offset + len(t.word):]
    # Preserve the same selector and require the edited value to be observable.
    # A broken snippet or a lost argument is inconclusive.
    for item in _observations(ctx, changed):
        if item.kind == selected.kind and item.selector == selected.selector:
            if item.value != selected.value:
                return item.value
    return None


def _menu(ctx, lines):
    items = []
    for item in _observations(ctx, lines):
        if _trial(ctx, lines, item) is not None:
            items.append(item)
        if len(items) == 6:
            break
    return items


def options(context: dict) -> list[dict]:
    """Expose compact, verified choices only. No caller-supplied test language."""
    items = _menu(context, _source(context))
    return [dict(id=i, kind=o.kind, line=o.token.line, label=o.label)
            for i, o in enumerate(items, 1)]


def exercise(context: dict, choice: int) -> dict:
    """Run an exact property and require a discriminating single-edit control."""
    lines = _source(context)
    items = _menu(context, lines)
    require(type(choice) is int and 1 <= choice <= len(items), 'Unsupported source test')
    selected = items[choice - 1]
    assertion = selected.instruction()
    original = [o for o in _observations(context, lines) if o.instruction() == assertion]
    require(len(original) == 1, 'Source assertion did not match exactly once')
    other = _trial(context, lines, selected)
    require(other is not None and other != assertion['equals'], 'Control did not reject the assertion')
    t = selected.token
    return dict(schema=SCHEMA, choice=choice, record=context['record']['id'],
                filesha256=context['filesha256'], language=context['language'],
                target=list(context['target']), line=t.line, label=selected.label,
                property=assertion, scope=SCOPE,
                control=dict(line=t.line, column=t.column, width=len(t.word),
                             replacement=selected.replacement, description=selected.description,
                             observed=other),
                results=dict(original='pass', control='pass'))
