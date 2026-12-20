from pathlib import Path
import tempfile
import unittest
import zipfile

from servers.build import paperclip


class PaperclipSelection(unittest.TestCase):
    def test_two_launchers_with_identical_main_class(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root)
            libs = source / "canvas-server/build/libs"
            libs.mkdir(parents=True)
            for name in ("bundler", "paperclip", "second-paperclip"):
                path = libs / f"canvas-{name}.jar"
                with zipfile.ZipFile(path, "w") as archive:
                    archive.writestr("META-INF/MANIFEST.MF", "Main-Class: io.papermc.paperclip.Main\r\n")
                    if name != "bundler":
                        archive.writestr("META-INF/download-context", "test")
                        archive.writestr("META-INF/patches.list", "test")
                if name == "paperclip":
                    self.assertEqual(paperclip(source), path)
                else:
                    with self.assertRaisesRegex(RuntimeError, "expected one"):
                        paperclip(source)
