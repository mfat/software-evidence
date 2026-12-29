# Does the original value reach this argument?

These 12 small Python examples define the expected answers for cross-file tracing. They are a test specification written before the tracer. The examples have no measured tracing results.

Each numbered directory is a separate source root. Start at the indicated parameter of `run`. Follow the value it received on entry. Does that value reach **this particular positional argument of this call in this file**? Equal text, equal names and a call to a different function do not establish that connection.

For example, in [10](10/entry.py#L5-L7) the code saves the title before replacing it. The saved value goes to the right-hand argument of [the log call](10/view.py#L5). [11](11/entry.py#L5-L7) changes only the order of the arguments. The title can still reach the same line, but it goes to the left-hand argument. The answer for the right-hand argument changes.

## Answer key

Argument numbers start at zero. For `logging.info`, the format string occupies position 0.

| Case | Selected argument | Expected | Decisive fact or first unknown |
| --- | --- | --- | --- |
| [01](01/entry.py#L5) | [Log 1](01/view.py#L5) | Reaches | The imported function takes the original title as `label`. |
| [02](02/entry.py#L5) | [Log 1](02/view.py#L5) | Does not reach | A literal replaces the title before the call. |
| [03](03/entry.py#L5) | [Log 1](03/view.py#L5) | Unresolved | The caller supplies a callback. Its return value is unknown. |
| [04](04/paths.py#L2) | [Open 0](04/archive.py#L2) | Reaches | The helper returns its input. [The caller](04/entry.py#L6-L7) passes that result to a second module. |
| [05](05/paths.py#L2) | [Open 0](05/archive.py#L2) | Does not reach | The helper accepts the input but returns a constant filename. |
| [06](06/paths.py#L2) | [Open 0](06/archive.py#L2) | Unresolved | The helper can return the input or a constant depending on a flag. |
| [07](07/ui/entry.py#L7) | [Panel log 1](07/ui/panel.py#L5) | Reaches | Two modules define `show`. The alias `render` selects the panel. |
| [08](08/ui/entry.py#L6-L7) | [Panel log 1](08/ui/panel.py#L5) | Does not reach | The title goes to [the preview](08/ui/preview.py#L5). The panel receives a literal. |
| [09](09/ui/entry.py#L5) | [Panel log 1](09/ui/panel.py#L5) | Unresolved | A runtime attribute name selects which function to call. |
| [10](10/entry.py#L7) | [Log 2](10/view.py#L5) | Reaches | The saved value survives reassignment and reaches `right`. |
| [11](11/entry.py#L7) | [Log 2](11/view.py#L5) | Does not reach | The saved value reaches `left` only. |
| [12](12/entry.py#L6) | [Log 2](12/view.py#L5) | Unresolved | The tuple contains the title and a literal. The index is unknown. |

## Supported source model

- Read a single isolated root at a fixed Git commit. Identify local modules by their paths within that root. Resolve explicit module and function imports, aliases and package-relative imports with a regular package. Never consult the host's import path or import the examples.
- Follow direct calls between top-level synchronous functions with ordinary positional parameters. Bind each argument to the matching position. Follow an unchanged value through local name copies, a single unconditional return and an assignment of that return to a caller's variable. Rebinding a name replaces only that binding. A literal has a distinct origin even if the original input could equal it.
- Treat the selected `open` or `logging.info` argument as the endpoint. The question ends before the operation executes. Assume the names in these examples have their ordinary lexical bindings. No external library behavior, mutation, monkey-patching or other callers are modeled.
- Stop at a callback with an unknown return, a conditional choice of returns, a dynamic call target or a variable index. In 12 the tuple's elements are known. Selection is the first uncertain step. A possible path through an unsupported construct stays unresolved. This version makes no promise for methods, decorators, loops, recursion, wildcard imports, keyword binding, transformations or general container analysis.

A negative applies only to the selected argument along the modeled calls. A missing source file, an unsupported expression or a failed scan cannot justify a negative. None of these answers establish execution, what gets logged, whether a file opens, or whether an application is safe.

## For tool authors

1. Read [queries.json](queries.json). Give a scanner only the numbered source root and the corresponding question. The case ID is for joining results. Do not use IDs, sibling directories, this guide or the answer key as analysis inputs.
2. `source` identifies a parameter. `use` identifies the called name, and `argument` is its zero-based positional slot. Each location is `[relative file, line, column, exact text]`. Lines and character columns start at one. Text covers the referenced syntax on the first line. A location is relative to its case directory at the pinned revision.
3. Compare the observed result with [expected.json](expected.json) only after scanning. `imports` lists the entry module's local import bindings in source order, including competing names. These are context for resolving calls. Only `path` asserts a complete route.
4. For `reaches`, each ordered step starts with a role followed by the four location fields. `parameter` marks a binding, `argument` a value passed to a helper, `return` the helper's return statement, `assign` the receiving name and `use` the selected argument expression. In 04 the call and the assignment cite different columns of the same line, with the helper's return between them.
5. For `does_not_reach`, `boundary` cites the decisive statement and `reason` identifies why the link is absent. For `unresolved`, they identify the first unsupported decision. Both require an empty complete path. Never count a missing result as either outcome.

## Check the specification

From the repository root with Python 3.12, run

```sh
python3 -B -S -m unittest -v tests.test_python_paths
```

The [tests](../../../tests/test_python_paths.py) check the counts, source locations, argument positions, operation inventory and frozen file hashes without executing fixture code. They do not trace paths or score accuracy. Preserve v1 for future comparisons. Put revisions in a new directory with a new version and document any expectation changes.
