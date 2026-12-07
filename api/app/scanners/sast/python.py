import ast
import re
import warnings
from collections import defaultdict

from app.scanners.sast.rule import SastRule

EVAL = SastRule(
    "py-eval",
    "high",
    "eval() on a value that is not a constant",
    "Parse the input explicitly, for example with ast.literal_eval or json.loads.",
)
EXEC = SastRule(
    "py-exec",
    "high",
    "exec() on a value that is not a constant",
    "Replace dynamic code execution with a fixed set of functions.",
)
SHELL = SastRule(
    "py-subprocess-shell",
    "high",
    "subprocess call with shell=True",
    "Pass the command as a list of arguments and leave shell=False.",
)
SQL = SastRule(
    "py-sql-injection",
    "high",
    "SQL query built from strings",
    "Use query parameters: execute(sql, params).",
)
PICKLE = SastRule(
    "py-pickle",
    "medium",
    "pickle can run code while loading",
    "Never unpickle untrusted data; use JSON or another data-only format.",
)
YAML = SastRule(
    "py-yaml-load",
    "high",
    "yaml.load without a safe loader",
    "Use yaml.safe_load.",
)
TLS = SastRule(
    "py-tls-verify-disabled",
    "medium",
    "TLS certificate verification is disabled",
    "Remove verify=False, or point verify at your certificate authority file.",
)
DEBUG = SastRule(
    "py-flask-debug",
    "medium",
    "Flask debug mode is enabled",
    "Never run with debug=True outside local development.",
)
WEAK_HASH = SastRule(
    "py-weak-hash",
    "low",
    "Weak hash function (MD5 or SHA-1)",
    "Use SHA-256, or a password hashing function such as bcrypt for passwords.",
)


COMMAND = SastRule(
    "py-os-command",
    "high",
    "Shell command built from a value",
    "Use subprocess.run with a list of arguments.",
)
MARSHAL = SastRule(
    "py-marshal",
    "medium",
    "marshal is not safe for untrusted data",
    "Use JSON or another data-only format.",
)
JWT = SastRule(
    "py-jwt-unverified",
    "high",
    "JWT signature verification is disabled",
    "Verify the signature and pass the expected algorithms to jwt.decode.",
)

_SQL_TEXT = re.compile(
    r"\b(?:SELECT\b.{0,500}?\bFROM|INSERT\s+INTO|UPDATE\b.{0,200}?\bSET|DELETE\s+FROM)\b",
    re.IGNORECASE | re.DOTALL,
)


def _dotted(node: ast.expr, aliases: dict[str, str]) -> str:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    root = aliases.get(node.id, node.id) if isinstance(node, ast.Name) else ""
    return ".".join([root, *reversed(parts)])


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    return next((k.value for k in call.keywords if k.arg == name), None)


def _is(node: ast.expr | None, value: bool) -> bool:
    return isinstance(node, ast.Constant) and node.value is value


def _is_constant(node: ast.AST, constants: set[str]) -> bool:
    """True when the value cannot depend on input: literals and names bound only to literals."""
    stack = [node]
    while stack:
        item = stack.pop()
        if isinstance(item, ast.Name):
            if item.id not in constants:
                return False
        elif isinstance(item, ast.BinOp):
            stack += [item.left, item.right]
        elif isinstance(item, ast.JoinedStr):
            stack += item.values
        elif isinstance(item, ast.FormattedValue):
            stack.append(item.value)
        elif isinstance(item, ast.Tuple | ast.List):
            stack += item.elts
        elif not isinstance(item, ast.Constant):
            return False
    return True


def _built_string(node: ast.expr, constants: set[str]) -> bool:
    if isinstance(node, ast.JoinedStr) or (
        isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add | ast.Mod)
    ):
        return not _is_constant(node, constants)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr != "format" or not isinstance(node.func.value, ast.Constant):
            return False
        values = [*node.args, *(k.value for k in node.keywords)]
        return not all(_is_constant(v, constants) for v in values)
    return False


