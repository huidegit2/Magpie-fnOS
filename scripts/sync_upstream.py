#!/usr/bin/env python3
"""Sync Magpie-fnOS version and Chinese changelog with upstream yetone/magpie-releases."""
import argparse
import json
import pathlib
import re
from release_state import complete, gh_json, output as emit_output
from datetime import datetime, timezone

UPSTREAM_REPO = "yetone/magpie-releases"
ROOT = pathlib.Path(__file__).resolve().parent.parent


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
    return f"同步上游 Magpie v{version} 官方稳定版本。"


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
            updated = pattern.sub(lambda _: section.rstrip() + "\n", existing, count=1)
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


def stable_releases(current, requested=""):
    # GitHub pages can shift between requests; de-duplicate by version and do
    # not assume publication order is semantic version order.
    versions = {}
    page = 1
    while True:
        rows = gh_json(f"repos/{UPSTREAM_REPO}/releases?per_page=100&page={page}")
        for row in rows:
            tag = row.get("tag_name", "")
            if row.get("draft") or row.get("prerelease") or not re.fullmatch(r"v?[0-9]+\.[0-9]+\.[0-9]+", tag):
                continue
            versions[tag.lstrip("v")] = row
        if len(rows) < 100 or (current in versions and (not requested or requested in versions)):
            break
        page += 1
    return sorted(versions.values(), key=lambda row: ver_tuple(row["tag_name"]), reverse=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tag", default="", help="Specific upstream tag (e.g. v0.1.7036)")
    ap.add_argument("--check-published", action="store_true", help="Repair incomplete releases before advancing")
    ap.add_argument("--notes-out", type=pathlib.Path, default=None, help="Optional path to write Chinese notes markdown")
    args = ap.parse_args()

    manifest_path = ROOT / "manifest"
    changelog_path = ROOT / "CHANGELOG.md"
    current_ver = read_manifest_version(manifest_path)

    if args.check_published and current_ver:
        doc = json.loads((ROOT / "fnpack.json").read_text(encoding="utf-8"))
        if not complete(current_ver, doc):
            print(f"Recover unfinished v{current_ver} before advancing")
            emit_output("changed", "true")
            emit_output("version", current_ver)
            return

    requested = args.tag.removeprefix("v")
    stable = stable_releases(current_ver, requested)
    if not stable:
        raise SystemExit("No stable upstream releases found")
    target = stable[0]
    if requested:
        target = next((r for r in stable if r["tag_name"].lstrip("v") == requested), None)
        if not target:
            raise SystemExit(f"Not a stable upstream release: {requested}")

    target_tag = target["tag_name"]
    target_ver = target_tag.lstrip("v")

    if current_ver and ver_tuple(target_ver) <= ver_tuple(current_ver):
        print(f"Already up to date: current={current_ver}, upstream={target_ver}")
        emit_output("changed", "false")
        emit_output("version", current_ver)
        return

    included = [r for r in stable if ver_tuple(current_ver) < ver_tuple(r["tag_name"]) <= ver_tuple(target_ver)]
    blocks = []
    if len(included) > 1:
        blocks.append(f"> 自 `v{current_ver}` 至 `{target_tag}`，共汇总 {len(included)} 个上游稳定版本。")
    for rel in included:
        tag = rel["tag_name"]
        zh = extract_zh_notes(rel.get("body", "")) or f"- [查看上游 {tag} 更新说明](https://github.com/{UPSTREAM_REPO}/releases/tag/{tag})。"
        blocks.append(f"### 上游 `{tag}`\n\n{zh}" if len(included) > 1 else zh)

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
