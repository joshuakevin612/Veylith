"""Secrets scanner: known credential formats, suspicious assignments, high entropy.

A raw secret never leaves this module. Snippets are built from the variable name
and a redacted value, never from the original line, so nothing else on the line
can leak either. Names that look like they carry a secret are masked too.
"""

import logging
import math
import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from app.scanners.base import Confidence, Finding, ScannerName, Severity, make_fingerprint
from app.scanners.files import LINE_BREAK, TextFile, iter_text_files

logger = logging.getLogger(__name__)

# Beyond this length only the rules with a bounded running time are applied.
LONG_LINE = 5000
# Bounds the work (and the noise) a single crafted line can cause.
MAX_HITS_PER_LINE = 50
MIN_ENTROPY = 4.0
MASK = "********"

_ROTATE = "Revoke and rotate this credential, remove it from the code and git history, "
_USE_ENV = "then load it from an environment variable or a secret manager."
REMEDIATION = _ROTATE + _USE_ENV


@dataclass(frozen=True)
class Rule:
    rule_id: str
    severity: Severity
    title: str
    pattern: re.Pattern[str]  # the "secret" group is the sensitive part
    # How many leading/trailing characters are safe to show (public prefixes only).
    keep_start: int = 0
    keep_end: int = 0
    accept: Callable[[re.Match[str]], bool] | None = None
    env_files_only: bool = False
    long_lines: bool = True
    needs_key_body: bool = False
    remediation: str = REMEDIATION
    confidence: Confidence = "medium"


def shannon_entropy(value: str) -> float:
    if not value:
        return 0.0
    total = len(value)
    return -sum(n / total * math.log2(n / total) for n in Counter(value).values())


def redact(value: str, keep_start: int = 0, keep_end: int = 0) -> str:
    # Never reveal more than half of a value.
    if keep_start + keep_end > len(value) // 2:
        return MASK
    end = value[-keep_end:] if keep_end else ""
    return f"{value[:keep_start]}…{end}" if keep_start or keep_end else MASK


_TOKEN_SHAPE = re.compile(
    r"(?:AKIA|ASIA)[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20}|github_pat_|xox[abeprs]-"
    r"|[sr]k_(?:live|test)_|AIza[0-9A-Za-z_-]{20}"
)
_LONG_RUN = re.compile(r"[A-Za-z0-9+/=]{16,}")


def _safe_name(name: str) -> str:
    """Mask a variable or key name that may itself be, or contain, a secret."""
    if _TOKEN_SHAPE.search(name):
        return MASK
    if any(sum(c.isdigit() for c in run) >= 3 for run in _LONG_RUN.findall(name)):
        return MASK
    mixed = any(c.isupper() for c in name) and any(c.islower() for c in name)
    digits = sum(c.isdigit() for c in name)
    if len(name) >= 20 and mixed and digits >= 4 and shannon_entropy(name) >= 3.8:
        return MASK
    return name


_PLACEHOLDER = re.compile(
    r"change.?me|example|placeholder|your[_-]|dummy|redacted|replace|xxxx|\*{3}|\.{3}|…"
    r"|^<.*>$|\$\{|\{\{|\{[a-z_][\w.]*\}|^\$|%\(|%s|process\.env|os\.environ",
    re.IGNORECASE,
)


def _is_placeholder(value: str) -> bool:
    return bool(_PLACEHOLDER.search(value)) or len(set(value)) < 4


def _not_documentation_example(match: re.Match[str]) -> bool:
    # Vendors publish sample credentials marked this way, e.g. in the AWS docs.
    return "EXAMPLE" not in match["secret"].upper()


# Names such as "password_field" or "token_url" describe a secret, they do not hold one.
_DESCRIPTIVE_NAME = re.compile(
    r"(?:url|uri|path|file|dir|name|field|label|header|param|prefix|regex|pattern"
    r"|type|endpoint|expir\w*|length|policy|hint|message|error|arn|method|required)s?$",
    re.IGNORECASE,
)
_OTHER_WORDS = re.compile(r"tokeni[sz]|secretar", re.IGNORECASE)
_CONSTANT_NAME = re.compile(r"[A-Z]+(?:_[A-Z]+)+")


def _bare(text: str) -> str:
    return re.sub(r"[_.-]", "", text.lower())


def _real_password(match: re.Match[str]) -> bool:
    name, value = match["name"], match["secret"]
    if _DESCRIPTIVE_NAME.search(name) or _OTHER_WORDS.search(name) or _is_placeholder(value):
        return False
    if value.startswith(("http://", "https://", "/", "./")) or _CONSTANT_NAME.fullmatch(value):
        return False
    return _bare(value) != _bare(name)


_LOCAL_HOSTS = {
    "0.0.0.0",  # noqa: S104
    "127.0.0.1",
    "db",
    "host",
    "host.docker.internal",
    "hostname",
    "localhost",
}
_DEFAULT_PASSWORDS = {"guest", "mysql", "password", "postgres", "redis", "root", "tiger"}


