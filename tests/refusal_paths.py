"""
Which refusals the compiler's model step can raise, found from the source.

The model step (`g4compile._model_step`) claims every domain and asks each its
checks, and the resolver goes back on what it raises as `g4system.Unfit` and
on nothing else (roadmap stage 6b). So a refusal on that path has to say what
it is where it is raised, and one arriving without saying has to be seen.

This walks the source of the modules domains and blocks live in, from the
coupled model's `configure` - which claims every domain, runs every late
claim and asks every check - through the calls each function makes, to every
`raise` reached. A call is followed by its name alone, to every function or
method of that name in these modules: more than the code will ever call,
never less, so a raise is listed if anything on the path could reach it.
`tests/test_go_back.py` holds the result to a checked list.

Returns a sorted list of (module, where, class raised, words), one per raise:
`where` is the enclosing function's qualified name and `words` the message's
literal text, fields as `{}`, cut to 60 characters - a raise is named by
where it is and what it says, which is how a person finds it, and never by
anything parsed out of a running error.
"""
import ast
import importlib
import inspect

MODULES = ("g4domain", "g4mech", "g4elec", "g4physics", "g4matter", "g4flow",
           "g4nuc", "g4life", "g4cantera", "g4blocks")
ROOT = ("g4domain", "CoupledModel.configure")


def _functions(module_name):
    """{qualified name: node} for every function in a module's source."""
    module = importlib.import_module(module_name)
    tree = ast.parse(inspect.getsource(module))
    out = {}

    def visit(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, f"{prefix}{child.name}.")
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out[f"{prefix}{child.name}"] = child
                visit(child, f"{prefix}{child.name}.")
    visit(tree, "")
    return out


def _called(node):
    """The names of everything a function calls: `f()`, `x.f()`."""
    names = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            func = child.func
            if isinstance(func, ast.Name):
                names.add(func.id)
            elif isinstance(func, ast.Attribute):
                names.add(func.attr)
    return names


def _words(node):
    """A message's literal text, fields as `{}`."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) else "{}"
                       for part in node.values)
    if isinstance(node, ast.BinOp):
        return _words(node.left) + _words(node.right)
    if isinstance(node, ast.BoolOp):
        return _words(node.values[-1])
    return "{}"


def _raised(function, node):
    """(class, words) for one `raise`, looking back through the function for
    an error made first and raised by name."""
    exc = node.exc
    if isinstance(exc, ast.Name):
        made = [n.value for n in ast.walk(function)
                if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
                and any(isinstance(t, ast.Name) and t.id == exc.id
                        for t in n.targets)]
        if made:
            exc = made[-1]
        else:
            chosen = [n.value for n in ast.walk(function)
                      if isinstance(n, ast.Assign) and isinstance(n.value, ast.IfExp)
                      and any(isinstance(t, ast.Name) and t.id == exc.id
                              for t in n.targets)]
            if chosen:
                sides = [chosen[-1].body, chosen[-1].orelse]
                return (" or ".join(getattr(s, "id", "?") for s in sides),
                        "{}")
            return exc.id, "{}"
    if not isinstance(exc, ast.Call):
        return type(exc).__name__, "{}"
    func = exc.func
    if isinstance(func, ast.Name) and func.id != "kind":
        cls = func.id
    elif isinstance(func, ast.Attribute):
        cls = func.attr
    else:
        # `raise kind(...)`, where `kind` was chosen just before
        chosen = [n.value for n in ast.walk(function)
                  if isinstance(n, ast.Assign) and isinstance(n.value, ast.IfExp)
                  and any(isinstance(t, ast.Name) and t.id == func.id
                          for t in n.targets)]
        cls = (" or ".join(getattr(s, "id", "?") for s in
                           (chosen[-1].body, chosen[-1].orelse))
               if chosen else getattr(func, "id", "?"))
    words = _words(exc.args[0]) if exc.args else ""
    return cls, " ".join(words.split())[:60]


def scan():
    functions = {}
    for module in MODULES:
        for name, node in _functions(module).items():
            functions[(module, name)] = node
    by_name = {}
    for key in functions:
        by_name.setdefault(key[1].rsplit(".", 1)[-1], []).append(key)
    reached, queue = set(), [ROOT]
    while queue:
        key = queue.pop()
        if key in reached or key not in functions:
            continue
        reached.add(key)
        for name in _called(functions[key]):
            queue.extend(by_name.get(name, ()))
    found = []
    for module, name in reached:
        function = functions[(module, name)]
        for node in ast.walk(function):
            if isinstance(node, ast.Raise) and node.exc is not None:
                # A raise inside a nested function belongs to that function.
                owner = min((f for f in ast.walk(function)
                             if isinstance(f, (ast.FunctionDef,
                                               ast.AsyncFunctionDef))
                             and f.lineno <= node.lineno
                             <= getattr(f, "end_lineno", f.lineno)),
                            key=lambda f: f.end_lineno - f.lineno)
                if owner is not function:
                    continue
                cls, words = _raised(function, node)
                found.append((module, name, cls, words))
    return sorted(found)
