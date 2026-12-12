import json
import os
import re
import sys
import urllib.request


def github_get(path):
    token = os.environ["GITHUB_TOKEN"]
    request = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "github-actions-wiki",
        },
    )
    with urllib.request.urlopen(request) as response:
        return json.loads(response.read().decode("utf-8"))


def release_from_event():
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if not event_path:
        return None

    with open(event_path, "r", encoding="utf-8") as event_file:
        event = json.load(event_file)
    return event.get("release")


def release_markdown(release):
    tag = release["tag_name"]
    name = release.get("name") or tag
    published = release.get("published_at") or "Not published"
    url = release["html_url"]
    body = (release.get("body") or "").strip()

    lines = [
        "# Latest Release",
        "",
        f"## {name}",
        "",
        f"- **Tag:** `{tag}`",
        f"- **Published:** {published}",
        f"- **Release page:** [{name}]({url})",
        "",
    ]

    if body:
        lines.extend(["## Release Notes", "", body, ""])

    assets = release.get("assets") or []
    if assets:
        lines.extend(["## Downloads", ""])
        for asset in assets:
            asset_name = asset["name"]
            asset_url = asset["browser_download_url"]
            size = asset.get("size")
            size_text = f" ({size:,} bytes)" if isinstance(size, int) else ""
            lines.append(f"- [{asset_name}]({asset_url}){size_text}")
        lines.append("")

    lines.extend(
        [
            "---",
            "",
            "_This page is generated automatically by the "
            "[update-wiki workflow](../actions/workflows/update-wiki.yml). "
            "Do not edit it directly._",
        ]
    )
    return "\n".join(lines) + "\n"


def update_readme(path, release):
    with open(path, "r", encoding="utf-8") as readme_file:
        readme = readme_file.read()

    tag = release["tag_name"]
    release_url = release["html_url"]
    installer_url = release_url
    installer_name = "Windows Installer"

    for asset in release.get("assets") or []:
        if asset["name"].lower().endswith(".exe"):
            installer_url = asset["browser_download_url"]
            installer_name = asset["name"]
            break

    lines = [
        (r'^# ARB Universal IDE .*$', f"# ARB Universal IDE {tag}"),
        (
            r'^📦 \*\*Latest Release:\*\* .*',
            f"📦 **Latest Release:** [Download {tag} {installer_name}]({installer_url}) "
            f"• [Release Notes](docs/Latest-Release.md)",
        ),
        (
            r"^## ✨ What's New in .*$",
            f"## ✨ What's New in {tag}",
        ),
    ]

    for pattern, replacement in lines:
        readme, count = re.subn(
            pattern,
            replacement,
            readme,
            count=1,
            flags=re.MULTILINE,
        )
        if count == 0:
            continue

    readme = re.sub(
        r"1\. Download \*\*`ARB_Universal_IDE\.exe`\*\* "
        r"from the \[Releases Page\]\([^)]*\)\.",
        f"1. Download **`{installer_name}`** "
        f"from the [Releases Page]({release_url}).",
        readme,
        count=1,
        flags=re.MULTILINE,
    )

    with open(path, "w", encoding="utf-8") as readme_file:
        readme_file.write(readme)


def main():
    repository = os.environ["GITHUB_REPOSITORY"]

    if len(sys.argv) > 2 and sys.argv[1] == "--update-readme":
        release = release_from_event()
        if release is None:
            release = github_get(f"/repos/{repository}/releases/latest")
        update_readme(sys.argv[2], release)
        return

    output = sys.argv[1] if len(sys.argv) > 1 else "Latest-Release.md"

    release = release_from_event()
    if release is None:
        release = github_get(f"/repos/{repository}/releases/latest")

    os.makedirs(os.path.dirname(output) or ".", exist_ok=True)
    with open(output, "w", encoding="utf-8") as wiki_page:
        wiki_page.write(release_markdown(release))


if __name__ == "__main__":
    main()