def _real_connection_string(match: re.Match[str]) -> bool:
    value = match["secret"]
    if match["host"].lower() in _LOCAL_HOSTS or _is_placeholder(value):
        return False
    return value.lower() not in _DEFAULT_PASSWORDS and value != match["user"]


def _high_entropy(match: re.Match[str]) -> bool:
    name, value = match["name"], match["secret"]
    if re.search(r"hash|integrity|checksum|digest|sha\d*|alphabet|charset", name, re.IGNORECASE):
        return False
    if not (re.search(r"[a-z]", value) and re.search(r"[A-Z]", value) and re.search(r"\d", value)):
        return False
    return not _is_placeholder(value) and shannon_entropy(value) >= MIN_ENTROPY


def _token(rule_id: str, severity: Severity, title: str, regex: str, keep_start: int) -> Rule:
    pattern = re.compile(rf"(?<![A-Za-z0-9_-])(?P<secret>{regex})(?![A-Za-z0-9_-])")
    return Rule(
        rule_id,
        severity,
        title,
        pattern,
        keep_start=keep_start,
        keep_end=4,
        accept=_not_documentation_example,
        confidence="high",
    )


# A regex of variable names, not a credential.
_SECRET_WORD = r"(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?key|private[_-]?key|token)"  # noqa: S105

# Order matters: the first rule to claim a piece of text wins.
RULES: list[Rule] = [
    Rule(
        "private-key",
        "critical",
        "Private key committed to the repository",
        re.compile(r"(?P<secret>-----BEGIN (?:[A-Z]+ )*PRIVATE KEY(?: BLOCK)?-----)"),
        needs_key_body=True,
        confidence="high",
    ),
    _token("aws-access-key-id", "critical", "AWS access key ID", r"(?:AKIA|ASIA)[0-9A-Z]{16}", 4),
    Rule(
        "aws-secret-access-key",
        "critical",
        "AWS secret access key",
        re.compile(
            r"(?P<name>aws_?secret_?(?:access_?)?key)[\"']?\s{0,10}[:=]\s{0,10}[\"']?"
            r"(?P<secret>[A-Za-z0-9/+]{40})(?![A-Za-z0-9/+])",
            re.IGNORECASE,
        ),
        confidence="high",
        accept=_not_documentation_example,
    ),
    _token("github-token", "critical", "GitHub token", r"gh[pousr]_[A-Za-z0-9]{36,255}", 6),
    _token(
        "github-fine-grained-token",
        "critical",
        "GitHub fine-grained token",
        r"github_pat_[A-Za-z0-9_]{60,255}",
        11,
    ),
    _token("slack-token", "high", "Slack token", r"xox[abeprs]-[A-Za-z0-9-]{10,250}", 5),
    Rule(
        "slack-webhook",
        "high",
        "Slack incoming webhook URL",
        re.compile(
            r"(?P<secret>https://hooks\.slack\.com/services/"
            r"T[A-Z0-9]{6,20}/B[A-Z0-9]{6,20}/[A-Za-z0-9]{20,40})"
        ),
        keep_start=34,
        confidence="high",
        accept=_not_documentation_example,
    ),
    _token(
        "stripe-live-key",
        "critical",
        "Stripe live secret key",
        r"[sr]k_live_[A-Za-z0-9]{20,247}",
        8,
    ),
    _token(
        "stripe-test-key", "low", "Stripe test secret key", r"[sr]k_test_[A-Za-z0-9]{20,247}", 8
    ),
    _token("google-api-key", "high", "Google API key", r"AIza[0-9A-Za-z_-]{35}", 4),
    Rule(
        "connection-string-password",
        "high",
        "Password inside a connection string",
        re.compile(
            r"(?P<name>postgres(?:ql)?(?:\+\w{1,20})?|mysql(?:\+\w{1,20})?|mongodb(?:\+srv)?"
            r"|rediss?|amqps?)://(?P<user>[^\s:/@\"']{0,100}):(?P<secret>[^\s/@\"']{3,200})"
            r"@(?P<host>[^\s:/?\"']{1,255})"
        ),
        accept=_real_connection_string,
    ),
    Rule(
        "hardcoded-password",
        "medium",
        "Hard-coded password or secret",
        # The lookbehind starts a match only at the beginning of a name, which keeps
        # the running time linear on long runs of name-like characters.
        re.compile(
            rf"(?<![\w.-])(?P<name>[\w.-]{{0,60}}{_SECRET_WORD}[\w-]{{0,60}})[\"']?"
            r"\s{0,10}(?::=|=>|[:=])\s{0,10}(?P<quote>[\"'`])"
            r"(?P<secret>(?:(?!(?P=quote))\S){8,200})(?P=quote)",
            re.IGNORECASE,
        ),
        accept=_real_password,
        long_lines=False,
    ),
    Rule(
        "env-file-secret",
        "medium",
        "Secret committed in an environment file",
        re.compile(
            rf"^\s{{0,10}}(?:export\s{{1,10}})?(?P<name>[\w.-]{{0,60}}{_SECRET_WORD}[\w.-]{{0,60}})"
            r"\s{0,10}=\s{0,10}(?P<secret>[^\s\"'#]{8,500})",
            re.IGNORECASE,
        ),
        accept=_real_password,
        env_files_only=True,
        long_lines=False,
    ),
    Rule(
        "high-entropy-string",
        "low",
        "Random-looking string that may be a secret",
        re.compile(
            r"(?<![\w.-])(?P<name>[A-Za-z_][\w.-]{0,60})[\"']?\s{0,10}(?::=|=>|[:=])\s{0,10}"
            r"(?P<quote>[\"'`])(?P<secret>[A-Za-z0-9+/_=-]{24,200})(?P=quote)"
        ),
        accept=_high_entropy,
        long_lines=False,
        remediation="If this is a credential: " + REMEDIATION,
        confidence="low",
    ),
]


