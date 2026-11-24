import io
import json
import re
import struct
import unittest
from contextlib import redirect_stderr
from zipfile import ZipFile

from chatgpt_to_ob_canvas.model import Root
from chatgpt_to_ob_canvas.phase_build_turns import build_turns
from chatgpt_to_ob_canvas.phase_load import load
from chatgpt_to_ob_canvas.phase_merge import merge
from chatgpt_to_ob_canvas.phase_render import is_explicit, render
from tests.support import SAMPLES, conversation, raw_for, sample


def rendered(raw):
    return render(raw, merge(build_turns(raw)))


def one_reply(fields, members=()):
    conv = conversation([("U", "root", "user"), ("A", "U", "assistant", fields)])
    cards, resources = rendered(raw_for(conv, members=members))
    reply, = (card["text"] for node, card in cards.items() if node.kind == "reply")
    return reply, resources


class SampleRenderTests(unittest.TestCase):
    def test_r07_images_match_upload_dimensions_and_follow_part_order(self):
        raw = load(sample(7))
        with redirect_stderr(io.StringIO()) as warnings:
            cards, resources = rendered(raw)
        requests = [(node, card["text"]) for node, card in cards.items() if node.kind == "request"]
        (first, body), (second, repeat) = requests
        images = re.findall(r"!\[([^\]]*)\]\(([^)]+)\)", body)
        (cat, cat_path), (lion, lion_path) = images
        self.assertEqual((cat, lion), ("cat.png", "lion.png"))
        self.assertLess(body.index(lion), body.index("[R07-Q1]"))
        self.assertIn(f"![cat(1).png]({cat_path})\n\n[R07-Q2]", repeat)
        self.assertEqual(resources, {cat_path, lion_path})
        with ZipFile(sample(7)) as archive:
            for name, path in images:
                # Exporter can re-encode a PNG; the two uploads have distinct dimensions.
                with archive.open(path) as exported, (SAMPLES / name).open("rb") as original:
                    self.assertEqual(struct.unpack(">II", exported.read(24)[16:24]),
                                     struct.unpack(">II", original.read(24)[16:24]))
        lines = warnings.getvalue().splitlines()
        self.assertEqual(len(lines), 3)
        for (name, path, node), line in zip([(cat, cat_path, first), (lion, lion_path, first),
                                             ("cat(1).png", cat_path, second)], lines):
            source, ids = next(iter(node.messages.items()))
            for detail in ["WARNING", source, ids[0], name, path, "image type", "size in bytes", "width", "height"]:
                self.assertIn(detail, line)

    def test_r08_markdown_math_missing_files_and_folded_extractions(self):
        cards, resources = rendered(load(sample(8)))
        self.assertFalse(resources)
        all_text = "\n".join(card["text"] for card in cards.values())
        for name in ["Essence Pattern.pdf", "sample-note.md", "ctoc-r08-result.md"]:
            self.assertIn(name + " (original file not included in the export)", all_text)
        visible = "\n".join(line for line in all_text.splitlines() if not line.startswith(">"))
        for piece in ["# CTOC Markdown 上传样本", "- 第一项：alpha", "| 苹果 | 2 |",
                      "$$\na^2 + b^2 = c^2\n$$", '```python\nprint("CTOC-MD-01")\n```']:
            self.assertIn(piece, visible)
        self.assertIn("> [L1]", all_text)
        self.assertNotIn("[L1]", visible)
        self.assertNotIn("sandbox:/", visible)

    def test_r09_single_visible_image_after_folded_tool_invocation(self):
        cards, resources = rendered(load(sample(9)))
        path, = resources
        body, = (card["text"] for card in cards.values() if f"]({path})" in card["text"])
        self.assertEqual(body.count("](" + path + ")"), 1)
        self.assertEqual(body.count("  - conversation_id:"), 2)
        self.assertEqual(body.count("> [!note]-"), 1)
        self.assertRegex(body, r"> ```json\n> .*\n> ```\n\n!\[")


