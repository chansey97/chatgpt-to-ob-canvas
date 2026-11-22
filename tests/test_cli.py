import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from chatgpt_to_ob_canvas import __version__
from chatgpt_to_ob_canvas.phase_write import CANVAS_NAME, write
from tests.support import sample


def cli(*args, cwd, command=None):
    return subprocess.run([*(command or [sys.executable, "-m", "chatgpt_to_ob_canvas"]), *args], cwd=cwd,
                          env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True, encoding="utf-8")


class CliTests(unittest.TestCase):
    def test_all_sample_zips_and_directories_in_both_modes(self):
        # Each row gives the expected number of cards, starting requests, and incoming labels.
        expected = [
            (8, 2, {}), (14, 1, {"edit": 2}), (8, 1, {"retry": 2}), (14, 1, {"branch": 3}),
            (10, 2, {"branch": 2}), (11, 1, {"edit": 1, "retry": 1, "branch": 1}),
            (4, 1, {}), (6, 1, {}), (6, 1, {"branch": 1}),
        ]
        for number, (cards, starts, labels) in enumerate(expected, 1):
            with self.subTest(sample=number), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                archive_path = sample(number)
                with ZipFile(archive_path) as archive:
                    archive.extractall(work / "extracted")
                    resources = {name: archive.read(name) for name in archive.namelist()
                                 if name.startswith("assets/") and not name.endswith("/")}
                text_run = cli(archive_path, cwd=work)
                file_run = cli("extracted", "--mode", "file", "--vault-prefix", r"Imports\Chats", "-o", "notes", cwd=work)
                self.assertEqual(text_run.returncode, 0, text_run.stderr)
                self.assertEqual(file_run.returncode, 0, file_run.stderr)
                text_dir, file_dir = work / "output", work / "notes"
                text_canvas = json.loads((text_dir / CANVAS_NAME).read_text(encoding="utf-8"))
                file_canvas = json.loads((file_dir / CANVAS_NAME).read_text(encoding="utf-8"))
                nodes, edges = text_canvas["nodes"], text_canvas["edges"]
                self.assertEqual(len(nodes), cards)
                self.assertEqual(len(edges), cards - starts)
                self.assertEqual(Counter(e["label"] for e in edges if "label" in e), labels)
                self.assertEqual(edges, file_canvas["edges"])
                md_files = set()
                for t, f in zip(nodes, file_canvas["nodes"], strict=True):
                    self.assertEqual(t["type"], "text")
                    self.assertEqual(f["type"], "file")
                    self.assertTrue(f["file"].startswith("Imports/Chats/"))
                    filename = f["file"].removeprefix("Imports/Chats/")
                    md_files.add(filename)
                    self.assertEqual(t["text"], (file_dir / filename).read_text(encoding="utf-8"))
                    for key in ["id", "x", "y", "width", "height"]:
                        self.assertEqual(t[key], f[key])
                if number == 3:
                    self.assertEqual(sum(n["text"].endswith("\n\n晴天") for n in nodes), 3)
                for directory, extra in [(text_dir, set()), (file_dir, md_files)]:
                    actual = {p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file()}
                    self.assertEqual(actual, {CANVAS_NAME, *resources, *extra})
                    for name, data in resources.items():
                        self.assertEqual((directory / name).read_bytes(), data)

    def test_console_script_version_help_and_relative_input(self):
        scripts = Path(sys.executable).parent
        executable = shutil.which("chatgpt-to-ob-canvas", path=str(scripts))
        self.assertIsNotNone(executable, "Install the CLI first with 'python -m pip install -e .'")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            self.assertEqual(cli("--version", command=[executable], cwd=work).stdout.strip(),
                             f"chatgpt-to-ob-canvas {__version__}")
            help_result = cli("--help", cwd=work)
            self.assertEqual(help_result.returncode, 0)
            self.assertIn("Export ZIP file or extracted directory", help_result.stdout)
            self.assertIn("--vault-prefix", help_result.stdout)
            shutil.copyfile(sample(1), work / "聊天.zip")
            (work / "notes").mkdir()
            result = cli("聊天.zip", "--output", "notes", command=[executable], cwd=work)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((work / "notes" / CANVAS_NAME).is_file())

    def test_nonempty_output_and_invalid_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out = work / "notes"
            out.mkdir()
            keep = out / "existing.txt"
            keep.write_bytes(b"keep")
            result = cli(sample(1), "-o", out, cwd=work)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(f"Output directory is not empty: {out}", result.stderr)
            self.assertEqual(list(out.iterdir()), [keep])
            self.assertEqual(keep.read_bytes(), b"keep")
            for prefix in ["../outside", r"C:\Vault", "/Vault"]:
                result = cli(sample(1), "--mode", "file", "--vault-prefix", prefix, cwd=work)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("Traceback", result.stderr)
            self.assertFalse((work / "output").exists())

    def test_write_only_referenced_members_and_no_partial_files_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            source, output = work / "source", work / "output"
            source.mkdir()
            (source / "used.txt").write_bytes(b"used")
            (source / "unused.txt").write_bytes(b"unused")
            raw = {"input_path": source, "members": {"used.txt", "unused.txt", "missing.png"}}
            with self.assertRaises(FileNotFoundError):
                write(raw, {}, {"U.md": "正文"}, {"used.txt", "missing.png"}, output)
            self.assertEqual(list(output.iterdir()), [])
            with self.assertRaises(ValueError):
                write(raw, {}, {}, {"unregistered.txt"}, output)
            self.assertEqual(list(output.iterdir()), [])
            raw["members"].add("../outside.txt")
            with self.assertRaises(ValueError):
                write(raw, {}, {}, {"../outside.txt"}, output)
            self.assertFalse((work / "outside.txt").exists())
            write(raw, {}, {"U.md": "正文"}, {"used.txt"}, output)
            self.assertEqual({p.name for p in output.iterdir()}, {CANVAS_NAME, "U.md", "used.txt"})

    def test_zip_resource_must_have_a_valid_output_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "export.zip"
            name = "assets/image:1.png"
            with ZipFile(path, "w") as archive:
                archive.writestr(name, b"image")
            raw = {"input_path": path, "members": {name}}
            output = Path(tmp) / "output"
            with self.assertRaisesRegex(ValueError, "Invalid local path"):
                write(raw, {}, {}, {name}, output)
            self.assertEqual(list(output.iterdir()), [])
