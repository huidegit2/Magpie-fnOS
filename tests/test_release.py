import copy
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import release_state as state
import sync_upstream as sync
import update_fnpack_json as index
from extract_release_notes import extract_changelog_section, summary


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.version = '0.1.100'
        self.doc = index.base_document()
        self.packages = {}
        assets = []
        for arch, name in state.FILES.items():
            data = arch.encode()
            digest = 'sha256:' + hashlib.sha256(data).hexdigest()
            pkg = state.package(self.version, name, digest, len(data))
            self.packages[arch] = pkg
            assets.append(dict(name=name, digest=digest, size=len(data), browser_download_url=pkg['download_url']))
        data = state.checksums(self.packages)
        assets.append(dict(name=state.SUMS, digest='sha256:' + hashlib.sha256(data).hexdigest(), size=len(data)))
        self.release = dict(draft=False, assets=assets)
        index.add_release(self.doc, self.version, self.packages, 'original')

    def test_resume_same_version_before_fetching_newer_upstream(self):
        (self.root / 'manifest').write_text('version = ' + self.version)
        (self.root / 'fnpack.json').write_text(json.dumps(self.doc))
        with patch.object(sync, 'ROOT', self.root), patch.object(state, 'lookup', return_value=None), \
             patch.object(sync, 'gh_json', side_effect=AssertionError('must recover first')), \
             patch.object(sys, 'argv', ['sync', '--check-published']), patch.object(sync, 'emit_output') as out:
            sync.main()
            out.assert_any_call('version', self.version)
            out.assert_any_call('changed', 'true')

    def test_complete_needs_both_packages_checksum_and_index(self):
        with patch.object(state, 'lookup', return_value=self.release):
            with patch.object(state, 'gh_json', return_value={'ref': f'refs/tags/v{self.version}'}):
                self.assertTrue(state.complete(self.version, self.doc))
            with patch.object(state, 'gh_json', return_value={'ref': 'refs/tags/other'}):
                with self.assertRaises(ValueError):
                    state.complete(self.version, self.doc)
            self.assertFalse(state.complete(self.version, index.base_document()))
            self.release['draft'] = True
            self.assertFalse(state.complete(self.version, self.doc))
            self.release['draft'] = False
            self.release['assets'][-1]['digest'] = 'sha256:' + '0' * 64
            with self.assertRaises(ValueError):
                state.complete(self.version, self.doc)
            self.release['assets'].pop()
            self.assertFalse(state.complete(self.version, self.doc))

    def test_existing_release_never_reuploads_when_index_is_missing(self):
        with patch.object(state, 'lookup', return_value=self.release), patch.object(subprocess, 'run') as run:
            state.publish(self.version, index.base_document(), self.root)
            run.assert_not_called()

    def test_upload_only_missing_files_using_remote_digest(self):
        partial = copy.deepcopy(self.release)
        partial['assets'] = partial['assets'][:1]
        (self.root / state.FILES['arm']).write_bytes(b'different-rebuild')
        (self.root / state.FILES['x86']).write_bytes(b'x86')
        with patch.object(state, 'lookup', side_effect=[partial, self.release]), patch.object(subprocess, 'run') as run:
            state.publish(self.version, self.doc, self.root)
            self.assertEqual((self.root / state.SUMS).read_bytes(), state.checksums(self.packages))
            calls = str(run.call_args_list)
            self.assertIn(state.FILES['x86'], calls)
            self.assertNotIn(state.FILES['arm'], calls)
            self.assertNotIn('--clobber', calls)

    def test_draft_recovery_and_new_release(self):
        for existing in (None, dict(draft=True, assets=[])):
            (self.root / 'RELEASE_NOTES.md').write_text('\n'.join(f'`{name}` | stale' for name in state.FILES.values()))
            for arch, name in state.FILES.items():
                (self.root / name).write_bytes(arch.encode())
            with patch.object(state, 'lookup', side_effect=[existing, self.release]), patch.object(subprocess, 'run') as run:
                state.publish(self.version, self.doc, self.root)
                actions = [call.args[0][2] for call in run.call_args_list]
                self.assertEqual(actions, (['create'] if existing is None else ['edit']) + ['upload', 'edit'])

    def test_partial_draft_uses_original_checksum_and_rejects_mixed_signing(self):
        partial = copy.deepcopy(self.release)
        partial.update(draft=True, body='签名状态：无签名调试包', assets=partial['assets'][:1])
        (self.root / state.FILES['x86']).write_bytes(b'x86')
        path = self.root / 'RELEASE_NOTES.md'
        table = '\n'.join(f'`{name}` | stale' for name in state.FILES.values())
        path.write_text('签名状态：已签名正式包\n' + table, encoding='utf8')
        with patch.object(state, 'lookup', return_value=partial), patch.object(subprocess, 'run') as run:
            with self.assertRaises(ValueError):
                state.publish(self.version, self.doc, self.root)
            run.assert_not_called()
        path.write_text(partial['body'] + '\n' + table, encoding='utf8')
        with patch.object(state, 'lookup', side_effect=[partial, self.release]), patch.object(subprocess, 'run'):
            state.publish(self.version, self.doc, self.root)
        for pkg in self.packages.values():
            self.assertIn(pkg['sha256'], path.read_text(encoding='utf8'))

    def test_index_immutable_and_single_arch_rejected(self):
        before = copy.deepcopy(self.doc)
        index.add_release(self.doc, self.version, self.packages, 'new')
        self.assertEqual(self.doc, before)
        for packages in ({'arm': self.packages['arm']}, dict(self.packages, arm={'size': 1})):
            with self.assertRaises(ValueError):
                index.add_release(self.doc, self.version, packages, 'new')
        self.doc = copy.deepcopy(self.doc)
        del state.indexed(self.doc, self.version)['arm']
        with self.assertRaises(ValueError):
            index.validate_v2(self.doc)
        index.add_release(self.doc, self.version, self.packages, 'new')
        self.assertEqual(self.doc, before)

    def test_all_pages_semantic_order_and_literal_notes(self):
        (self.root / 'manifest').write_text('version = 0.1.100\nchangelog = old\n')
        rows = [dict(tag_name=f'v0.1.{i}', body=f'<!-- lang:zh -->\n- item {i}') for i in range(100, 206)]
        first = [dict(tag_name='v0.1.999', prerelease=True), dict(tag_name='v0.1.998', draft=True)] + rows[8:]
        with patch.object(sync, 'ROOT', self.root), patch.object(sync, 'gh_json', side_effect=[first, rows[:9]]), \
             patch.object(sys, 'argv', ['sync']), patch.object(sync, 'emit_output'):
            sync.main()
        path = self.root / 'CHANGELOG.md'
        text = extract_changelog_section(path, '0.1.205')
        self.assertEqual(text.count('### 上游'), 105)
        self.assertLess(text.index('item 205'), text.index('item 101'))
        self.assertIn('查看完整更新记录', summary(text, '0.1.205'))
        note = r'- literal `\s+` and `\1`'
        sync.update_changelog(path, '0.1.205', '2026-01-01', note)
        self.assertEqual(extract_changelog_section(path, '0.1.205'), note)

    def test_wizard_ports_and_public_copy(self):
        for name in ('config', 'upgrade', 'install'):
            data = json.loads((ROOT / 'wizard' / name).read_text(encoding='utf8'))
            field = next(i for i in data[0]['items'] if i.get('field') == 'wizard_port')
            pattern = re.compile(next(r['pattern'] for r in field['rules'] if 'pattern' in r))
            for n in range(65537):
                self.assertEqual(bool(pattern.fullmatch(str(n))), 1024 <= n <= 65535 and n != 3425, n)
        desc = next(line for line in (ROOT / 'manifest').read_text(encoding='utf8').splitlines() if line.startswith('desc '))
        doc = json.loads((ROOT / 'fnpack.json').read_text(encoding='utf8'))
        self.assertEqual(doc['apps'][index.APP_ID]['desc'], index.base_document()['apps'][index.APP_ID]['desc'])
        for text in (desc, doc['apps'][index.APP_ID]['desc'], (ROOT / 'README.md').read_text(encoding='utf8')):
            self.assertNotRegex(text, r'智能体|Hermes|Agent|ACL|SSH|Zed|permission denied')
