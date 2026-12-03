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


def _load() -> list[JsRule]:
    return [
        JsRule(
            SastRule(item["id"], item["severity"], item["title"], item["remediation"]),
            re.compile(item["pattern"]),
            item.get("requires", ""),
        )
        for item in yaml.safe_load(RULES_FILE.read_text(encoding="utf-8"))
    ]


RULES = _load()


def find_javascript(source: str) -> list[tuple[SastRule, int]]:
    active = [r for r in RULES if r.requires in source]
    hits: list[tuple[SastRule, int]] = []
    for number, line in enumerate(LINE_BREAK.split(source), start=1):
        if len(line) > MAX_LINE_LENGTH or line.lstrip().startswith(("//", "*", "/*")):
            continue
        hits += [(r.rule, number) for r in active if r.pattern.search(line)]
    return hits
