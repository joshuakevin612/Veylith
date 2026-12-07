from pathlib import Path

import pytest

from app.scanners.base import Finding
from app.scanners.sast import SastScanner
from tests.fixtures import build_vulnerable_app as demo
from tests.fixtures.sast_samples import SAMPLES


def scan(tmp_path: Path, name: str, content: str) -> list[Finding]:
    (tmp_path / name).write_text(content, encoding="utf-8")
    return SastScanner().scan(tmp_path)


@pytest.mark.parametrize(
    ("rule_id", "code"),
    [
        ("py-eval", "eval(input())"),
        ("py-exec", "exec(code)"),
        ("py-subprocess-shell", "from subprocess import run as r\nr(cmd, shell=True)"),
        ("py-sql-injection", 'cur.execute(f"SELECT * FROM t WHERE id={x}")'),
        ("py-sql-injection", 'cur.execute("SELECT %s" % x)'),
        ("py-pickle", "import pickle\npickle.loads(b)"),
        ("py-yaml-load", "import yaml\nyaml.load(s)"),
        ("py-tls-verify-disabled", "import requests\nrequests.get(u, verify=False)"),
        ("py-flask-debug", "from flask import Flask\nFlask(__name__).run(debug=True)"),
        ("py-weak-hash", "import hashlib\nhashlib.md5(b)"),
    ],
)
def test_python_positive(tmp_path: Path, rule_id: str, code: str) -> None:
    assert [f.rule_id for f in scan(tmp_path, "a.py", code)] == [rule_id]


@pytest.mark.parametrize(
    "code",
    [
        'eval("1 + 1")',
        "model.eval()",
        "import subprocess\nsubprocess.run(['ls'])",
        'cur.execute("SELECT * FROM t WHERE id=%s", (x,))',
        "import yaml\nyaml.load(s, Loader=yaml.SafeLoader)",
        "import hashlib\nhashlib.sha256(b)",
        "app.run(debug=True)",
        "def broken(:",
    ],
)
def test_python_negative(tmp_path: Path, code: str) -> None:
    assert scan(tmp_path, "a.py", code) == []


@pytest.mark.parametrize(
    ("rule_id", "code"),
    [
        ("js-inner-html", "el.innerHTML = value;"),
        ("js-dangerously-set-inner-html", "<div dangerouslySetInnerHTML={{ __html: x }} />"),
        ("js-eval", "eval(userInput)"),
        ("js-document-write", "document.write(x)"),
        ("js-command-injection", "require('child_process'); exec(`ping ${host}`)"),
        ("js-command-injection", "require('child_process'); exec('ping ' + host)"),
        ("js-sql-injection", "db.query(`SELECT * FROM t WHERE id = ${id}`)"),
    ],
)
def test_javascript_positive(tmp_path: Path, rule_id: str, code: str) -> None:
    assert [f.rule_id for f in scan(tmp_path, "a.ts", code)] == [rule_id]


@pytest.mark.parametrize(
    "code",
    [
        "el.innerHTML = '';",
        "if (el.innerHTML == x) {}",
        "// eval(userInput)",
        "redis.eval(script)",
        "pattern.exec('a' + b)",
        "log(`Hello ${name}`)",
    ],
)
def test_javascript_negative(tmp_path: Path, code: str) -> None:
    assert scan(tmp_path, "a.js", code) == []


def test_snippets_never_contain_secrets(tmp_path: Path) -> None:
    code = f'eval(login("{demo.GITHUB_TOKEN}", password="{demo.DB_PASSWORD}"))'
    [finding] = scan(tmp_path, "a.py", code)
    assert demo.GITHUB_TOKEN not in finding.snippet
    assert demo.DB_PASSWORD not in finding.snippet


@pytest.mark.parametrize(("name", "code", "rule_id"), SAMPLES)
def test_labelled_samples(tmp_path: Path, name: str, code: str, rule_id: str | None) -> None:
    assert [f.rule_id for f in scan(tmp_path, name, code)] == ([rule_id] if rule_id else [])


@pytest.mark.parametrize(
    ("path", "confidence"),
    [
        ("app.py", "medium"),
        ("tests/app.py", "low"),
        ("test_app.py", "low"),
        ("latest/a.py", "medium"),
    ],
)
def test_confidence_is_low_in_test_files(tmp_path: Path, path: str, confidence: str) -> None:
    (tmp_path / path).parent.mkdir(exist_ok=True)
    [finding] = scan(tmp_path, path, "eval(x)")
    assert finding.confidence == confidence
