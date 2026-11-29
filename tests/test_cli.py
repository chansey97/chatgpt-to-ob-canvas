import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from chatgpt_to_ob_canvas import __version__
from chatgpt_to_ob_canvas.cli import main
from chatgpt_to_ob_canvas.phase_load import load
from chatgpt_to_ob_canvas.phase_write import CANVAS_NAME, write
from chatgpt_to_ob_canvas.pipeline import convert
from tests.support import conversation, sample


LOG_NAME = "chatgpt-to-ob-canvas.log"


def cli(*args, cwd, command=None):
    return subprocess.run([*(command or [sys.executable, "-m", "chatgpt_to_ob_canvas"]), *args], cwd=cwd,
                          capture_output=True, encoding="utf-8")


class CliTests(unittest.TestCase):
    def test_utf8_streams_before_argument_parsing(self):
        with (io.TextIOWrapper(io.BytesIO(), encoding="ascii", errors="strict") as stdout,
              io.TextIOWrapper(io.BytesIO(), encoding="ascii", errors="backslashreplace") as stderr):
            with redirect_stdout(stdout), redirect_stderr(stderr), self.assertRaises(SystemExit):
                main(["--help"])
            self.assertEqual((stdout.encoding, stdout.errors), ("utf-8", "strict"))
            self.assertEqual((stderr.encoding, stderr.errors), ("utf-8", "backslashreplace"))

        with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["--version"])
        self.assertIn(__version__, output.getvalue())

    def test_all_sample_zips_and_directories_in_both_modes(self):
        # Each row gives the expected number of cards, roots, and labeled edges.
        expected = [
            (10, 2, {}), (15, 1, {"edit": 2}), (9, 1, {"retry": 2}), (15, 1, {"branch": 3}),
            (11, 1, {"edit": 1, "branch": 2}), (12, 1, {"edit": 1, "retry": 1, "branch": 1}),
            (5, 1, {}), (7, 1, {}), (7, 1, {"branch": 1}),
        ]
        for number, (cards, root_count, labels) in enumerate(expected, 1):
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
                root_ids = {n["id"] for n in nodes if n["text"].endswith("\n\n## Conversation root")}
                self.assertEqual(len(root_ids), root_count)
                self.assertEqual(Counter(e["toNode"] for e in edges),
                                 {n["id"]: 1 for n in nodes if n["id"] not in root_ids})
                self.assertEqual(len(edges), cards - root_count)
                self.assertEqual(Counter(e["label"] for e in edges if "label" in e), labels)
                self.assertEqual(edges, file_canvas["edges"])
                md_files = set()
                root_x = {}
                for t, f in zip(nodes, file_canvas["nodes"], strict=True):
                    self.assertEqual(t["type"], "text")
                    self.assertEqual(f["type"], "file")
                    self.assertTrue(f["file"].startswith("Imports/Chats/"))
                    filename = f["file"].removeprefix("Imports/Chats/")
                    frontmatter, body = t["text"].split("\n---\n\n", 1)
                    timestamp, body = body.split("\n\n", 1)
                    self.assertRegex(timestamp, r"^\d{1,2}/\d{1,2}/\d{4}, \d{1,2}:\d{2}:\d{2} [AP]M$")
                    if t["id"] in root_ids:
                        first_source = json.loads(frontmatter.splitlines()[2].split(": ", 1)[1])
                        self.assertEqual(filename, f"root-{first_source}.md")
                        root_x[first_source] = t["x"]
                    elif body.startswith("## You\n"):
                        self.assertTrue(filename.startswith("request-"))
                    else:
                        self.assertTrue(filename.startswith("reply-"))
                    md_files.add(filename)
                    self.assertEqual(t["text"], (file_dir / filename).read_text(encoding="utf-8"))
                    for key in ["id", "x", "y", "width", "height"]:
                        self.assertEqual(t[key], f[key])
                if number == 1:
                    conversations = load(archive_path)["conversations"]
                    earlier, later = sorted(conversations, key=lambda source: conversations[source]["create_time"])
                    self.assertLess(root_x[earlier], root_x[later])
                if number == 3:
                    self.assertEqual(sum(n["text"].endswith("\n\n晴天") for n in nodes), 3)
                if number == 5:
                    v0, = (n["id"] for n in nodes if "[R05-Q0-v0]" in n["text"])
                    v1, = (n["id"] for n in nodes if "[R05-Q0-v1]" in n["text"])
                    self.assertEqual({e["toNode"]: e.get("label") for e in edges if e["fromNode"] in root_ids},
                                     {v0: None, v1: "edit"})
                if number == 6:
                    original, = (n for n in nodes if "[R06-Q1-v0]" in n["text"])
                    edited, = (n for n in nodes if "[R06-Q1-v1]" in n["text"])
                    self.assertLess(original["x"], edited["x"])
                    edit, = (e for e in edges if e.get("label") == "edit")
                    self.assertEqual(edit["toNode"], edited["id"])
                for directory, extra, result in [(text_dir, set(), text_run), (file_dir, md_files, file_run)]:
                    actual = {p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file()}
                    self.assertEqual(actual, {CANVAS_NAME, *resources, *extra})
                    self.assertEqual(len(result.stderr.splitlines()), 3 if number == 7 else 0)
                    for name, data in resources.items():
                        self.assertEqual((directory / name).read_bytes(), data)

    def test_write_log_in_both_modes_with_and_without_warnings(self):
        for mode in ("text", "file"):
            for number, count in [(7, 3), (8, 0)]:
                with self.subTest(mode=mode, sample=number), tempfile.TemporaryDirectory() as tmp:
                    work = Path(tmp)
                    result = cli(sample(number), "--mode", mode, "--write-log", cwd=work)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(len(result.stderr.splitlines()), count)
                    log = (work / "output" / LOG_NAME).read_text(encoding="utf-8")
                    self.assertEqual(log, result.stderr or "Warnings: 0\n")

    def test_log_keeps_build_and_image_warnings_in_emission_order(self):
        conv = conversation([("U", "root", "user"), ("A", "U", "assistant"),
                             ("V", "A", "user"), ("续写", "A", "tool")], source="聊天🐈")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            source = work / "source"
            with ZipFile(sample(7)) as archive:
                archive.extractall(source)
            (source / "extra.json").write_text(json.dumps(conv), encoding="utf-8")
            result = cli(source, "--write-log", cwd=work)
            self.assertEqual(result.returncode, 0, result.stderr)
            first, *images = result.stderr.splitlines()
            self.assertEqual(first, "WARNING 聊天🐈 / A: skipping non-user continuations: 续写")
            self.assertEqual(len(images), 3)
            for line, name in zip(images, ["cat.png", "lion.png", "cat(1).png"]):
                self.assertIn(f": matched {name} to ", line)
            self.assertEqual((work / "output" / LOG_NAME).read_text(encoding="utf-8"), result.stderr)

    def test_file_mode_reply_name_uses_first_message_in_merged_order(self):
        prompt = ("U", "root", "user")
        original = conversation([prompt, ("A", "U", "assistant"), ("T", "A", "tool"),
                                 ("B", "T", "assistant")], "original")
        branch = conversation([prompt, ("H", "U", "assistant", {"channel": "analysis"}),
                               ("A", "H", "assistant")], "branch", created=2)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            source = work / "export"
            source.mkdir()
            for conv in (original, branch):
                path = source / (conv["conversation_id"] + ".json")
                path.write_text(json.dumps(conv), encoding="utf-8")
            result = cli(source, "--mode", "file", cwd=work)
            self.assertEqual(result.returncode, 0, result.stderr)
            output = work / "output"
            canvas = json.loads((output / CANVAS_NAME).read_text(encoding="utf-8"))
            self.assertEqual([node["file"] for node in canvas["nodes"]],
                             ["root-original.md", "request-U.md", "reply-H.md"])
            body = (output / "reply-H.md").read_text(encoding="utf-8")
            self.assertEqual([line for line in body.splitlines() if line in {"> H", "A", "> T", "B"}],
                             ["> H", "A", "> T", "B"])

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
            self.assertIn("--write-log", help_result.stdout)
            shutil.copyfile(sample(1), work / "聊天.zip")
            (work / "notes").mkdir()
            result = cli("聊天.zip", "--output", "notes", command=[executable], cwd=work)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((work / "notes" / CANVAS_NAME).is_file())

    def test_nonempty_output_and_invalid_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out = work / "笔记 📁"
            out.mkdir()
            keep = out / "existing.txt"
            keep.write_bytes(b"keep")
            with patch.dict(os.environ, {"PYTHONUTF8": "0", "PYTHONIOENCODING": "ascii:strict"}):
                result = cli(sample(7), "-o", out, "--write-log", cwd=work)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(f"Output directory is not empty: {out}", result.stderr)
            self.assertEqual(result.stderr.count("WARNING "), 3)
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

    def test_failed_canvas_publish_rolls_back_log_and_allows_retry(self):
        rename = Path.rename

        def fail_canvas(path, target):
            if path.name == CANVAS_NAME:
                raise OSError("Cannot publish Canvas")
            return rename(path, target)

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output"
            with redirect_stderr(io.StringIO()) as first_run, patch.object(Path, "rename", fail_canvas):
                with self.assertRaisesRegex(OSError, "Cannot publish Canvas"):
                    convert(sample(7), output, write_log=True)
            self.assertEqual(len(first_run.getvalue().splitlines()), 3)
            self.assertEqual(list(output.iterdir()), [])
            with redirect_stderr(io.StringIO()) as retry:
                convert(sample(7), output, write_log=True)
            self.assertEqual(retry.getvalue(), first_run.getvalue())
            self.assertEqual((output / LOG_NAME).read_text(encoding="utf-8"), retry.getvalue())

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
