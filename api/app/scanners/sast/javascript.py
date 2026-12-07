import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from app.scanners.files import LINE_BREAK
from app.scanners.sast.rule import SastRule

JS_SUFFIXES = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")
MAX_LINE_LENGTH = 2000
RULES_FILE = Path(__file__).parent.parent / "rules" / "javascript.yml"


@dataclass(frozen=True)
class JsRule:
    rule: SastRule
    pattern: re.Pattern[str]
    requires: str  # text that must appear somewhere in the file
    contains: re.Pattern[str] | None  # must also match the pattern's "text" group

    def matches(self, line: str) -> bool:
        if self.contains is None:
            return self.pattern.search(line) is not None
        return any(self.contains.search(m["text"]) for m in self.pattern.finditer(line))


def _load() -> list[JsRule]:
    return [
        JsRule(
            SastRule(item["id"], item["severity"], item["title"], item["remediation"]),
            re.compile(item["pattern"]),
            item.get("requires", ""),
            re.compile(item["contains"]) if "contains" in item else None,
        )
        for item in yaml.safe_load(RULES_FILE.read_text(encoding="utf-8"))
    ]


RULES = _load()


# Strings are matched so that "/*" inside one is not taken for a comment. Every
# closing quote is optional, which keeps the running time linear.
_TOKEN = re.compile(
    r""""(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?|`(?:\\.|[^`\\])*`?|\\.|//[^\r\n]*|/\*"""
    # A regex literal, recognised by what comes before it. Bounded, to stay linear.
    r"|(?:(?<=[(,=:\[!&|?{};])|(?<=[(,=:\[!&|?{};] )|(?<=return ))"
    r"/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\r\n]){0,100}\]|[^/\\\[\r\n]){1,200}/"
)
_NOT_BREAK = re.compile(r"[^\r\n]")


def strip_comments(source: str) -> str:
    """Blank out comments, keeping every line break so line numbers stay the same."""
    parts: list[str] = []
    done = position = 0
    unclosed = False
    while match := _TOKEN.search(source, position):
        start, position = match.span()
        if match[0] == "/*":
            close = -1 if unclosed else source.find("*/", position)
            if close < 0:
                unclosed = True  # not a comment; leave the rest visible
                continue
            position = close + 2
        elif not match[0].startswith("//"):
            continue
        parts += [source[done:start], _NOT_BREAK.sub(" ", source[start:position])]
        done = position
    parts.append(source[done:])
    return "".join(parts)


def find_javascript(source: str) -> list[tuple[SastRule, int]]:
    active = [r for r in RULES if r.requires in source]
    hits: list[tuple[SastRule, int]] = []
    for number, line in enumerate(LINE_BREAK.split(strip_comments(source)), start=1):
        if len(line) > MAX_LINE_LENGTH:
            continue
        found = {r.rule.rule_id: r.rule for r in active if r.matches(line)}  # one per rule
        hits += [(rule, number) for rule in found.values()]
    return hits
