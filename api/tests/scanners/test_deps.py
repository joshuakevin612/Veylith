import json
from pathlib import Path

import httpx
import pytest

from app.scanners.deps import DepsScanner
from app.scanners.deps.osv import cvss3_score, lookup, severity_of
from app.scanners.deps.parsers import (
    Package,
    parse_package_lock,
    parse_poetry_lock,
    parse_requirements,
)


def test_package_lock_v3() -> None:
    data = {"packages": {"": {}, "node_modules/a/node_modules/@s/b": {"version": "1.0.0"}}}
    found = list(parse_package_lock(json.dumps(data, indent=2)))
    assert [p for p, _ in found] == [Package("npm", "@s/b", "1.0.0")]
    assert found[0][1] is not None


def test_package_lock_v1() -> None:
    data = {"dependencies": {"a": {"version": "1", "dependencies": {"b": {"version": "2"}}}}}
    assert {p.name for p, _ in parse_package_lock(json.dumps(data))} == {"a", "b"}


def test_requirements_only_takes_exact_pins() -> None:
    text = "# c\nDjango[bcrypt]==3.2.0 ; python_version>'3'\nflask>=2\n-r other.txt\n"
    assert list(parse_requirements(text)) == [(Package("PyPI", "django", "3.2.0"), 2)]


def test_poetry_lock() -> None:
    text = '[[package]]\nname = "Jinja2"\nversion = "2.0"\n'
    assert list(parse_poetry_lock(text)) == [(Package("PyPI", "jinja2", "2.0"), 2)]


def test_cvss_scores() -> None:
    assert cvss3_score("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H") == 9.8
    assert cvss3_score("CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N") == 6.1
    assert cvss3_score("nonsense") is None
    assert severity_of({"database_specific": {"severity": "MODERATE"}}) == "medium"


def osv_client(status: int = 200) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("querybatch"):
            return httpx.Response(
                status, json={"results": [{"vulns": [{"id": "PYSEC-1"}, {"id": "GHSA-a"}]}]}
            )
        vuln_id = request.url.path.rsplit("/", 1)[1]
        fixed = [{"fixed": "1.5.0"}, {"fixed": "0.9.0"}, {"fixed": "2.0.0"}]
        return httpx.Response(
            200,
            json={
                "id": vuln_id,
                "aliases": ["CVE-1"],
                "database_specific": {"severity": "CRITICAL"},
                "affected": [{"package": {"name": "Pkg"}, "ranges": [{"events": fixed}]}],
            },
        )

    return httpx.Client(transport=httpx.MockTransport(handle))


def test_lookup_merges_aliases_and_picks_the_nearest_fix() -> None:
    package = Package("PyPI", "pkg", "1.0.0")
    [advisory] = lookup([package], osv_client())[package]
    assert (advisory.id, advisory.severity, advisory.fixed) == ("GHSA-a", "critical", "1.5.0")


def test_osv_failure_is_not_reported_as_clean() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        lookup([Package("PyPI", "pkg", "1.0.0")], osv_client(500))


def test_scanner_reports_file_line_and_remediation(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("x==1\nrequests==2.19.0\n", encoding="utf-8")
    (tmp_path / "package-lock.json").write_text("not json", encoding="utf-8")
    [finding] = DepsScanner().scan(tmp_path)
    assert (finding.file_path, finding.line) == ("requirements.txt", 2)
    assert finding.snippet == "requests@2.19.0"
    assert "2.20.0" in finding.remediation
