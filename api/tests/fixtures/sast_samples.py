"""Labelled SAST examples: (file name, code, rule expected, or None when the code is safe).

Only ever read as text by the scanner.
"""

SAMPLES: list[tuple[str, str, str | None]] = [
    # Safe
    ("a.py", 'CODE = "1 + 1"\neval(CODE)', None),
    ("a.py", 'TABLE = "users"\ncur.execute(f"SELECT * FROM {TABLE}")', None),
    ("a.py", 'BASE = "SELECT * FROM t"\nq = BASE + " ORDER BY id"\ncur.execute(q)', None),
    ("a.py", 'import os\nos.system("clear")', None),
    ("a.py", 'import jwt\njwt.decode(token, key, algorithms=["HS256"])', None),
    ("a.js", "/*\n  eval(userInput)\n*/", None),
    ("a.js", "const x = 1; /* document.write(x) */", None),
    ("a.js", 'const q = "SELECT * FROM t WHERE id = ?";', None),
    ("a.js", "const agent = { rejectUnauthorized: true };", None),
    # Unsafe
    ("a.py", 'cmd = "ls"\ntry:\n    pass\nexcept E as cmd:\n    eval(cmd)', "py-eval"),
    ("a.py", 'q = "1"\nmatch r:\n    case {"q": q}:\n        exec(q)', "py-exec"),
    ("a.js", "const re = /[/*]/g;\neval(userInput);\n/** doc */", "js-eval"),
    ("a.py", 'q = f"SELECT * FROM t WHERE id={x}"\ncur.execute(q)', "py-sql-injection"),
    ("a.py", 'q = "SELECT * FROM t WHERE 1=1"\nq += " AND id=" + x\ncur.execute(q)', "py-sql-injection"),
    ("a.py", "def f(code):\n    eval(code)", "py-eval"),
    ("a.py", "import os\nos.system(cmd)", "py-os-command"),
    ("a.py", "import os\nos.popen('ping ' + host)", "py-os-command"),
    ("a.py", "import marshal\nmarshal.loads(data)", "py-marshal"),
    ("a.py", "import jwt\njwt.decode(t, verify=False)", "py-jwt-unverified"),
    ("a.py", 'import jwt\njwt.decode(t, options={"verify_signature": False})', "py-jwt-unverified"),
    ("a.js", "const s = \"image/*\";\neval(userInput)", "js-eval"),
    ("a.js", 'const q = "SELECT * FROM t WHERE id = " + id;', "js-sql-injection"),
    ("a.js", "const q = \"SELECT * FROM t WHERE n = '\" + name;", "js-sql-injection"),
    ("a.js", "new https.Agent({ rejectUnauthorized: false })", "js-tls-verify-disabled"),
    ("a.js", 'jwt.verify(t, k, { algorithms: ["none"] })', "js-jwt-none"),
]
