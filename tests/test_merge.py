import itertools
import unittest

from chatgpt_to_ob_canvas.model import Root, walk
from chatgpt_to_ob_canvas.phase_build_turns import build_turns
from chatgpt_to_ob_canvas.phase_load import load
from chatgpt_to_ob_canvas.phase_merge import merge, merge_tree
from tests.support import conversation, raw_for, sample


def structure(node):
    sources = sorted(node.conversation_ids) if isinstance(node, Root) else sorted(node.messages.items())
    return node.kind, sources, sorted(structure(n) for n in node.children)


class MergeTests(unittest.TestCase):
    def test_r01_independent_chats_with_identical_text(self):
        roots = merge(build_turns(load(sample(1))))
        self.assertEqual(len(roots), 2)
        self.assertEqual([len(list(walk([root]))) for root in roots], [5, 5])
        starts = [next(root.children[0].member_ids()) for root in roots]
        self.assertNotEqual(*starts)
        self.assertIsNone(merge_tree(*roots))

    def test_r05_bridge_combines_both_entry_points_in_every_order(self):
        raw = load(sample(5))
        local = build_turns(raw)
        expected = structure(merge(local)[0])
        for permutation in itertools.permutations(local):
            root, = merge(permutation)
            self.assertIsInstance(root.conversation_ids, frozenset)
            self.assertEqual(root.conversation_ids, set(raw["conversations"]))
            self.assertEqual(root.conversation_ids, {s for child in root.children for s in child.messages})
            self.assertEqual(len(root.children), 2)
            self.assertEqual([len(n.messages) for n in root.children], [2, 2])
            self.assertEqual(structure(root), expected)

    def test_reply_matches_on_an_interior_member_and_preserves_each_sequence(self):
        common = [("U", "root", "user")]
        raw = raw_for(
            conversation(common + [("H", "U", "assistant"), ("A", "H", "assistant")], "a"),
            conversation(common + [("A", "U", "assistant"), ("T", "A", "tool"),
                                   ("V", "T", "user")], "b"),
        )
        a, b = build_turns(raw)
        first, second = merge_tree(a, b), merge_tree(b, a)
        self.assertEqual(structure(first), structure(second))
        reply, = first.children[0].children
        self.assertEqual(reply.messages, {"a": ["H", "A"], "b": ["A", "T"]})
        self.assertEqual(reply.children[0].messages, {"b": ["V"]})
        reply.messages["a"].clear()
        self.assertEqual(a.children[0].children[0].messages, {"a": ["H", "A"]})
        self.assertFalse({n for _, n in walk([first])} & {n for _, n in walk([a, b])})
        lone, = merge([a])
        self.assertEqual(lone.conversation_ids, frozenset({"a"}))
        self.assertIsNot(lone.children[0], a.children[0])