def _names(tree: ast.AST) -> tuple[set[str], set[str]]:
    """Return (names only ever bound to constants, names that hold SQL built from values).

    Scopes are ignored: one unknown binding anywhere stops a name counting as constant.
    """
    values: defaultdict[str, list[ast.expr]] = defaultdict(list)
    assigned: set[int] = set()
    unknown: set[str] = set()
    nodes = list(ast.walk(tree))
    for node in nodes:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign | ast.AugAssign) and node.value is not None:
            targets = [node.target]
        else:
            continue
        for target in targets:
            if isinstance(target, ast.Name):
                values[target.id].append(node.value)
                assigned.add(id(target))
    for node in nodes:
        if isinstance(node, ast.arg):
            unknown.add(node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            if id(node) not in assigned:  # loop, with, unpacking and the like
                unknown.add(node.id)
        elif isinstance(node, ast.alias):
            unknown.add(node.asname or node.name)
        elif isinstance(
            node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar | ast.FunctionDef | ast.ClassDef
        ):
            if node.name:
                unknown.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            unknown.add(node.rest)

    constants: set[str] = set()
    for _ in range(3):  # enough for constants built from other constants
        constants = {
            name
            for name, bound in values.items()
            if name not in unknown and all(_is_constant(v, constants | {name}) for v in bound)
        }

    sql: set[str] = set()
    for name, bound in values.items():
        if name in constants:
            continue
        text = " ".join(
            part.value
            for v in bound
            for part in ast.walk(v)
            if isinstance(part, ast.Constant) and isinstance(part.value, str)
        )
        appended = len(bound) > 1 and any(not _is_constant(v, constants) for v in bound)
        if (appended or any(_built_string(v, constants) for v in bound)) and _SQL_TEXT.search(text):
            sql.add(name)
    return constants, sql


def _unverified_jwt(call: ast.Call) -> bool:
    options = _keyword(call, "options")
    if isinstance(options, ast.Dict):
        for key, value in zip(options.keys, options.values, strict=True):
            if isinstance(key, ast.Constant) and key.value == "verify_signature":
                return _is(value, False)
    return _is(_keyword(call, "verify"), False)


def _check(
    call: ast.Call, name: str, flask: bool, constants: set[str], sql: set[str]
) -> list[SastRule]:
    found: list[SastRule] = []
    first = call.args[0] if call.args else None
    last = name.rsplit(".", 1)[-1]
    dynamic = first is not None and not _is_constant(first, constants)
    if name in {"eval", "exec"} and dynamic:
        found.append(EVAL if name == "eval" else EXEC)
    if name.startswith("subprocess.") and _is(_keyword(call, "shell"), True):
        found.append(SHELL)
    if name in {"os.system", "os.popen"} and dynamic:
        found.append(COMMAND)
    if name in {"marshal.load", "marshal.loads"}:
        found.append(MARSHAL)
    if name == "jwt.decode" and _unverified_jwt(call):
        found.append(JWT)
    if last in {"execute", "executemany"} and (
        (isinstance(first, ast.Name) and first.id in sql)
        or (first is not None and _built_string(first, constants))
    ):
        found.append(SQL)
    if name in {"pickle.load", "pickle.loads"}:
        found.append(PICKLE)
    if name == "yaml.load":
        loader = _keyword(call, "Loader") or (call.args[1] if len(call.args) > 1 else None)
        if loader is None or "Safe" not in ast.dump(loader):
            found.append(YAML)
    if _is(_keyword(call, "verify"), False) and name.startswith(("requests.", "httpx.")):
        found.append(TLS)
    if flask and last == "run" and _is(_keyword(call, "debug"), True):
        found.append(DEBUG)
    if name in {"hashlib.md5", "hashlib.sha1"} and not _is(
        _keyword(call, "usedforsecurity"), False
    ):
        found.append(WEAK_HASH)
    return found


def find_python(source: str) -> list[tuple[SastRule, int]]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []
    aliases: dict[str, str] = {}
    calls: list[ast.Call] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            aliases.update({a.asname: a.name for a in node.names if a.asname})
        elif isinstance(node, ast.ImportFrom) and node.module:
            aliases.update({a.asname or a.name: f"{node.module}.{a.name}" for a in node.names})
        elif isinstance(node, ast.Call):
            calls.append(node)
    flask = any(value.startswith("flask") for value in aliases.values()) or "import flask" in source
    constants, sql = _names(tree)
    hits = [
        (rule, call.lineno)
        for call in calls
        for rule in _check(call, _dotted(call.func, aliases), flask, constants, sql)
    ]
    return sorted(hits, key=lambda hit: (hit[1], hit[0].rule_id))
