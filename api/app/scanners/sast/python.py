import ast
import warnings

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


def _built_string(node: ast.expr) -> bool:
    if isinstance(node, ast.JoinedStr):
        return any(isinstance(part, ast.FormattedValue) for part in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add | ast.Mod):
        return not all(isinstance(side, ast.Constant) for side in (node.left, node.right))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        return node.func.attr == "format" and isinstance(node.func.value, ast.Constant)
    return False


def _check(call: ast.Call, name: str, flask: bool) -> list[SastRule]:
    found: list[SastRule] = []
    first = call.args[0] if call.args else None
    last = name.rsplit(".", 1)[-1]
    if name in {"eval", "exec"} and first is not None and not isinstance(first, ast.Constant):
        found.append(EVAL if name == "eval" else EXEC)
    if name.startswith("subprocess.") and _is(_keyword(call, "shell"), True):
        found.append(SHELL)
    if last in {"execute", "executemany"} and first is not None and _built_string(first):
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
    hits = [
        (rule, call.lineno)
        for call in calls
        for rule in _check(call, _dotted(call.func, aliases), flask)
    ]
    return sorted(hits, key=lambda hit: (hit[1], hit[0].rule_id))
