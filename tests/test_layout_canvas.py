import itertools
import unittest

from chatgpt_to_ob_canvas.model import Node
from chatgpt_to_ob_canvas.phase_canvas import build
from chatgpt_to_ob_canvas.phase_layout import layout


class LayoutCanvasTests(unittest.TestCase):
    def setUp(self):
        def card(kind, key, children=()):
            return Node(kind, list(children), {"a": [key]})

        self.leaves = [card("request", key) for key in ["Z", "W", "X"]]
        self.reply = Node("reply", self.leaves[:2], {"b": ["S", "A"], "a": ["H", "A"]})
        self.later = card("reply", "T", self.leaves[2:])
        self.entry = card("request", "U", [self.later, self.reply])
        self.separate = card("request", "V")
        self.roots = [Node("root", [self.separate, self.entry])]
        self.markdown = {n: "## You\n\n短句" for n in [*self.leaves, self.reply, self.later, self.entry, self.separate]}
        self.markdown[self.reply] = "## ChatGPT\n\n" + "段落\n" * 200

    def test_centering_subtree_spacing_and_stable_order(self):
        pos = layout(self.roots, self.markdown)
        self.assertEqual(set(pos), set(self.markdown))
        self.assertEqual(pos[self.reply]["height"], 1200)
        self.assertEqual(pos[self.later]["height"], 260)
        self.assertEqual((pos[self.entry]["y"], pos[self.separate]["y"]), (0, 0))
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
        roots = [Node("root", [node])]

        def height(body):
            return layout(roots, {node: body})[node]["height"]

        base = "## You\n\n" + "x\n" * 12
        header = "---\nsources:\n  - title: " + "字" * 1000 + "\n---\n\n"
        note = "> [!note]- assistant · A"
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
        text, empty = build(self.roots, ops, self.markdown, pos)
        files_canvas, files = build(self.roots, ops, self.markdown, pos, mode="file", vault_prefix=r"Imports\ChatGPT/")
        self.assertFalse(empty)
        self.assertEqual(text["edges"], files_canvas["edges"])
        self.assertEqual(len(text["edges"]), 5)
        order = ["U", "H", "W", "Z", "T", "X", "V"]
        for i, (key, t, f) in enumerate(zip(order, text["nodes"], files_canvas["nodes"], strict=True), 1):
            self.assertEqual(t["id"], f"card-{i}")
            self.assertEqual(f["file"], f"Imports/ChatGPT/{key}.md")
            self.assertEqual(t["text"], files[f"{key}.md"])
            self.assertEqual({field: t[field] for field in ["id", "x", "y", "width", "height"]},
                             {field: f[field] for field in ["id", "x", "y", "width", "height"]})
        labeled, = (e for e in text["edges"] if "label" in e)
        self.assertEqual(labeled, {"id": "edge:card-1:card-5", "fromNode": "card-1", "fromSide": "bottom",
                                   "toNode": "card-5", "toSide": "top", "toEnd": "arrow", "label": "retry"})
        self.reply.messages["b"].append("last")
        _, files = build(self.roots, ops, self.markdown, pos, mode="file")
        self.assertIn("S.md", files)
        self.assertNotIn("H.md", files)
