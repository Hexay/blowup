"""Find a package's public callables that take an argument worth growing, and how to call them."""
import importlib
import inspect
import pkgutil
import types
import typing
from dataclasses import dataclass, field

SKIP_MODULES = {"tests", "test", "testing", "conftest", "setup", "__main__", "vendor", "examples", "benchmarks"}
FILLERS = {"int": 10, "float": 1.0, "bool": False, "str": "a", "bytes": b"a", "list": [], "tuple": (), "dict": {}, "None": None}
NAME_FILLERS = {"width": 80, "maxlen": 80, "max_width": 80, "length": 80, "size": 80, "n": 10, "encoding": "utf-8", "sep": ",", "prefix": "a", "suffix": "a"}
VARIADIC = (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)


@dataclass(frozen=True)
class Target:
    """One parameter to grow: `path` is importable from `module`, `slot` receives the input, `fill` holds the other arguments."""
    module: str
    path: str
    slot: str
    kind: str  # function | method (called on a new instance)
    fill: dict = field(default_factory=dict, hash=False)
    positional: tuple = ()
    init: dict = field(default_factory=dict, hash=False)  # constructor arguments for a method

    @property
    def name(self):
        return f"{self.module}.{self.path}({self.slot})"

    def source(self, argument):
        """A script that makes the same call with `argument`, itself Python source."""
        values = {**{k: repr(v) for k, v in self.fill.items()}, self.slot: argument}
        first = [argument] if self.slot == "*" else [values.pop(name) for name in self.positional]
        named = [] if self.slot == "*" else [f"{k}={v}" for k, v in values.items()]
        top, _, member = self.path.partition(".")
        made = f"({', '.join(f'{k}={v!r}' for k, v in self.init.items())})" if self.kind == "method" else ""
        owner = top + made + (f".{member}" if member else "")
        return f"from {self.module} import {top}; {owner}({', '.join(first + named)})"


def modules(package):
    root = importlib.import_module(package)
    yield root
    for info in pkgutil.walk_packages(getattr(root, "__path__", []), package + ".", onerror=lambda _: None):
        parts = info.name.split(".")[1:]
        if any(p.startswith("_") or p in SKIP_MODULES or p.startswith("test_") for p in parts):
            continue
        try:
            yield importlib.import_module(info.name)
        except BaseException:
            continue


def filler(parameter):
    """A plausible value for a required parameter that is not the one under test, or None if nothing fits."""
    if parameter.name in NAME_FILLERS:
        return NAME_FILLERS[parameter.name]
    note = parameter.annotation
    if isinstance(note, types.UnionType) or typing.get_origin(note) is typing.Union:
        note = typing.get_args(note)[0]
    note = note if isinstance(note, str) else getattr(note, "__name__", "")
    return FILLERS.get(note.split("[")[0].split("|")[0].strip())


def slots(function, skip_first):
    """Yield (slot, fill, positional-only names) for each required parameter, or for the first optional one when none is required."""
    try:
        parameters = list(inspect.signature(function).parameters.values())[skip_first:]
    except (ValueError, TypeError):
        return
    named = [p for p in parameters if p.kind not in VARIADIC]
    required = [p for p in named if p.default is p.empty]
    if len(required) > 4:
        return
    if not required:
        star = [p for p in parameters if p.kind is inspect.Parameter.VAR_POSITIONAL]
        first = star or named[:1]
        if first:
            yield ("*" if star else first[0].name), {}, positional_only(first)
        return
    for chosen in required:
        fill = {p.name: filler(p) for p in required if p is not chosen}
        if all(value is not None for value in fill.values()):
            yield chosen.name, fill, positional_only(required)


def positional_only(parameters):
    return tuple(p.name for p in parameters if p.kind is p.POSITIONAL_ONLY)


def constructor_arguments(cls):
    """Values for the required constructor parameters, or None if one needs something we cannot make up."""
    try:
        parameters = inspect.signature(cls).parameters.values()
    except (TypeError, ValueError):
        return None
    required = [p for p in parameters if p.default is p.empty and p.kind not in VARIADIC]
    if len(required) > 4 or positional_only(required):
        return None
    # Without an annotation, guess text: a wrong guess is caught when the worker constructs the object.
    values = {p.name: "a" if filler(p) is None and p.annotation is p.empty else filler(p) for p in required}
    return None if None in values.values() else values


def class_members(cls):
    """Yield (name, function, kind, leading parameters to skip, constructor arguments)."""
    init = constructor_arguments(cls)
    for name, raw in vars(cls).items():
        if name.startswith("_"):
            continue
        if isinstance(raw, (classmethod, staticmethod)):
            yield name, raw.__func__, "function", int(isinstance(raw, classmethod)), {}
        elif isinstance(raw, types.FunctionType) and init is not None:
            yield name, raw, "method", 1, init


def targets(package):
    """Every public parameter worth growing once, under its shortest import path. Top-level exports come first."""
    seen = {}

    def rank(target, home):
        """Prefer a top-level export, then the defining module, over an incidental re-import."""
        return target.module != package, target.module != home, len(target.name)
    for module in modules(package):
        for name, value in sorted(vars(module).items()):
            home = getattr(value, "__module__", None) or ""
            if name.startswith("_") or home.split(".")[0] != package.split(".")[0]:
                continue
            if isinstance(value, type):
                found = [(f"{name}.{member}", *rest) for member, *rest in class_members(value)]
                if not issubclass(value, BaseException):
                    found.append((name, value, "function", 0, {}))
            elif callable(value) and not isinstance(value, types.ModuleType):
                found = [(name, value, "function", 0, {})]
            else:
                continue
            for path, function, kind, skip, init in found:
                for slot, fill, positional in slots(function, skip):
                    target = Target(module.__name__, path, slot, kind, fill, positional, init)
                    key = (getattr(function, "__module__", ""), getattr(function, "__qualname__", path), slot)
                    if key not in seen or rank(target, home) < seen[key][0]:
                        seen[key] = rank(target, home), target
    return sorted((target for _, target in seen.values()), key=lambda t: (t.module.count("."), t.kind, bool(t.init), t.name))


def owner_of(target):
    owner = importlib.import_module(target.module)
    for part in target.path.split(".")[:-1]:
        owner = getattr(owner, part)
    return owner


def bind(target):
    """Return a function that calls the target with the given input."""
    owner, member = owner_of(target), target.path.split(".")[-1]

    def call(argument):
        function = getattr(owner(**target.init) if target.kind == "method" else owner, member)
        if target.slot == "*":
            return function(argument)
        values = {**target.fill, target.slot: argument}
        first = [values.pop(name) for name in target.positional]
        return function(*first, **values)
    return call
