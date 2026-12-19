"""Shared helpers for the AI (Gemini by default) GitHub automation. Standard library only."""
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

# Default provider: Google Gemini API (free tier) through its OpenAI-compatible endpoint.
# Override with repository *variables* AI_BASE_URL / AI_MODEL (Settings > Secrets and variables > Actions).
BASE_URL = os.environ.get("AI_BASE_URL") or "https://generativelanguage.googleapis.com/v1beta/openai"
API_URL = BASE_URL.rstrip("/") + "/chat/completions"
# Models are tried in order; if one is unavailable for your account the next is used.
# Set the repository variable AI_MODEL (comma-separated allowed) to override.
MODELS = [m.strip() for m in (os.environ.get("AI_MODEL") or "gemini-3.5-flash,gemini-3.5-flash-lite").split(",") if m.strip()]
MODEL = MODELS[0]  # updated to the model that actually answered
# Strip whitespace/newlines and stray quotes that sneak in when pasting a secret.
API_KEY = os.environ.get("AI_API_KEY", "").strip().strip("\"'").strip()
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


# ------------------------------------------------------------------ AI provider
def ask_ai(messages, max_tokens=8000, temperature=0.1, retries=3):
    """Send a chat completion request, falling back through MODELS, and return the reply text."""
    global MODEL
    if not API_KEY:
        raise SystemExit("AI_API_KEY is empty. Add your Gemini key as a *repository secret* named exactly "
                         "GEMINI_API_KEY (Settings > Secrets and variables > Actions).")
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    errors = []
    for model in MODELS:
        body = json.dumps({
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }).encode()
        for attempt in range(retries):
            try:
                req = urllib.request.Request(API_URL, data=body, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=300) as r:
                    data = json.load(r)
                if isinstance(data, list):
                    data = data[0]
                if "error" in data:
                    raise RuntimeError(data["error"])
                text = data["choices"][0]["message"]["content"] or ""
                MODEL = model
                return text
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace")[:300]
                if e.code == 401:
                    raise RuntimeError(f"The provider rejected the API key (HTTP 401): {detail}")
                errors.append(f"{model}: HTTP {e.code}: {detail}")
                if e.code not in (408, 429, 500, 502, 503, 504):
                    break  # model-specific problem (400/403/404): go to the next model
            except (
                urllib.error.URLError,
                TimeoutError,
                json.JSONDecodeError,
                UnicodeDecodeError,
                KeyError,
                TypeError,
                IndexError,
            ) as e:  # network hiccup, bad payload, ...
                errors.append(f"{model}: {e}")
            time.sleep(15 * (attempt + 1))  # free tiers rate-limit per minute, so back off generously
        log(f"model {model} did not work, trying the next one")
    raise RuntimeError("AI request failed for every model:\n" + "\n".join(errors[-4:]))


def parse_json(text):
    """Pull the first JSON object out of a model reply (tolerates code fences / chatter)."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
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
