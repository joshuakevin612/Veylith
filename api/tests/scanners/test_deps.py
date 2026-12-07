import json
from pathlib import Path

import httpx
import pytest

from app.scanners.deps import DepsScanner
from app.scanners.deps.osv import cvss3_score, fixed_version, lookup, severity_of
from app.scanners.deps.parsers import (
    Package,
    parse_go_mod,
    parse_package_lock,
    parse_pnpm_lock,
    parse_poetry_lock,
    parse_requirements,
    parse_uv_lock,
    parse_yarn_lock,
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


def names(text: str, parser) -> list[tuple[str, str, int | None]]:
    return [(p.ecosystem, p.name, p.version) for p, _ in parser(text)]


YARN_CLASSIC = """# yarn lockfile v1


"@babel/code-frame@^7.0.0", "@babel/code-frame@^7.10.4":
  version "7.12.13"
  resolved "https://registry.yarnpkg.com/x"
  dependencies:
    version "^1.0.0"

left-pad@^1.3.0:
  version "1.3.0"

alias@npm:other@^2.0.0:
  version "2.1.0"

local-lib@file:../local-lib:
  version "0.0.0"

git-lib@github:user/repo:
  version "0.1.0"
"""


def test_yarn_classic() -> None:
    assert names(YARN_CLASSIC, parse_yarn_lock) == [
        ("npm", "@babel/code-frame", "7.12.13"),
        ("npm", "left-pad", "1.3.0"),
        ("npm", "other", "2.1.0"),
    ]
    found = list(parse_yarn_lock(YARN_CLASSIC))
    assert found[1][1] == 10  # the left-pad header line


YARN_BERRY = """__metadata:
  version: 6
  cacheKey: 8

"@babel/code-frame@npm:^7.0.0, @babel/code-frame@npm:^7.10.4":
  version: 7.12.13
  resolution: "@babel/code-frame@npm:7.12.13"
  linkType: hard

"alias@npm:@scope/other@^2.0.0":
  version: 2.1.0
  resolution: "@scope/other@npm:2.1.0"
  linkType: hard

"my-app@workspace:.":
  version: 0.0.0-use.local
  resolution: "my-app@workspace:."
  linkType: soft

"local-lib@file:../local-lib::locator=my-app%40workspace%3A.":
  version: 0.0.0
  linkType: soft

"patched@patch:patched@npm%3A1.0.0#~/.yarn/patch.patch":
  version: 1.0.0
  linkType: hard

"git-lib@https://example.com/git-lib.tgz":
  version: 0.1.0
  linkType: hard
"""


def test_yarn_berry_skips_local_and_patched_entries() -> None:
    assert names(YARN_BERRY, parse_yarn_lock) == [
        ("npm", "@babel/code-frame", "7.12.13"),
        ("npm", "@scope/other", "2.1.0"),
    ]
    assert list(parse_yarn_lock(YARN_BERRY))[0][1] == 5


PNPM_V5 = """lockfileVersion: 5.4

packages:

  /left-pad/1.3.0:
    resolution: {integrity: sha512-x}
    dev: false

  /@babel/code-frame/7.12.13:
    dev: false

  /react-dom/18.2.0_react@18.2.0:
    dev: false

  github.com/user/repo/abc123:
    dev: false

  file:../local:
    dev: false
"""

PNPM_V6 = """lockfileVersion: '6.0'

packages:

  /react-dom@18.2.0(react@18.2.0):
    dev: false

  /@types/react@18.2.0:
    dev: false

  /left_pad@1.3.0:
    dev: false
"""

PNPM_V9 = """lockfileVersion: '9.0'

importers:

  .:
    dependencies:
      react:
        specifier: ^18
        version: 18.2.0(react-x@1.0.0)

packages:

  'react-dom@18.2.0':
    resolution: {integrity: sha512-x}

  'react-dom@18.2.0(react@18.2.0)':
    resolution: {integrity: sha512-x}

  '@babel/code-frame@7.12.13':
    resolution: {integrity: sha512-x}

  'local@file:../local':
    resolution: {directory: ../local, type: directory}

snapshots:

  'react-dom@18.2.0(react@18.2.0)': {}
"""


def test_pnpm_v5_keys() -> None:
    assert names(PNPM_V5, parse_pnpm_lock) == [
        ("npm", "left-pad", "1.3.0"),
        ("npm", "@babel/code-frame", "7.12.13"),
        ("npm", "react-dom", "18.2.0"),
    ]


def test_pnpm_v6_and_v9_keys_strip_peer_suffixes() -> None:
    assert names(PNPM_V6, parse_pnpm_lock) == [
        ("npm", "react-dom", "18.2.0"),
        ("npm", "@types/react", "18.2.0"),
        ("npm", "left_pad", "1.3.0"),
    ]
    found = [(p.name, p.version, line) for p, line in parse_pnpm_lock(PNPM_V9)]
    assert found == [
        ("react-dom", "18.2.0", 13),
        ("react-dom", "18.2.0", 16),
        ("@babel/code-frame", "7.12.13", 19),
    ]


UV_LOCK = """version = 1

[[package]]
name = "Requests_Toolbelt"
version = "1.0.0"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "my-project"
version = "0.1.0"
source = { editable = "." }

[[package]]
name = "local-pkg"
version = "0.2.0"
source = { path = "../local-pkg" }

[[package]]
name = "git-pkg"
version = "0.3.0"
source = { git = "https://example.com/git-pkg" }

[[package]]
name = "virtual-root"
source = { virtual = "." }
"""


def test_uv_lock_registry_packages_only() -> None:
    found = list(parse_uv_lock(UV_LOCK))
    assert [(p.ecosystem, p.name, p.version) for p, _ in found] == [
        ("PyPI", "requests-toolbelt", "1.0.0")
    ]
    assert found[0][1] == 4


GO_MOD = """module example.com/app

go 1.21

require github.com/single/one v1.2.3

require (
\tgithub.com/block/two v2.0.0+incompatible
\tgithub.com/block/three v0.0.0-20210101000000-abcdef123456 // indirect
\tgithub.com/local/four v1.0.0
\tgithub.com/versioned/five v1.0.0
\tgithub.com/unversioned/six v1.0.0
)

replace github.com/local/four => ../four

replace github.com/versioned/five v1.0.0 => github.com/fork/five v1.0.1

replace (
\tgithub.com/unversioned/six => github.com/fork/six v3.0.0
)
"""


def test_go_mod_requires_and_replaces() -> None:
    assert names(GO_MOD, parse_go_mod) == [
        ("Go", "github.com/single/one", "1.2.3"),
        ("Go", "github.com/block/two", "2.0.0+incompatible"),
        ("Go", "github.com/block/three", "0.0.0-20210101000000-abcdef123456"),
        ("Go", "github.com/fork/five", "1.0.1"),
        ("Go", "github.com/fork/six", "3.0.0"),
    ]


def test_go_fixed_version_uses_osv_style_versions() -> None:
    vuln = {
        "affected": [
            {
                "package": {"name": "github.com/block/two"},
                "ranges": [{"type": "SEMVER", "events": [{"introduced": "0"}, {"fixed": "2.0.1"}]}],
            }
        ]
    }
    package = Package("Go", "github.com/block/two", "2.0.0+incompatible")
    assert fixed_version(vuln, package) == "2.0.1"
    # A pre-release is older than its release, so the release is the fix.
    assert (
        fixed_version(
            {
                "affected": [
                    {"package": {"name": "m"}, "ranges": [{"events": [{"fixed": "1.2.4"}]}]}
                ]
            },
            Package("Go", "m", "1.2.4-0.20210101-abc"),
        )
        == "1.2.4"
    )
    assert fixed_version(vuln, Package("Go", "github.com/block/two", "2.0.1+incompatible")) is None


def test_yarn_lock_and_go_mod_are_collected(tmp_path: Path) -> None:
    (tmp_path / "yarn.lock").write_text(YARN_CLASSIC, encoding="utf-8")
    (tmp_path / "go.mod").write_text(GO_MOD, encoding="utf-8")
    (tmp_path / "uv.lock").write_text(UV_LOCK, encoding="utf-8")
    from app.scanners.deps.parsers import collect_packages

    ecosystems = {(d.file_path, d.package.ecosystem) for d in collect_packages(tmp_path)}
    assert ecosystems == {("yarn.lock", "npm"), ("go.mod", "Go"), ("uv.lock", "PyPI")}


def test_go_pseudo_versions_get_a_fix() -> None:
    from app.scanners.deps.osv import fixed_version
    from app.scanners.deps.parsers import Package

    old, new = "0.0.0-20200622213623-75b288015ac9", "0.0.0-20220314234659-1baeb1ce4c0b"
    package = Package("Go", "golang.org/x/crypto", old)
    ranges = [{"type": "SEMVER", "events": [{"fixed": new}]}]
    vuln = {"affected": [{"package": {"name": package.name}, "ranges": ranges}]}
    assert fixed_version(vuln, package) == new