_KEY_BODY = re.compile(r"[A-Za-z0-9+/]{32,}")


def _has_key_body(line: str, end: int, next_lines: list[str]) -> bool:
    """True if key material follows a private key header, not just the header text."""
    window = "\n".join([line[end : end + 1000], *(text[:200] for text in next_lines)])
    return any(
        any(c.isupper() for c in run) and any(c.islower() for c in run)
        for run in _KEY_BODY.findall(window)
    )


def _is_env_file(name: str) -> bool:
    lower = name.lower()
    return lower in {".env", ".envrc"} or lower.startswith(".env.") or lower.endswith(".env")


def _scan_line(line: str, next_lines: list[str], env_file: bool) -> Iterator[tuple[Rule, str]]:
    claimed: list[tuple[int, int]] = []
    hits: list[tuple[Rule, re.Match[str]]] = []
    for rule in RULES:
        if rule.env_files_only and not env_file:
            continue
        if not rule.long_lines and len(line) > LONG_LINE:
            continue
        for match in rule.pattern.finditer(line):
            if len(hits) >= MAX_HITS_PER_LINE:
                break
            start, end = match.span("secret")
            if any(start < c_end and c_start < end for c_start, c_end in claimed):
                continue
            if rule.accept and not rule.accept(match):
                continue
            if rule.needs_key_body and not _has_key_body(line, end, next_lines):
                continue
            claimed.append((start, end))
            hits.append((rule, match))

    for rule, match in hits:
        shown = redact(match["secret"], rule.keep_start, rule.keep_end)
        if rule.rule_id == "private-key":
            shown = match["secret"]  # the header line is not itself sensitive
        name = match.groupdict().get("name")
        if name:
            # Another secret found on this line can also be used as a key name.
            for other_rule, other in hits:
                if other is not match and other_rule.rule_id != "private-key":
                    name = name.replace(other["secret"], MASK)
            name = _safe_name(name)
        yield rule, f"{name}: {shown}" if name else shown


_QUOTED_BLOB = re.compile(r"""(["'`])[^"'`\s]{8,}\1""")


def redact_line(line: str, limit: int = 200) -> str:
    """Make a source line safe to store: used by scanners that quote code."""
    line = line.strip()[:LONG_LINE]
    claimed: list[tuple[int, int, str]] = []
    for rule in RULES:
        for match in rule.pattern.finditer(line):
            start, end = match.span("secret")
            if not any(start < e and s < end for s, e, _ in claimed):
                claimed.append((start, end, MASK))
    for start, end, mask in sorted(claimed, reverse=True):
        line = line[:start] + mask + line[end:]
    # Mask other unbroken string literals too, in case one is an unrecognised secret.
    return _QUOTED_BLOB.sub(lambda m: m[1] + MASK + m[1], line)[:limit]


class SecretsScanner:
    name: ScannerName = "secrets"

    def scan(self, repo_dir: Path) -> list[Finding]:
        findings: list[Finding] = []
        for file in iter_text_files(repo_dir):
            try:
                findings.extend(list(self._scan_file(file)))
            except Exception:
                # One bad file must not hide the rest. The exception is not logged
                # because its message could contain file content.
                logger.warning("secrets scanner skipped a file: %r", file.path)
        return findings

    def _scan_file(self, file: TextFile) -> Iterator[Finding]:
        env_file = _is_env_file(file.name)
        lines = LINE_BREAK.split(file.text)
        seen: Counter[tuple[str, str]] = Counter()
        for index, line in enumerate(lines):
            next_lines = lines[index + 1 : index + 7]
            for rule, snippet in _scan_line(line, next_lines, env_file):
                # Redacted snippets often match, so number the repeats within a file
                # to give each one its own fingerprint.
                seen[rule.rule_id, snippet] += 1
                repeat = seen[rule.rule_id, snippet]
                identity = snippet if repeat == 1 else f"{snippet} #{repeat}"
                yield Finding(
                    scanner=self.name,
                    rule_id=rule.rule_id,
                    severity=rule.severity,
                    title=rule.title,
                    file_path=file.path,
                    line=index + 1,
                    snippet=snippet,
                    remediation=rule.remediation,
                    confidence=rule.confidence,
                    fingerprint=make_fingerprint(self.name, rule.rule_id, file.path, identity),
                )
