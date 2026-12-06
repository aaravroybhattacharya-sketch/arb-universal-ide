"""Shared helpers for the Claude (OpenRouter) GitHub automation. Standard library only."""
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
# Check https://openrouter.ai/models?q=anthropic for current slugs, then set the
# repository variable OPENROUTER_MODEL (Settings > Secrets and variables > Actions > Variables).
MODEL = os.environ.get("OPENROUTER_MODEL") or "anthropic/claude-sonnet-4.5"
# Strip whitespace/newlines and stray quotes that sneak in when pasting a secret.
API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip().strip("\"'").strip()
REPO = os.environ.get("GITHUB_REPOSITORY", "")
GH_TOKEN = os.environ.get("GITHUB_TOKEN", "")
ROOT = pathlib.Path(os.environ.get("GITHUB_WORKSPACE", ".")).resolve()

TEXT_EXT = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".json", ".md", ".txt",
    ".c", ".cpp", ".h", ".hpp", ".cs", ".java", ".iss", ".toml", ".cfg", ".ini",
    ".yml", ".yaml", ".sh", ".bat",
}
SKIP_DIRS = {".git", ".github", "node_modules", "icon", "__pycache__", "dist", "build", ".venv", "venv"}
SKIP_NAMES = {"package-lock.json", "yarn.lock", "LICENSE.md"}
MAX_FILE_CHARS = 150_000


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- OpenRouter
def ask_claude(messages, max_tokens=8000, temperature=0.1, retries=3):
    """Send a chat completion request to OpenRouter and return the reply text."""
    if not API_KEY:
        raise SystemExit("OPENROUTER_API_KEY is empty. Add it as a *repository secret* named exactly "
                         "OPENROUTER_API_KEY (Settings > Secrets and variables > Actions).")
    if not API_KEY.startswith("sk-or-"):
        raise SystemExit(f"OPENROUTER_API_KEY does not look like an OpenRouter key "
                         f"(length {len(API_KEY)}, should start with 'sk-or-'). Re-paste it as the secret value.")
    body = json.dumps({
        "model": MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }).encode()
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": f"https://github.com/{REPO}",
        "X-Title": "ARB Claude automation",
    }
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(OPENROUTER_URL, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=300) as r:
                data = json.load(r)
            if "error" in data:
                raise RuntimeError(data["error"])
            return data["choices"][0]["message"]["content"] or ""
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}"
            if e.code not in (408, 429, 500, 502, 503, 504):
                break
        except Exception as e:  # network hiccup, bad payload, ...
            last = str(e)
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"OpenRouter request failed: {last}")


def parse_json(text):
    """Pull the first JSON object out of a model reply (tolerates code fences / chatter)."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object in model reply")
    return json.loads(text[start:end + 1])


# -------------------------------------------------------------------- GitHub
def gh(method, path, data=None):
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        data=json.dumps(data).encode() if data is not None else None,
        method=method,
        headers={
            "Authorization": f"Bearer {GH_TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def ensure_label(name, color, description=""):
    try:
        gh("POST", f"/repos/{REPO}/labels", {"name": name, "color": color, "description": description})
    except urllib.error.HTTPError as e:
        if e.code != 422:  # 422 = already exists
            raise


# ---------------------------------------------------------------- Repo files
def collect_files(numbered=False):
    """Return [(relative_path, text)] for every readable source file in the checkout."""
    out = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if p.suffix.lower() not in TEXT_EXT or p.name in SKIP_NAMES or p.name.endswith(".min.js"):
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if len(text) > MAX_FILE_CHARS:
            text = text[:MAX_FILE_CHARS] + "\n# ...[file truncated]..."
        if numbered:
            text = "\n".join(f"{i}| {l}" for i, l in enumerate(text.split("\n"), 1))
        out.append((rel.as_posix(), text))
    return out


def render(files):
    return "\n\n".join(f"### FILE: {path}\n{text}" for path, text in files)


def batches(files, budget=180_000):
    """Group files into prompt-sized batches."""
    group, size = [], 0
    for f in files:
        n = len(f[1])
        if group and size + n > budget:
            yield group
            group, size = [], 0
        group.append(f)
        size += n
    if group:
        yield group
