from pathlib import Path

import pytest

from app.scanners import run_scan
from app.scanners.base import Finding
from app.scanners.secrets import SecretsScanner, redact
from tests.fixtures import build_vulnerable_app as demo

RANDOM = demo.ALPHABET


def scan_text(tmp_path: Path, content: str, name: str = "app.py") -> list[Finding]:
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return SecretsScanner().scan(tmp_path)


def rules(findings: list[Finding]) -> list[str]:
    return [f.rule_id for f in findings]


def test_demo_project_finds_every_planted_secret(tmp_path: Path) -> None:
    findings = run_scan(demo.build(tmp_path))
    assert {(f.file_path, f.line, f.rule_id) for f in findings} == demo.EXPECTED


def test_no_raw_secret_in_any_finding(tmp_path: Path) -> None:
    dumped = "".join(f.model_dump_json() for f in run_scan(demo.build(tmp_path)))
    for secret in demo.RAW_SECRETS:
        assert secret not in dumped


@pytest.mark.parametrize(
    ("rule_id", "line"),
    [
        ("private-key", "-----BEGIN " + "OPENSSH PRIVATE KEY-----"),
        ("aws-access-key-id", "id = " + demo.AWS_KEY_ID),
        ("aws-secret-access-key", "AWS_SECRET_ACCESS_KEY=" + demo.AWS_SECRET),
        ("github-token", "t = '" + demo.GITHUB_TOKEN + "'"),
        ("github-fine-grained-token", "github_" + "pat_" + RANDOM * 2),
        ("slack-token", demo.SLACK_TOKEN),
        (
            "slack-webhook",
            "https://hooks.slack.com/" + "services/T0000AAAA/B0000BBBB/" + RANDOM[:24],
        ),
        ("stripe-live-key", demo.STRIPE_KEY),
        ("stripe-test-key", "sk_" + "test_" + RANDOM[:24]),
        ("google-api-key", demo.GOOGLE_KEY),
        ("connection-string-password", "mongodb+srv://u:" + demo.DB_PASSWORD + "@c.mongo.test/x"),
        ("hardcoded-password", 'password = "' + demo.DB_PASSWORD + '"'),
        ("hardcoded-password", '{"client_secret": "' + demo.DB_PASSWORD + '"}'),
        ("high-entropy-string", 'signing = "' + RANDOM[:32] + '"'),
    ],
)
def test_rule_positive(tmp_path: Path, rule_id: str, line: str) -> None:
    assert rules(scan_text(tmp_path, line + "\n")) == [rule_id]


@pytest.mark.parametrize(
    "line",
    [
        "-----BEGIN " + "PUBLIC KEY-----",
        "id = AKIA_NOT_LONG_ENOUGH",
        "t = 'ghp_" + "short'",
        'password = "changeme123"',
        'password = "your-password-here"',
        'password = "${DB_PASSWORD}"',
        'password = os.environ["DB_PASSWORD"]',
        'password_field = "user_password"',
        'token_url = "https://auth.test/token"',
        'if password == "' + "abc" + '":',
        "postgresql://veylith:veylith@localhost:5432/veylith",
        'url = f"postgresql://{user}:{password}@db.test/app"',
        'name = "this_is_a_long_but_ordinary_identifier"',
        'sha256 = "' + RANDOM[:32] + '"',
    ],
)
def test_rule_negative(tmp_path: Path, line: str) -> None:
    assert scan_text(tmp_path, line + "\n") == []


@pytest.mark.parametrize("name", ["node_modules/x/a.js", "package-lock.json", "app.min.js"])
def test_noise_files_are_skipped(tmp_path: Path, name: str) -> None:
    assert scan_text(tmp_path, demo.GITHUB_TOKEN, name) == []


def test_binary_files_are_skipped(tmp_path: Path) -> None:
    (tmp_path / "blob.bin").write_bytes(b"\0" + demo.GITHUB_TOKEN.encode())
    assert SecretsScanner().scan(tmp_path) == []


def test_symlinks_are_not_followed(tmp_path: Path) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text(demo.GITHUB_TOKEN, encoding="utf-8")
    repo = tmp_path / "repo"
    repo.mkdir()
    try:
        (repo / "link.txt").symlink_to(outside)
    except OSError:
        pytest.skip("this machine cannot create symlinks")
    assert SecretsScanner().scan(repo) == []


def test_two_secrets_on_one_line_are_both_redacted(tmp_path: Path) -> None:
    line = f'keys = ["{demo.GITHUB_TOKEN}", "{demo.STRIPE_KEY}"]'
    findings = scan_text(tmp_path, line)
    assert sorted(rules(findings)) == ["github-token", "stripe-live-key"]
    for finding in findings:
        assert demo.GITHUB_TOKEN not in finding.snippet
        assert demo.STRIPE_KEY not in finding.snippet


def test_secret_used_as_a_key_name_is_scrubbed(tmp_path: Path) -> None:
    line = f'{{"{demo.GITHUB_TOKEN}": "{RANDOM[:32]}"}}'
    for finding in scan_text(tmp_path, line):
        assert demo.GITHUB_TOKEN not in finding.snippet


def test_fingerprint_survives_moving_lines(tmp_path: Path) -> None:
    first = scan_text(tmp_path, f"x = '{demo.GITHUB_TOKEN}'\n")[0]
    second = scan_text(tmp_path, f"\n\nx = '{demo.GITHUB_TOKEN}'\n")[0]
    assert first.fingerprint == second.fingerprint
    assert (first.line, second.line) == (1, 3)


def test_redact_never_shows_more_than_half() -> None:
    assert redact("abcdefgh", 6, 4) == "********"
    assert redact("abcdefghijklmnopqrst", 4, 4) == "abcd…qrst"
