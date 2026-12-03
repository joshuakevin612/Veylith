"""Secrets scanner: known credential formats, suspicious assignments, high entropy.

A raw secret never leaves this module. Snippets are built from the variable name
and a redacted value, never from the original line, so nothing else on the line
can leak either.
"""

import math
import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from app.scanners.base import Finding, ScannerName, Severity, make_fingerprint
from app.scanners.files import TextFile, iter_text_files

# Longer lines are generated data; skipping them also bounds regex running time.
MAX_LINE_LENGTH = 5000
MIN_ENTROPY = 4.0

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
    remediation: str = REMEDIATION


def shannon_entropy(value: str) -> float:
    if not value:
        return 0.0
    total = len(value)
    return -sum(n / total * math.log2(n / total) for n in Counter(value).values())


def redact(value: str, keep_start: int = 0, keep_end: int = 0) -> str:
    # Never reveal more than half of a value.
    if keep_start + keep_end > len(value) // 2:
        return "********"
    end = value[-keep_end:] if keep_end else ""
    return f"{value[:keep_start]}…{end}" if keep_start or keep_end else "********"


_PLACEHOLDER = re.compile(
    r"change.?me|example|placeholder|your[_-]|dummy|redacted|replace|xxxx|\*{3}|\.{3}|…"
    r"|^<.*>$|\$\{|\{\{|\{[a-z_]*\}|^\$|%\(|%s|process\.env|os\.environ",
    re.IGNORECASE,
)


def _is_placeholder(value: str) -> bool:
    return bool(_PLACEHOLDER.search(value)) or len(set(value)) < 4


# Names such as "password_field" or "token_url" describe a secret, they do not hold one.
_DESCRIPTIVE_NAME = re.compile(
    r"(?:url|uri|path|file|dir|name|field|label|header|param|prefix|regex|pattern"
    r"|type|endpoint|expir\w*|length|policy|hint|message|error)s?$",
    re.IGNORECASE,
)


def _real_password(match: re.Match[str]) -> bool:
    name, value = match["name"], match["secret"]
    if _DESCRIPTIVE_NAME.search(name) or _is_placeholder(value):
        return False
    if value.startswith(("http://", "https://", "/", "./")):
        return False
    return value.lower().replace("-", "_") != name.lower().replace("-", "_")


def _real_connection_string(match: re.Match[str]) -> bool:
    if match["host"].lower() in {"localhost", "127.0.0.1", "db", "host"}:
        return False
    return not _is_placeholder(match["secret"]) and match["secret"] != "password"  # noqa: S105


def _high_entropy(match: re.Match[str]) -> bool:
    name, value = match["name"], match["secret"]
    if re.search(r"hash|integrity|checksum|digest|sha\d*|alphabet|charset", name, re.IGNORECASE):
        return False
    if not (re.search(r"[a-z]", value) and re.search(r"[A-Z]", value) and re.search(r"\d", value)):
        return False
    return not _is_placeholder(value) and shannon_entropy(value) >= MIN_ENTROPY


def _token(rule_id: str, severity: Severity, title: str, regex: str, keep_start: int) -> Rule:
    pattern = re.compile(rf"(?<![A-Za-z0-9_-])(?P<secret>{regex})(?![A-Za-z0-9_-])")
    return Rule(rule_id, severity, title, pattern, keep_start=keep_start, keep_end=4)


# A regex of variable names, not a credential.
_SECRET_WORD = r"(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?key|private[_-]?key|token)"  # noqa: S105

# Order matters: the first rule to claim a piece of text wins.
RULES: list[Rule] = [
    Rule(
        "private-key",
        "critical",
        "Private key committed to the repository",
        re.compile(r"(?P<secret>-----BEGIN (?:[A-Z]+ )*PRIVATE KEY(?: BLOCK)?-----)"),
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
            r"|rediss?|amqps?)://[^\s:/@\"']{0,100}:(?P<secret>[^\s/@\"']{3,200})"
            r"@(?P<host>[^\s:/?\"']{1,255})"
        ),
        accept=_real_connection_string,
    ),
    Rule(
        "hardcoded-password",
        "medium",
        "Hard-coded password or secret",
        re.compile(
            rf"(?P<name>[\w.-]{{0,40}}{_SECRET_WORD}[\w-]{{0,40}})[\"']?"
            r"\s{0,10}(?::=|=>|[:=])\s{0,10}(?P<quote>[\"'`])"
            r"(?P<secret>(?:(?!(?P=quote))\S){8,200})(?P=quote)",
            re.IGNORECASE,
        ),
        accept=_real_password,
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
        remediation="If this is a credential: " + REMEDIATION,
    ),
]


def _is_env_file(name: str) -> bool:
    lower = name.lower()
    return lower == ".env" or lower.startswith(".env.") or lower.endswith(".env")


def _scan_line(line: str, env_file: bool) -> Iterator[tuple[Rule, str]]:
    claimed: list[tuple[int, int]] = []
    hits: list[tuple[Rule, re.Match[str]]] = []
    for rule in RULES:
        if rule.env_files_only and not env_file:
            continue
        for match in rule.pattern.finditer(line):
            start, end = match.span("secret")
            if any(start < c_end and c_start < end for c_start, c_end in claimed):
                continue
            if rule.accept and not rule.accept(match):
                continue
            claimed.append((start, end))
            hits.append((rule, match))

    for rule, match in hits:
        shown = redact(match["secret"], rule.keep_start, rule.keep_end)
        if rule.rule_id == "private-key":
            shown = match["secret"]  # the header line is not itself sensitive
        name = match.groupdict().get("name")
        if name:
            # A secret can also be used as a key name, so scrub names too.
            for other_rule, other in hits:
                if other_rule.rule_id != "private-key":
                    name = name.replace(other["secret"], "********")
        yield rule, f"{name}: {shown}" if name else shown


class SecretsScanner:
    name: ScannerName = "secrets"

    def scan(self, repo_dir: Path) -> list[Finding]:
        findings: list[Finding] = []
        for file in iter_text_files(repo_dir):
            findings.extend(self._scan_file(file))
        return findings

    def _scan_file(self, file: TextFile) -> Iterator[Finding]:
        env_file = _is_env_file(file.name)
        for number, line in enumerate(file.text.split("\n"), start=1):
            if len(line) > MAX_LINE_LENGTH:
                continue
            for rule, snippet in _scan_line(line.rstrip("\r"), env_file):
                yield Finding(
                    scanner=self.name,
                    rule_id=rule.rule_id,
                    severity=rule.severity,
                    title=rule.title,
                    file_path=file.path,
                    line=number,
                    snippet=snippet,
                    remediation=rule.remediation,
                    fingerprint=make_fingerprint(self.name, rule.rule_id, file.path, snippet),
                )
