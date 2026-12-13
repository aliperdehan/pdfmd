"""Named filters and preambles follow option layers and their owning files."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pdfmd


class NamedFiles(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name).resolve()
        self.doc = self.root / 'doc.md'
        self.doc.write_text('Original\n', encoding="utf-8")
        self.env = {**os.environ, 'PDFMD_CONFIG': '', 'PDFMD_NO_PROMPT': '1',
                    **{'XDG_' + key + '_HOME': str(self.root / key.lower()) for key in ('CONFIG', 'CACHE', 'DATA')}}

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def assets(self, folder, before='Original', after='Changed'):
        self.write(folder + '/change.lua',
                   'function Str(s) if s.text == "' + before + '" then s.text = "' + after + '" end return s end\n')
        self.write(folder + '/extra.tex', '\\newcommand{\\Named' + after + '}{yes}\n')

    def build(self, target, *args, ok=True):
        if not shutil.which('pandoc'):
            self.skipTest('needs Pandoc')
        done = subprocess.run([sys.executable, str(ROOT / 'scripts/pdfmd'), 'doc.md', '--to', target,
                               '--no-backup', '--no-stamp', '--no-auto', 'font', *args], cwd=self.root,
                              env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
        if ok:
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        else:
            self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        return done

    def text(self, target):
        return (self.root / ('doc.html' if target == 'html' else 'doc.tex')).read_text(encoding="utf-8")

    def test_metadata_keeps_its_real_layer_for_replacement_and_append(self):
        from pdfmd_assemble.named import files
        config = self.write('global/config.yaml', 'options: {}\n')
        global_meta = self.write('global/metadata.yaml', 'pdfmd-options: {preamble: global.tex}\n')
        kit = self.write('kit/defaults.yaml', 'pdfmd-options: {preamble+: kit.tex}\n')
        parent = self.write('.pdfmd/metadata.yaml', 'pdfmd-options: {preamble+: parent.tex}\n')
        local = self.write('local.yaml', 'pdfmd-options: {preamble+: local.tex}\n')
        for owner, name in ((global_meta, 'global.tex'), (kit, 'kit.tex'), (parent, 'parent.tex'),
                            (local, 'local.tex'), (parent, 'folder.tex')):
            self.write(str((owner.parent / name).relative_to(self.root)), name)
        with patch.object(pdfmd, 'config_path', return_value=config), \
             patch.object(pdfmd, 'config_options', return_value={}), \
             patch.object(pdfmd, 'folder_walk', return_value=((parent.parent, {'options': {'preamble': 'folder.tex'}}, parent),)), \
             patch.dict(pdfmd.KIT_METADATA, {kit: 'test'}):
            self.assertEqual(files(self.doc, [local, parent, kit, global_meta], 'preamble'),
                             [parent.with_name('folder.tex'), parent.with_name('parent.tex'), local.with_name('local.tex')])

    def test_folder_choices_replace_kit_names_through_the_cli(self):
        self.assets('kits/lab', after='Kit')
        self.write('kits/lab/.kit', 'kit-format: 1\nname: lab\ndefaults: defaults.yaml\n')
        self.write('kits/lab/defaults.yaml', 'pdfmd-options: {lua-filter: change.lua, preamble: extra.tex}\n')
        self.assets('.pdfmd/assets', after='Folder')
        self.write('.pdfmd/config.yaml', 'inherit: false\noptions: {lua-filter: assets/change.lua, preamble: assets/extra.tex}\n')
        self.doc.write_text('---\npdfmd-options: {kit: ' + str(self.root / 'kits/lab') + '}\n---\nOriginal\n', encoding="utf-8")
        self.build('html')
        self.assertIn('Folder', self.text('html'))
        self.assertNotIn('Kit', self.text('html'))
        self.build('latex')
        self.assertIn('\\NamedFolder', self.text('latex'))
        self.assertNotIn('\\NamedKit', self.text('latex'))

    def test_metadata_paths_and_trust_note(self):
        self.assets('meta/assets')
        self.write('meta/settings.yaml', 'pdfmd-options:\n  lua-filter: assets/change.lua\n  preamble: assets/extra.tex\n')
        done = self.build('html', '-y', 'meta/settings.yaml')
        self.assertIn('Changed', self.text('html'))
        self.assertIn('is new here; it runs', done.stdout)
        self.build('latex', '-y', 'meta/settings.yaml')
        self.assertIn('\\NamedChanged', self.text('latex'))

    def test_filters_can_create_citations_before_citeproc(self):
        self.write('meta/settings.yaml',
                   'references:\n- {id: source, type: book, title: Synthetic source}\n'
                   'pdfmd-options: {lua-filter-before-citeproc: assets/first.lua}\n')
        self.write('meta/assets/first.lua',
                   'function Str(s) if s.text == "Original" then return pandoc.Str("Marker") end end\n')
        self.write('second.lua',
                   'function Str(s) if s.text == "Marker" then '
                   'return pandoc.read("[@source]").blocks[1].content end end\n')
        self.write('after.lua',
                   'function Div(d) if d.identifier == "refs" then '
                   'd.content:insert(pandoc.Para("Resolved")) return d end end\n')
        self.doc.write_text('---\npdfmd-options:\n  lua-filter-before-citeproc+: [second.lua]\n'
                            '  lua-filter: after.lua\n---\n\nOriginal\n', encoding='utf-8')
        done = self.build('html', '-y', 'meta/settings.yaml', '--verbose')
        html = self.text('html')
        self.assertIn('id="ref-source"', html)
        self.assertIn('Resolved', html)
        command = next(line for line in done.stderr.splitlines() if line.startswith('CMD'))
        self.assertLess(command.index('first.lua'), command.index('second.lua'))
        self.assertLess(command.index('second.lua'), command.index('--citeproc'))
        self.assertLess(command.index('--citeproc'), command.index('after.lua'))
        for options in (('--no-auto', 'lua'), ('--no-citeproc',)):
            with self.subTest(options=options):
                self.build('html', '-y', 'meta/settings.yaml', *options)
                self.assertNotIn('Resolved', self.text('html'))

    def test_the_pre_citeproc_list_replaces_and_checks_trust(self):
        self.write('meta/settings.yaml', 'pdfmd-options: {lua-filter-before-citeproc: missing.lua}\n')
        self.assets('own')
        self.doc.write_text('---\npdfmd-options: {lua-filter-before-citeproc: own/change.lua}\n---\nOriginal\n',
                            encoding='utf-8')
        done = self.build('html', '-y', 'meta/settings.yaml', '--strict', ok=False)
        self.assertIn('was not run (--strict)', done.stdout + done.stderr)
        self.assertIn('Original', self.text('html'))
        self.build('html', '-y', 'meta/settings.yaml')
        self.assertIn('Changed', self.text('html'))

    def test_folder_layer_paths(self):
        self.assets('.pdfmd/assets')
        self.write('.pdfmd/config.yaml', 'inherit: false\noptions:\n  lua-filter: assets/change.lua\n  preamble: assets/extra.tex\n')
        self.build('html')
        self.assertIn('Changed', self.text('html'))
        self.build('latex')
        self.assertIn('\\NamedChanged', self.text('latex'))

    def test_document_paths_still_work(self):
        self.assets('own')
        self.doc.write_text('---\npdfmd-options: {lua-filter: own/change.lua, preamble: own/extra.tex}\n---\nOriginal\n', encoding="utf-8")
        self.build('html')
        self.assertIn('Changed', self.text('html'))
        self.build('latex')
        self.assertIn('\\NamedChanged', self.text('latex'))

    def test_append_keeps_both_origins(self):
        self.assets('meta/assets', after='First')
        self.assets('own', before='First', after='Final')
        self.write('meta/settings.yaml', 'pdfmd-options:\n  lua-filter: assets/change.lua\n  preamble: assets/extra.tex\n')
        for suffix in ('+', '+='):
            with self.subTest(suffix=suffix):
                self.doc.write_text('---\npdfmd-options:\n  lua-filter' + suffix + ': own/change.lua\n  preamble' + suffix + ': own/extra.tex\n---\nOriginal\n', encoding="utf-8")
                self.build('html', '-y', 'meta/settings.yaml')
                self.assertIn('Final', self.text('html'))
                self.build('latex', '-y', 'meta/settings.yaml')
                self.assertIn('\\NamedFirst', self.text('latex'))
                self.assertIn('\\NamedFinal', self.text('latex'))

    def test_nearest_list_replaces(self):
        self.assets('own')
        self.doc.write_text('---\npdfmd-options: {lua-filter: [own/change.lua], preamble: [own/extra.tex]}\n---\nOriginal\n', encoding="utf-8")
        self.write('meta/settings.yaml', 'pdfmd-options: {lua-filter: missing.lua, preamble: missing.tex}\n')
        self.build('html', '-y', 'meta/settings.yaml')
        self.assertIn('Changed', self.text('html'))
        self.build('latex', '-y', 'meta/settings.yaml')
        self.assertIn('\\NamedChanged', self.text('latex'))

    def test_missing_named_metadata_files_are_errors(self):
        for kind, target, name in (('lua-filter', 'html', 'missing.lua'), ('preamble', 'latex', 'missing.tex')):
            with self.subTest(kind=kind):
                self.write('meta/settings.yaml', 'pdfmd-options: {' + kind + ': ' + name + '}\n')
                done = self.build(target, '-y', 'meta/settings.yaml', ok=False)
                self.assertIn("which doesn't exist", done.stdout + done.stderr)
                self.assertIn(name, done.stdout + done.stderr)

    def test_global_setup_paths(self):
        self.assets('global/assets')
        config = self.write('global/config.yaml', 'options: {lua-filter: assets/change.lua, preamble: assets/extra.tex}\n')
        with patch.object(pdfmd, 'config_path', return_value=config):
            pdfmd.load_config.cache_clear()
            try:
                self.assertEqual(pdfmd.frontmatter_extra_lua_filters(self.doc), [(config.parent / 'assets/change.lua').resolve()])
                self.assertEqual(pdfmd.frontmatter_extra_preambles(self.doc), [(config.parent / 'assets/extra.tex').resolve()])
            finally:
                pdfmd.load_config.cache_clear()

    def test_strict_checks_a_folder_filter(self):
        self.assets('.pdfmd/assets')
        self.write('.pdfmd/config.yaml', 'inherit: false\noptions: {lua-filter: assets/change.lua}\n')
        done = self.build('html', '--strict', ok=False)
        self.assertIn('was not run (--strict)', done.stdout + done.stderr)
        self.assertIn('Original', self.text('html'))
        self.assertNotIn('Changed', self.text('html'))

    def test_apply_checks_a_metadata_filter_and_clears_embedded_append_names(self):
        if not shutil.which('pandoc'):
            self.skipTest('needs Pandoc')
        self.assets('meta/assets', after='First')
        self.assets('own', before='First', after='Final')
        self.write('meta/settings.yaml', 'pdfmd-options: {lua-filter: assets/change.lua, preamble: assets/extra.tex}\n')
        self.doc.write_text('---\npdfmd-options: {lua-filter+: own/change.lua, preamble+: own/extra.tex}\n---\nOriginal\n', encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / 'scripts/pdfmd'), 'doc.md', '--assemble-only',
                               '--embed-metadata', '--lua-mode', 'apply', '-y', 'meta/settings.yaml',
                               '--no-backup', '--no-stamp', '-o', 'combined.md'], cwd=self.root, env=self.env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('is new here; it runs', done.stdout)
        text = (self.root / 'combined.md').read_text(encoding="utf-8")
        self.assertIn('Final', text)
        options = pdfmd.frontmatter_pdfmd_options(self.root / 'combined.md')
        self.assertNotIn('lua-filter+', options)
        self.assertNotIn('preamble+', options)
        self.assertIn('\\NamedFirst', text)
        self.assertIn('\\NamedFinal', text)

    def test_batch_passes_actual_metadata_to_preamble_resolution(self):
        if not shutil.which('pandoc'):
            self.skipTest('needs Pandoc')
        self.assets('meta/assets')
        self.write('other.md', 'Other\n')
        self.write('meta/settings.yaml', 'pdfmd-options: {preamble: assets/extra.tex}\n')
        for jobs in ('1', '2'):
            with self.subTest(jobs=jobs):
                done = subprocess.run([sys.executable, str(ROOT / 'scripts/pdfmd'), '-b', 'doc.md', 'other.md',
                                       '--to', 'latex', '-j', jobs, '-y', 'meta/settings.yaml', '--no-auto', 'font',
                                       '--no-backup', '--no-stamp'], cwd=self.root, env=self.env,
                                      stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                for name in ('doc.tex', 'other.tex'):
                    self.assertIn('\\NamedChanged', (self.root / name).read_text(encoding="utf-8"))

    def test_both_report_routes_pass_actual_metadata_to_preamble_resolution(self):
        if not shutil.which('pandoc'):
            self.skipTest('needs Pandoc')
        self.assets('meta/assets')
        self.write('other.md', 'Other\n')
        self.write('meta/settings.yaml', 'pdfmd-options: {preamble: assets/extra.tex}\n')
        for route in ('route', 'patch'):
            with self.subTest(route=route):
                self.doc.write_text('---\npdfmd-options: {report-build: ' + route + '}\n---\nOriginal\n', encoding="utf-8")
                done = subprocess.run([sys.executable, str(ROOT / 'scripts/pdfmd'), '-r', 'doc.md', 'other.md',
                                       '--to', 'latex', '-y', 'meta/settings.yaml',
                                       '--no-auto', 'font', '--no-backup', '--no-stamp', '-o', 'book.tex'],
                                      cwd=self.root, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn('\\NamedChanged', (self.root / 'book.tex').read_text(encoding="utf-8"))

    def test_grouped_folder_metadata_names(self):
        self.assets('.pdfmd/assets')
        self.write('.pdfmd/config.yaml', 'inherit: false\n')
        self.write('.pdfmd/metadata.yaml', 'pdfmd-options:\n  metadata: {lua: assets/change.lua, preamble: assets/extra.tex}\n')
        self.build('html')
        self.assertIn('Changed', self.text('html'))
        self.build('latex')
        self.assertIn('\\NamedChanged', self.text('latex'))
