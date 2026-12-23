#!/usr/bin/env python3
"""Reconcile a tagged release without replacing published assets."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from extract_release_notes import extract_changelog_section, summary
from update_fnpack_json import APP_ID, REPO_URL, add_release, sha256_and_size, write_document

REPO = os.environ.get('GITHUB_REPOSITORY') or REPO_URL.removeprefix('https://github.com/')
FILES = {'arm': 'com.magpie.app-arm64.fpk', 'x86': 'com.magpie.app-x86_64.fpk'}
SUMS = 'SHA256SUMS.txt'


def gh_json(path):
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'release-sync'}
    token = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
    if token:
        headers['Authorization'] = f'Bearer {token}'
    with urlopen(Request('https://api.github.com/' + path, headers=headers), timeout=30) as resp:
        return json.load(resp)


def lookup(version):
    base = f'repos/{REPO}/releases'
    tag = 'v' + version
    try:
        release = gh_json(f'{base}/tags/{tag}')
    except HTTPError as e:
        if e.code != 404:
            raise
        # The by-tag endpoint may omit drafts left by an interrupted upload.
        page = 1
        while True:
            rows = gh_json(f'{base}?per_page=100&page={page}')
            release = next((r for r in rows if r['tag_name'] == tag), None)
            if release or len(rows) < 100:
                break
            page += 1
    if release and (release['tag_name'] != tag or release['prerelease']):
        raise ValueError(f'Unexpected release for {tag}')
    return release


def output(name, value):
    line = f'{name}={value}'
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf8') as stream:
            print(line, file=stream)
    print(line)


def package(version, name, digest, size):
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', digest or '') or size <= 0:
        raise ValueError(f'Invalid GitHub digest or size for {name}')
    return {'download_url': f'{REPO_URL}/releases/download/v{version}/{name}',
            'sha256': digest[7:], 'size': size}


def checksums(packages):
    return ''.join(f'{packages[arch]["sha256"]}  {name}\n' for arch, name in FILES.items()).encode()


def inspect_release(version, release, index, dist=None):
    """Use GitHub's bytes for existing assets. Stage only missing ones."""
    assets = {a['name']: a for a in (release or {}).get('assets', [])}
    packages, missing = {}, []
    for arch, name in FILES.items():
        asset = assets.get(name)
        if asset:
            pkg = package(version, name, asset['digest'], asset['size'])
            if pkg['download_url'] != asset['browser_download_url']:
                raise ValueError(f'Unexpected asset URL: {name}')
        else:
            missing.append(name)
            if dist is None:
                continue
            digest, size = sha256_and_size(dist / name)
            pkg = package(version, name, 'sha256:' + digest, size)
        if arch in index and index[arch] != pkg:
            raise ValueError(f'Published metadata conflict: {version}/{arch}; refusing overwrite')
        packages[arch] = pkg
    if len(packages) == len(FILES):
        data = checksums(packages)
        if SUMS in assets:
            if assets[SUMS]['digest'] != 'sha256:' + hashlib.sha256(data).hexdigest() or assets[SUMS]['size'] != len(data):
                raise ValueError(f'Checksum file conflict for {version}; refusing overwrite')
        else:
            missing.append(SUMS)
            if dist is not None:
                (dist / SUMS).write_bytes(data)
    return packages, missing


def indexed(doc, version):
    return doc['apps'][APP_ID]['releases'].get(version, {}).get('packages', {})


def complete(version, doc):
    release = lookup(version)
    index = indexed(doc, version)
    packages, missing = inspect_release(version, release, index)
    if not release or release['draft'] or missing or packages != index:
        return False
    # A published Release may outlive its deleted git ref. Do not recreate
    # such a tag from a different main HEAD or silently skip the conflict.
    ref = gh_json(f'repos/{REPO}/git/ref/tags/v{version}')
    if ref.get('ref') != f'refs/tags/v{version}':
        raise ValueError(f'Cannot confirm source tag v{version}')
    return True


def publish(version, doc, dist):
    tag = 'v' + version
    release = lookup(version)
    packages, missing = inspect_release(version, release, indexed(doc, version), dist)
    def gh(*args):
        subprocess.run(['gh', 'release', *args, '--repo', REPO], check=True)
    if not release:
        gh('create', tag, '--draft', '--verify-tag', '--title', f'Magpie for fnOS {tag}',
           '--notes-file', dist / 'RELEASE_NOTES.md')
    # A draft may describe bytes from an interrupted build. Update only the
    # fields for the newly supplied packages, before publishing the draft.
    if release and release['draft'] and any(name in missing for name in FILES.values()):
        notes_file = dist / 'RELEASE_NOTES.md'
        original = release.get('body') or ''
        rebuilt = notes_file.read_text(encoding='utf8')
        if any(a['name'] in FILES.values() for a in release['assets']):
            if not all('签名状态' in text for text in (original, rebuilt)) or (
                    ('无签名调试包' in original) != ('无签名调试包' in rebuilt)):
                raise ValueError('Cannot verify signing state of recovered draft')
        for arch, name in FILES.items():
            pkg = packages[arch]
            rebuilt, count = re.subn(rf'`{re.escape(name)}` [|] [^\n]*',
                                     f'`{name}` | {pkg["size"] / 1048576:.1f} MB | `{pkg["sha256"]}` |', rebuilt)
            if count != 1:
                raise ValueError(f'Unexpected release table for {name}')
        notes_file.write_text(rebuilt, encoding='utf8')
        gh('edit', tag, '--notes-file', notes_file)
    if missing:
        gh('upload', tag, *(dist / name for name in missing))
    if not release or release['draft']:
        gh('edit', tag, '--draft=false')
    # Always re-read after publishing. Never index a failed or partial upload.
    published = lookup(version)
    actual, absent = inspect_release(version, published, packages)
    if not published or published['draft'] or absent or actual != packages:
        raise ValueError(f'Unfinished release {tag}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'publish', 'index'])
    parser.add_argument('version')
    args = parser.parse_args()
    version = args.version
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version):
        parser.error('Invalid version')
    path = Path('fnpack.json')
    doc = json.loads(path.read_text(encoding='utf8'))
    if args.action == 'publish':
        publish(version, doc, Path('source/dist'))
        return
    release = lookup(version)
    packages, missing = inspect_release(version, release, indexed(doc, version))
    if args.action == 'plan':
        output('build', str(any(name in missing for name in FILES.values())).lower())
        return
    if not release or release['draft'] or missing:
        raise ValueError('Cannot index an incomplete release')
    section = extract_changelog_section(Path('source/CHANGELOG.md'), version)
    notes = summary(section, version) or f'同步上游 Magpie v{version}。'
    add_release(doc, version, packages, notes)
    write_document(path, doc)


if __name__ == '__main__':
    main()