class RenderTests(unittest.TestCase):
    def test_root_sources_sort_by_conversation_time_then_id_with_missing_times_last(self):
        rows = [("U", "root", "user")]
        a, b, c = [conversation(rows, source) for source in "abc"]
        del a["create_time"]
        raw = raw_for(c, b, a)
        roots = merge(build_turns(raw))
        root, = roots
        for time, expected in [(1, ["b", "c", "a"]), (None, ["a", "b", "c"])]:
            with self.subTest(time=time):
                b["create_time"] = c["create_time"] = time
                cards, _ = render(raw, roots)
                self.assertEqual(cards[root]["representative_id"], expected[0])
                self.assertEqual(re.findall(r'conversation_id: "(.)"', cards[root]["text"]), expected)

    def test_stable_topological_order_sources_and_preferred_copy(self):
        rows = [("U", "root", "user"), ("H", "U", "assistant")]
        conversations = []
        for source, middle, time in [("z", "T1", 1), ("a", "T2", 2), ("b", "T3", None)]:
            c = conversation(rows + [(middle, "H", "tool"), ("A", middle, "assistant")],
                             source, '标题："例"\n第二行', time)
            c["mapping"]["H"]["message"]["content"]["parts"] = ["先读 " + source]
            conversations.append(c)
        cards, _ = rendered(raw_for(*reversed(conversations)))
        root, = (n for n in cards if isinstance(n, Root))
        request, = root.children
        reply, = request.children
        self.assertEqual(cards[root]["representative_id"], "z")
        self.assertEqual(cards[request]["representative_id"], "U")
        self.assertEqual(cards[reply]["representative_id"], "H")
        frontmatter, body = cards[root]["text"].split("\n---\n\n")
        self.assertEqual(re.findall(r'conversation_id: "(.)"', frontmatter), ["z", "a", "b"])
        self.assertEqual(body, "## Conversation root")
        body = cards[reply]["text"]
        self.assertEqual(re.findall(r'conversation_id: "(.)"', body), ["z", "a", "b"])
        title = re.search(r"title: (.*)", body)[1]
        self.assertEqual(json.loads(title), conversations[0]["title"])
        self.assertIn("先读 z", body)
        self.assertNotIn("先读 a", body)
        self.assertRegex(body, r"(?s)先读 z.*?> T1\n\n> \[!note\]-.*?> T2.*?> T3\n\nA$")

    def test_visibility_gates_and_tool_delivery(self):
        text = {"author": {"role": "assistant"}, "content": {"content_type": "text", "parts": ["public"]}}
        self.assertTrue(is_explicit({**text, "channel": "commentary"}))
        for fields in [{"channel": "analysis"}, {"recipient": "python"},
                       {"metadata": {"is_visually_hidden_from_conversation": True}},
                       {"metadata": {"is_thinking_preamble_message": True}},
                       {"content": {"content_type": "text", "parts": [" \t"]}},
                       {"content": {"content_type": "thoughts"}}, {"content": {"content_type": "reasoning_recap"}},
                       {"content": {"content_type": "user_editable_context"}},
                       {"content": {"content_type": "model_editable_context"}}]:
            with self.subTest(fields=fields):
                self.assertFalse(is_explicit({**text, **fields}))
        empty = {"content_type": "text", "parts": []}
        meta = {"aggregate_result": {"messages": [{"image_url": "missing.png"}]}}
        tool = {"author": {"role": "tool"}, "content": empty, "metadata": meta}
        self.assertTrue(is_explicit(tool))
        self.assertFalse(is_explicit({**tool, "author": {"role": "tool", "name": "file_search"}}))
        self.assertFalse(is_explicit({**tool, "metadata": {**meta, "command": "context_stuff"}}))
        self.assertTrue(is_explicit({**text, "content": empty, "metadata": {"attachments": [{"name": "f.pdf"}]}}))

    def test_links_and_file_markers_preserve_code_and_web_links(self):
        link = '[原件](<assets/A B(1).pdf> "文档")'
        marker = "\ue200filecite\ue202turn0file1\ue201"
        example = f"````md\n{link}\n```\n{marker}\n````\n\n`` {link} ``"
        web = "[网页](https://example.org/a_(b))"
        fallback = f"{example}\n\n{web}\n\n{marker} {link} [其他](sandbox:/mnt/data/absent.docx)"
        body, resources = one_reply({"metadata": {
            "model_dil_v2": {"fallbackMarkdown": fallback},
            "content_references": [{"type": "file", "name": "A B(1).pdf", "matched_text": marker}],
        }}, members=["assets/A B(1).pdf", "assets/unused.jpg"])
        self.assertIn(example, body)
        self.assertIn(web, body)
        self.assertIn('A B(1).pdf [原件](assets/A%20B%281%29.pdf "文档")', body)
        self.assertIn("absent.docx (original file not included in the export)", body)
        self.assertEqual(resources, {"assets/A B(1).pdf"})

    def test_missing_ambiguous_and_id_matches_are_type_checked(self):
        fields = {"metadata": {"attachments": [
            {"name": "note.pdf", "mime_type": "application/pdf", "id": "file-123"},
            {"name": "same.pdf", "mime_type": "application/pdf"},
            {"name": "absent.pdf", "mime_type": "application/pdf", "id": "file-12"},
        ]}}
        body, resources = one_reply(fields, ["assets/file-123-version.pdf", "assets/file-123.png",
                                             "assets/file-12.jpg", "a/same.pdf", "b/same.pdf"])
        self.assertIn("[note.pdf](assets/file-123-version.pdf)", body)
        self.assertIn("same.pdf (no unique match for the original file)", body)
        self.assertIn("absent.pdf (original file not included in the export)", body)
        self.assertEqual(resources, {"assets/file-123-version.pdf"})

    def test_resources_in_thoughts_reference_links_and_quoted_code(self):
        text = ("[图][photo] [笔记](assets/my note.md#段落)\n\n"
                "[photo]: <assets/a%23b.png>\n[unused]: assets/unused.png\n\n"
                "> ```md\n> [样例](assets/unused.png)\n> ```")
        body, resources = one_reply({"content": {"content_type": "thoughts", "thoughts": [{"content": text}]}},
                                    ["assets/a#b.png", "assets/my note.md", "assets/unused.png"])
        self.assertIn("> ![图](assets/a%23b.png) [笔记](assets/my%20note.md#段落)", body)
        self.assertIn("> > [样例](assets/unused.png)", body)
        self.assertEqual(resources, {"assets/a#b.png", "assets/my note.md"})

    def test_media_file_id_and_exact_path_with_url_punctuation(self):
        fields = {"content": {"content_type": "multimodal_text", "parts": [
            {"content_type": "image_asset_pointer", "asset_pointer": "file-42"},
            {"content_type": "image_asset_pointer", "asset_pointer": "assets/tree#2.png"},
        ]}}
        body, resources = one_reply(fields, ["assets/file-42-preview.png", "assets/file-42.pdf", "assets/tree#2.png"])
        self.assertIn("![file-42](assets/file-42-preview.png)", body)
        self.assertIn("![tree#2.png](assets/tree%232.png)", body)
        self.assertEqual(resources, {"assets/file-42-preview.png", "assets/tree#2.png"})

    def test_ambiguous_image_properties_never_assign_an_upload_name(self):
        part = {"content_type": "image_asset_pointer", "asset_pointer": "assets/a.png",
                "size_bytes": 55, "width": 3, "height": 4}
        attachment = {"name": "x.png", "mime_type": "image/png", "size": 55, "width": 3, "height": 4}
        for parts, attachments in [([part, {**part, "asset_pointer": "assets/b.png"}], [attachment]),
                                   ([part], [attachment, {**attachment, "name": "y.png"}])]:
            with self.subTest(parts=len(parts)), redirect_stderr(io.StringIO()) as warnings:
                body, _ = one_reply({"content": {"content_type": "multimodal_text", "parts": parts},
                                     "metadata": {"attachments": attachments}}, ["assets/a.png", "assets/b.png"])
                self.assertIn("x.png (no unique match for the original file)", body)
                self.assertNotIn("![x.png]", body)
                self.assertEqual(warnings.getvalue(), "")

    def test_unknown_empty_audio_and_hidden_resource(self):
        body, _ = one_reply({"content": {"content_type": "new_type", "data": [1, 2]}})
        self.assertIn('```json\n{\n  "content_type": "new_type"', body)
        body, _ = one_reply({"content": {"content_type": "text", "parts": []}})
        self.assertIn("> (No content)", body)
        body, resources = one_reply({"channel": "analysis", "content": {"content_type": "multimodal_text", "parts": [
            {"content_type": "audio_asset_pointer", "audio_asset_pointer": "assets/sound.wav"}, "尾声"]}},
            ["assets/sound.wav"])
        self.assertIn("> [sound.wav](assets/sound.wav)\n>\n> 尾声", body)
        self.assertEqual(resources, {"assets/sound.wav"})
