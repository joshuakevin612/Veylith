"""Create the deliberately vulnerable demo project.

Every fake secret is assembled here at runtime, so no pattern-valid token is ever
committed. To try the CLI by hand (from api/):

    uv run python tests/fixtures/build_vulnerable_app.py <empty folder>
    uv run python -m app.scanners <that folder>
"""

import sys
from pathlib import Path

ALPHABET = "Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4zCg7BnQ0r"

GITHUB_TOKEN = "ghp_" + ALPHABET[:36]
AWS_KEY_ID = "AKIA" + "QZ7M" * 4
AWS_SECRET = ALPHABET[:20] + ALPHABET[-20:]
STRIPE_KEY = "sk_" + "live_" + ALPHABET[:24]
SLACK_TOKEN = "xox" + "b-" + "1234567890-" + ALPHABET[:24]
GOOGLE_KEY = "AIza" + ALPHABET[:35]
DB_PASSWORD = "S3cr" + "t-Pa55-w0rd"
KEY_HEADER = "-----BEGIN " + "RSA PRIVATE KEY-----"

FILES: dict[str, str] = {
    "app/config.py": (
        f'GITHUB_TOKEN = "{GITHUB_TOKEN}"\n'
        f'AWS_ACCESS_KEY_ID = "{AWS_KEY_ID}"\n'
        f'aws_secret_access_key = "{AWS_SECRET}"\n'
        f'DATABASE_URL = "postgresql://admin:{DB_PASSWORD}@db.internal.test:5432/app"\n'
    ),
    "web/payments.js": (
        f'const stripe = require("stripe")("{STRIPE_KEY}");\n'
        f'const slack = {{ token: "{SLACK_TOKEN}" }};\n'
        f'const maps = "{GOOGLE_KEY}";\n'
    ),
    ".env": f"ADMIN_PASSWORD={DB_PASSWORD}\n",
    "deploy/id_rsa": f"{KEY_HEADER}\n{ALPHABET}\n",
    "requirements.txt": "requests==2.19.0\n",
    "app/views.py": "def run(request):\n    return eval(request.args['q'])\n",
    "web/render.js": "document.body.innerHTML = location.hash;\n",
}

# (file, line, rule) for every planted secret.
EXPECTED: set[tuple[str, int, str]] = {
    ("app/config.py", 1, "github-token"),
    ("app/config.py", 2, "aws-access-key-id"),
    ("app/config.py", 3, "aws-secret-access-key"),
    ("app/config.py", 4, "connection-string-password"),
    ("web/payments.js", 1, "stripe-live-key"),
    ("web/payments.js", 2, "slack-token"),
    ("web/payments.js", 3, "google-api-key"),
    (".env", 1, "env-file-secret"),
    ("deploy/id_rsa", 1, "private-key"),
    ("requirements.txt", 1, "GHSA-demo"),
    ("app/views.py", 2, "py-eval"),
    ("web/render.js", 1, "js-inner-html"),
}

RAW_SECRETS = [
    GITHUB_TOKEN,
    AWS_KEY_ID,
    AWS_SECRET,
    STRIPE_KEY,
    SLACK_TOKEN,
    GOOGLE_KEY,
    DB_PASSWORD,
]


def build(target: Path) -> Path:
    for relative, content in FILES.items():
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    return target


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python tests/fixtures/build_vulnerable_app.py <folder>")
    print(build(Path(sys.argv[1])))
