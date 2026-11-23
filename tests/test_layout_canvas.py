import itertools
import unittest

from chatgpt_to_ob_canvas.model import Reply, Request, Root
from chatgpt_to_ob_canvas.phase_canvas import build
from chatgpt_to_ob_canvas.phase_layout import layout


class LayoutCanvasTests(unittest.TestCase):
    def setUp(self):
        self.leaves = [Request({"a": [key]}) for key in ["Z", "W", "X"]]
        self.reply = Reply({"b": ["S", "A"], "a": ["H", "A"]}, children=self.leaves[:2])
        self.later = Reply({"a": ["T"]}, children=self.leaves[2:])
        self.entry = Request({"b": ["U"], "a": ["U"]}, children=[self.later, self.reply])
        self.separate = Request({"a": ["V"]})
        self.root = Root(frozenset({"a", "b"}), children=[self.separate, self.entry])
        self.roots = [self.root]
        self.markdown = {n: "## You\n\n短句" for n in [*self.leaves, self.reply, self.later, self.entry, self.separate]}
        self.markdown[self.reply] = "## ChatGPT\n\n" + "段落\n" * 200
        self.markdown[self.root] = "## Conversation root"

    def test_centering_subtree_spacing_and_stable_order(self):
        pos = layout(self.roots, self.markdown)
        self.assertEqual(set(pos), set(self.markdown))
        self.assertEqual(pos[self.reply]["height"], 1200)
        self.assertEqual(pos[self.later]["height"], 260)
        self.assertEqual(pos[self.root]["y"], 0)
        self.assertEqual((pos[self.entry]["y"], pos[self.separate]["y"]), (400, 400))
        self.assertLess(pos[self.leaves[1]]["x"], pos[self.leaves[0]]["x"])
        self.assertEqual(pos[self.separate]["x"] - (pos[self.leaves[2]]["x"] + 640), 220)
        for node, p in pos.items():
            self.assertEqual(p["width"], 640)
            self.assertTrue(all(type(value) is int for value in p.values()))
            if node.children:
                xs = [pos[c]["x"] for c in node.children]
                self.assertEqual(p["x"], (min(xs) + max(xs)) // 2)
            for child in node.children:
                self.assertEqual(pos[child]["y"], p["y"] + p["height"] + 140)
        for a, b in itertools.combinations(pos.values(), 2):
            if max(a["y"], b["y"]) < min(a["y"] + a["height"], b["y"] + b["height"]):
                self.assertGreaterEqual(abs(a["x"] - b["x"]) - 640, 80)

    def test_height_counts_visible_text_width_links_and_images(self):
        node = self.separate
        root = Root(frozenset({"a"}), children=[node])

        def height(body):
            return layout([root], {root: "## Conversation root", node: body})[node]["height"]

        base = "## You\n\n" + "x\n" * 12
        header = "---\nsources:\n  - title: " + "字" * 1000 + "\n---\n\n"
        note = "> [!note]- assistant - A"
        self.assertEqual(height(base + note), height(header + base + note + "\n> ![x](x.png)\n> " + "长" * 5000))
        self.assertEqual(height(base + "![photo](x.png)"), height(base + "x") + 340)
        self.assertEqual(height(base + "字" * 72), height(base + "a" * 144))
        self.assertEqual(height(base + "[打开](" + "x" * 500 + ".md)"), height(base + "打开"))
        self.assertEqual(height(base + "`![x](x.png)`"), height(base + "text"))
        example = "```md\n> [!note]- Example\n" + "> visible code\n" * 15 + "```"
        self.assertGreater(height(base + example), height(base + note) + 15 * 22)

    def test_canvas_modes_preorder_edge_labels_and_file_naming(self):
        pos = layout(self.roots, self.markdown)
        ops = {self.later: {"type": "retry"}}
        root_sources = {self.root: ["b", "a"]}
        text, empty = build(self.roots, ops, self.markdown, pos)
        files_canvas, files = build(self.roots, ops, self.markdown, pos, mode="file",
                                    vault_prefix=r"Imports\ChatGPT/", root_sources=root_sources)
        self.assertFalse(empty)
        self.assertEqual(text["edges"], files_canvas["edges"])
        self.assertEqual(len(text["edges"]), 7)
        order = ["root-b", "request-U", "reply-H", "request-W", "request-Z", "reply-T", "request-X", "request-V"]
        for i, (key, t, f) in enumerate(zip(order, text["nodes"], files_canvas["nodes"], strict=True), 1):
            self.assertEqual(t["id"], f"card-{i}")
            self.assertEqual(f["file"], f"Imports/ChatGPT/{key}.md")
            self.assertEqual(t["text"], files[f"{key}.md"])
            self.assertEqual({field: t[field] for field in ["id", "x", "y", "width", "height"]},
                             {field: f[field] for field in ["id", "x", "y", "width", "height"]})
        labeled, = (e for e in text["edges"] if "label" in e)
        self.assertEqual(labeled, {"id": "edge:card-2:card-6", "fromNode": "card-2", "fromSide": "bottom",
                                   "toNode": "card-6", "toSide": "top", "toEnd": "arrow", "label": "retry"})
        self.reply.messages["b"].append("last")
        _, files = build(self.roots, ops, self.markdown, pos, mode="file", root_sources=root_sources)
        self.assertIn("reply-S.md", files)
        self.assertNotIn("reply-H.md", files)
