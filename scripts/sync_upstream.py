#!/usr/bin/env python3
"""Sync Magpie-fnOS version and Chinese changelog with upstream yetone/magpie-releases."""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone

UPSTREAM_REPO = "yetone/magpie-releases"
ROOT = pathlib.Path(__file__).resolve().parent.parent


def gh_json(path: str):
    url = f"https://api.github.com/{path.lstrip('/')}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Magpie-fnOS-Sync/1.0",
    }
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ver_tuple(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", v.lstrip("v"))
    return tuple(int(x) for x in nums)


def read_manifest_version(manifest_path: pathlib.Path) -> str:
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        if "=" in line and line.split("=", 1)[0].strip() == "version":
            return line.split("=", 1)[1].strip().lstrip("v")
    return ""


def extract_zh_notes(body: str) -> str:
    """Extract official Chinese changelog from upstream release body."""
    if not body:
        return ""
    text = body.replace("\r\n", "\n")
    marker = "<!-- lang:zh -->"
    if marker in text:
        text = text.split(marker, 1)[1]
    # Remove generic desktop install section and contributor footer.
    for cut in ("\n### 安装", "\n## 安装", "\n### Install", "\n## Install"):
        if cut in text:
            text = text.split(cut, 1)[0]
    lines = []
    for raw in text.strip().splitlines():
        s = raw.rstrip()
        if s.startswith("## "):
            lines.append(f"**{s[3:].strip()}**")
        elif s.startswith("### "):
            lines.append(f"*{s[4:].strip()}*")
        else:
            lines.append(s)
    cleaned = "\n".join(lines).strip()
    return cleaned


def single_line_summary(md_text: str, version: str) -> str:
    bullets = []
    for line in md_text.splitlines():
        s = line.strip()
        if s.startswith("- "):
            bullets.append(s[2:].strip().rstrip("。.;；"))
    if bullets:
        joined = "；".join(bullets[:3])
        if len(joined) > 180:
            joined = joined[:177] + "..."
        return f"同步上游 Magpie v{version}：{joined}。"
    return f"同步上游 Magpie v{version} 官方稳定版本（支持应用内在线更新及 Hermes/Zed/局域网适配）。"


def update_manifest(manifest_path: pathlib.Path, version: str, changelog_one_line: str) -> None:
    lines = []
    for line in manifest_path.read_text(encoding="utf-8").splitlines(True):
        if "=" in line:
            key = line.split("=", 1)[0].strip()
            if key == "version":
                line = f"version               = {version}\n"
            elif key == "changelog":
                line = f"changelog             = {changelog_one_line}\n"
        lines.append(line)
    manifest_path.write_text("".join(lines), encoding="utf-8", newline="\n")


def update_changelog(changelog_path: pathlib.Path, version: str, date_str: str, notes_md: str) -> None:
    header = "# 更新日志 (CHANGELOG)\n\n本文件由上游同步脚本自动维护，版本号与官方 [yetone/magpie](https://github.com/yetone/magpie) 保持一致。\n\n"
    section = f"## v{version} ({date_str})\n\n{notes_md.strip()}\n\n"
    if changelog_path.exists():
        existing = changelog_path.read_text(encoding="utf-8")
        if f"## v{version} (" in existing:
            # Replace existing section for this version cleanly on --force re-sync.
            pattern = re.compile(rf"## v{re.escape(version)} \([^\n]*\)\n.*?(?=\n## v|\Z)", re.S)
            updated = pattern.sub(section.rstrip(), existing, count=1)
            changelog_path.write_text(updated.rstrip() + "\n", encoding="utf-8", newline="\n")
            return
        idx = existing.find("## v")
        if idx != -1:
            updated = existing[:idx] + section + existing[idx:]
        else:
            updated = existing.rstrip() + "\n\n" + section
    else:
        updated = header + section
    changelog_path.write_text(updated.rstrip() + "\n", encoding="utf-8", newline="\n")


def remote_tag_exists(tag: str) -> bool:
    proc = subprocess.run(
        ["git", "ls-remote", "--exit-code", "--tags", "origin", f"refs/tags/{tag}"],
        cwd=ROOT,
        capture_output=True,
    )
    return proc.returncode == 0


def emit_output(key: str, val: str) -> None:
    out_file = os.environ.get("GITHUB_OUTPUT")
    if out_file:
        with open(out_file, "a", encoding="utf-8") as f:
            f.write(f"{key}={val}\n")
    print(f"{key}={val}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tag", default="", help="Specific upstream tag (e.g. v0.1.7036)")
    ap.add_argument("--force", action="store_true", help="Sync even if manifest already matches version")
    ap.add_argument("--skip-existing-tag", action="store_true", help="Skip if remote git tag already exists")
    ap.add_argument("--notes-out", type=pathlib.Path, default=None, help="Optional path to write Chinese notes markdown")
    args = ap.parse_args()

    manifest_path = ROOT / "manifest"
    changelog_path = ROOT / "CHANGELOG.md"
    current_ver = read_manifest_version(manifest_path)

    releases = gh_json(f"repos/{UPSTREAM_REPO}/releases?per_page=30")
    stable = [
        r for r in releases
        if not r.get("draft") and not r.get("prerelease")
        and re.fullmatch(r"v?\d+\.\d+\.\d+", r.get("tag_name", ""))
    ]
    if not stable:
        raise SystemExit("No stable upstream releases found")

    if args.tag:
        want = args.tag if args.tag.startswith("v") else "v" + args.tag
        target = next((r for r in stable if r["tag_name"] == want), None)
        if target is None:
            target = gh_json(f"repos/{UPSTREAM_REPO}/releases/tags/{want}")
    else:
        target = stable[0]

    target_tag = target["tag_name"]
    target_ver = target_tag.lstrip("v")

    if not args.force and current_ver and ver_tuple(target_ver) <= ver_tuple(current_ver):
        print(f"Already up to date: current={current_ver}, upstream={target_ver}")
        emit_output("changed", "false")
        emit_output("version", current_ver)
        return

    if args.skip_existing_tag and not args.force and remote_tag_exists(target_tag):
        print(f"Remote tag {target_tag} already exists; skipping")
        emit_output("changed", "false")
        emit_output("version", target_ver)
        return

    # Collect Chinese release notes across intermediate releases since current_ver (up to 10).
    included = [target]
    if current_ver and ver_tuple(target_ver) > ver_tuple(current_ver):
        between = [
            r for r in stable
            if ver_tuple(current_ver) < ver_tuple(r["tag_name"]) <= ver_tuple(target_ver)
        ]
        if between:
            included = between[:10]

    blocks = []
    if len(included) == 1:
        zh = extract_zh_notes(included[0].get("body", ""))
        if zh:
            blocks.append(zh)
    else:
        oldest_in_window = included[-1]["tag_name"]
        blocks.append(
            f"> 本次自动同步自 `v{current_ver}` 跨越至 `{target_tag}`（汇总最近 {len(included)} 个上游版本，最早含 `{oldest_in_window}`；完整记录见 [上游 Releases](https://github.com/{UPSTREAM_REPO}/releases)）。"
        )
        for rel in included:
            zh = extract_zh_notes(rel.get("body", ""))
            if zh:
                blocks.append(f"### 上游 `{rel['tag_name']}`\n\n{zh}")

    if not blocks:
        blocks.append(f"- 同步上游官方版本 `{target_tag}`（[查看上游说明](https://github.com/{UPSTREAM_REPO}/releases/tag/{target_tag})）。")

    notes_md = "\n\n".join(blocks).strip()
    one_line = single_line_summary(notes_md, target_ver)
    date_str = (target.get("published_at") or datetime.now(timezone.utc).isoformat())[:10]

    update_manifest(manifest_path, target_ver, one_line)
    update_changelog(changelog_path, target_ver, date_str, notes_md)

    if args.notes_out:
        args.notes_out.parent.mkdir(parents=True, exist_ok=True)
        args.notes_out.write_text(notes_md + "\n", encoding="utf-8", newline="\n")

    emit_output("changed", "true")
    emit_output("version", target_ver)
    emit_output("prev_version", current_ver)


if __name__ == "__main__":
    main()
