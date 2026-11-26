import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from zipfile import ZipFile

from chatgpt_to_ob_canvas.model import Reply, Request, Root, walk
from chatgpt_to_ob_canvas.phase_build_turns import build_turns
from chatgpt_to_ob_canvas.phase_load import load
from tests.support import conversation, raw_for, sample


class LoadTests(unittest.TestCase):
    def test_zip_keeps_timestamp_colons_in_member_names(self):
        name = "ChatGPT-2026-10-16T21:28:17.464Z-构建对话树.json"
        conv = conversation([("U", "root", "user")])
        data = json.dumps(conv, ensure_ascii=False).encode("utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "export.zip"
            with ZipFile(path, "w") as archive:
                archive.writestr(name, data)
                archive.writestr("assets/unused:1.txt", b"unused")
            extracted = Path(tmp) / "extracted"
            extracted.mkdir()
            (extracted / name.replace(":", "_")).write_bytes(data)
            raw = load(path)
            self.assertEqual(raw["members"], {name, "assets/unused:1.txt"})
            self.assertEqual(raw["conversations"], load(extracted)["conversations"])
            self.assertEqual(raw["conversations"], {"chat": conv})

    def test_zip_members_must_still_be_relative(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "export.zip"
            for name in ["../bad.json", "/bad.json", "C:bad.json", "C:/bad.json", "dir/../bad.json"]:
                with self.subTest(name=name):
                    with ZipFile(path, "w") as archive:
                        archive.writestr(name, "{}")
                    with self.assertRaisesRegex(ValueError, "Invalid package-relative path"):
                        load(path)

    def test_zip_and_directory_have_the_same_conversations_and_members(self):
        path = sample(7)
        with tempfile.TemporaryDirectory() as tmp, ZipFile(path) as archive:
            archive.extractall(tmp)
            directory_raw = load(tmp)
        zip_raw = load(path)
        self.assertEqual(directory_raw["conversations"], zip_raw["conversations"])
        self.assertEqual(directory_raw["members"], zip_raw["members"])
        self.assertEqual(len(zip_raw["members"]), 3)
        self.assertEqual(len(load(sample(4))["conversations"]), 4)

    def test_object_or_singleton_array_and_id_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for source in ["a", "b"]:
                conv = conversation([("U", "root", "user")], source)
                conv["id"] = conv.pop("conversation_id")
                value = [conv] if source == "a" else conv
                (directory / f"{source}.json").write_text(json.dumps(value), encoding="utf-8")
            (directory / "assets").mkdir()
            (directory / "assets/extra.json").write_text("{}", encoding="utf-8")
            raw = load(directory)
        self.assertEqual(set(raw["conversations"]), {"a", "b"})
        self.assertIn("assets/extra.json", raw["members"])


class BuildTests(unittest.TestCase):
    def test_all_paths_and_consecutive_users(self):
        raw = raw_for(conversation([
            ("U", "root", "user"), ("V", "root", "user"), ("W", "U", "user"),
            ("H", "U", "assistant"), ("A", "H", "tool"), ("B", "U", "assistant"),
            ("X", "A", "user"), ("Y", "A", "user"),
        ]))
        root, = build_turns(raw)
        self.assertIsInstance(root, Root)
        self.assertEqual(root.conversation_ids, frozenset({"chat"}))
        u, v = root.children
        self.assertEqual(v.messages, {"chat": ["V"]})
        w, a, b = u.children
        self.assertEqual([type(w), type(a), type(b)], [Request, Reply, Reply])
        self.assertEqual(a.messages, {"chat": ["H", "A"]})
        self.assertEqual([n.messages["chat"] for n in a.children], [["X"], ["Y"]])
        x, y = a.children
        self.assertEqual(list(walk([root])), [(None, root), (root, u), (u, w), (u, a),
                                              (a, x), (a, y), (u, b), (root, v)])

    def test_mixed_continuations_warn_and_recover_users(self):
        raw = raw_for(conversation([
            ("U", "root", "user"), ("A", "U", "assistant"), ("V", "A", "user"),
            ("log", "A", "tool"), ("end", "A", "assistant"), ("log2", "log", "tool"),
            ("W", "log2", "user"), ("B", "W", "assistant"),
        ]))
        with redirect_stderr(io.StringIO()) as warnings:
            root, = build_turns(raw)
        warning, = warnings.getvalue().splitlines()
        for term in ["WARNING", "chat", "A", "skipping non-user continuations", "log", "end"]:
            self.assertIn(term, warning)
        reply, = root.children[0].children
        self.assertEqual(reply.messages["chat"], ["A"])
        self.assertEqual([n.messages["chat"] for n in reply.children], [["V"], ["W"]])
        self.assertEqual(reply.children[1].children[0].messages["chat"], ["B"])
        self.assertEqual(raw["conversations"]["chat"]["mapping"]["W"]["parent"], "log2")

    def test_non_user_fork_reports_source_and_parent(self):
        raw = raw_for(conversation([("U", "root", "user"), ("A", "U", "assistant"),
                                    ("B", "A", "tool"), ("C", "A", "assistant")]))
        with self.assertRaisesRegex(ValueError, "chat.*A.*multiple non-user continuations"):
            build_turns(raw)
