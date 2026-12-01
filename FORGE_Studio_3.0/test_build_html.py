"""build_html.py: committed HTML matches its sources; broken part lists are rejected."""
import base64
import pathlib
import shutil
import tempfile
import unittest
from unittest.mock import patch

import build_html

ROOT = pathlib.Path(__file__).resolve().parent


class BuildHtmlTests(unittest.TestCase):
    def setUp(self):
        # Work on a copy so the tests never touch the real sources or outputs.
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        parts = build_html.read_parts()
        for name in {e for entries in parts.values() for e in entries if e != '+newline'} | {
                'web/parts.txt', 'web/shell.html', 'web/leadership.html',
                'FORGE_Studio_1.0.html', 'AppleRuntime/Resources/FORGE.html'}:
            (self.root/name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT/name, self.root/name)
        self.outputs = (self.root/'FORGE_Studio_1.0.html', self.root/'AppleRuntime'/'Resources'/'FORGE.html')
        patcher = patch.multiple(build_html, ROOT=self.root, PARTS=self.root/'web'/'parts.txt',
                                 SHELL=self.root/'web'/'shell.html', LEADERSHIP=self.root/'web'/'leadership.html',
                                 OUTPUTS=self.outputs)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_committed_outputs_are_current_and_identical(self):
        self.assertEqual(build_html.main(['--check']), 0)
        self.assertEqual(self.outputs[0].read_bytes(), self.outputs[1].read_bytes())

    def test_every_part_appears_verbatim_once_in_its_section(self):
        # Short parts such as the 'use strict' prelude naturally recur; check the real ones.
        html = self.outputs[0].read_text()
        style = html[html.index('<style>'):html.index('</style>')]
        script = html[html.rindex('<script>'):html.rindex('</script>')]
        for section, text in (('css', style), ('script', script)):
            for entry in build_html.read_parts()[section]:
                if entry != '+newline' and len((self.root/entry).read_text()) > 200:
                    with self.subTest(entry=entry):
                        self.assertEqual(text.count((self.root/entry).read_text()), 1)

    def test_leadership_app_roundtrips_through_base64(self):
        html = self.outputs[0].read_text()
        tag = 'id="leadershipSource">'
        start = html.index(tag)+len(tag)
        encoded = html[start:html.index('</script>', start)]
        self.assertEqual(base64.b64decode(encoded, validate=True), (self.root/'web'/'leadership.html').read_bytes())

    def test_changed_source_is_detected_and_rebuilt(self):
        module = self.root/'nexus-ui.js'
        module.write_text(module.read_text()+'// changed\n')
        self.assertEqual(build_html.main(['--check']), 1)
        self.assertEqual(build_html.main([]), 0)
        self.assertEqual(build_html.main(['--check']), 0)
        self.assertIn('// changed\n', self.outputs[1].read_text())

    def test_invalid_part_lists_and_parts_are_rejected_without_writing(self):
        parts = self.root/'web'/'parts.txt'
        original = parts.read_text()
        before = self.outputs[0].read_bytes()
        cases = {
            'duplicate': original+'nexus-ui.js\n',
            'missing': original+'does-not-exist.js\n',
            'outside': 'nexus-ui.js\n'+original,
            'section': original+'[images]\n',
            'escape': original.replace('nexus-ui.js', '../README.md'),
        }
        for name, text in cases.items():
            with self.subTest(name):
                parts.write_text(text)
                self.assertEqual(build_html.main([]), 2)
                self.assertEqual(self.outputs[0].read_bytes(), before)
        parts.write_text(original)
        module = self.root/'sync-client.js'
        module.write_text(module.read_text()+'const x="</script>";\n')
        self.assertEqual(build_html.main([]), 2)
        self.assertEqual(self.outputs[0].read_bytes(), before)

    def test_shell_must_contain_each_placeholder_once(self):
        shell = self.root/'web'/'shell.html'
        shell.write_text(shell.read_text().replace('<!--forge:leadership-->', ''))
        self.assertEqual(build_html.main(['--check']), 2)


if __name__ == '__main__':
    unittest.main()
