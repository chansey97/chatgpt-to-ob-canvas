import itertools
import unittest

from chatgpt_to_ob_canvas.phase_canvas import build
from chatgpt_to_ob_canvas.phase_layout import layout
from chatgpt_to_ob_canvas.phase_render import Card


class LayoutCanvasTests(unittest.TestCase):
    def setUp(self):
        prompt = "## You\n\n短句"
        self.leaves = [Card("request", key, 5, prompt) for key in ["Z", "W", "X"]]
        self.reply = Card("reply", "S", 3, "## ChatGPT\n\n" + "段落\n" * 200, children=self.leaves[:2])
        self.later = Card("reply", "T", 4, "## ChatGPT\n\n短句", incoming_label="retry", children=self.leaves[2:])
        self.entry = Card("request", "U", 2, prompt, children=[self.reply, self.later])
        self.separate = Card("request", "V", 6, prompt)
        self.root = Card("root", "b", 1, "## Conversation root", children=[self.entry, self.separate])
        self.roots = [self.root]

    def test_centering_subtree_spacing_and_stable_order(self):
        pos = layout(self.roots)
        self.assertEqual(set(pos), {self.root, self.entry, self.separate, self.reply, self.later, *self.leaves})
        self.assertEqual(pos[self.reply]["height"], 1200)
        self.assertEqual(pos[self.later]["height"], 260)
        self.assertEqual(pos[self.root]["y"], 0)
        self.assertEqual((pos[self.entry]["y"], pos[self.separate]["y"]), (400, 400))
        self.assertLess(pos[self.leaves[0]]["x"], pos[self.leaves[1]]["x"])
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
        def height(body):
            self.separate.text = body
            return layout(self.roots)[self.separate]["height"]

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
        pos = layout(self.roots)
        text, empty = build(self.roots, pos)
        files_canvas, files = build(self.roots, pos, mode="file", vault_prefix=r"Imports\ChatGPT/")
        self.assertFalse(empty)
        self.assertEqual(text["edges"], files_canvas["edges"])
        self.assertEqual(len(text["edges"]), 7)
        order = ["root-b", "request-U", "reply-S", "request-Z", "request-W", "reply-T", "request-X", "request-V"]
        for i, (key, t, f) in enumerate(zip(order, text["nodes"], files_canvas["nodes"], strict=True), 1):
            self.assertEqual(t["id"], f"card-{i}")
            self.assertEqual(f["file"], f"Imports/ChatGPT/{key}.md")
            self.assertEqual(t["text"], files[f"{key}.md"])
            self.assertEqual({field: t[field] for field in ["id", "x", "y", "width", "height"]},
                             {field: f[field] for field in ["id", "x", "y", "width", "height"]})
        labeled, = (e for e in text["edges"] if "label" in e)
        self.assertEqual(labeled, {"id": "edge:card-2:card-6", "fromNode": "card-2", "fromSide": "bottom",
                                   "toNode": "card-6", "toSide": "top", "toEnd": "arrow", "label": "retry"})
