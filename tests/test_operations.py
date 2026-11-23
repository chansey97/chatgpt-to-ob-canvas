import unittest
from collections import Counter

from chatgpt_to_ob_canvas.model import walk
from chatgpt_to_ob_canvas.phase_build_turns import build_turns
from chatgpt_to_ob_canvas.phase_load import load
from chatgpt_to_ob_canvas.phase_merge import merge
from chatgpt_to_ob_canvas.phase_operations import detect
from tests.support import conversation, raw_for, sample


def inspect_sample(number):
    raw = load(sample(number))
    roots = merge(build_turns(raw))
    prompts = {}
    for _, node in walk(roots):
        if node.kind == "request":
            source, ids = next(iter(node.messages.items()))
            text = raw["conversations"][source]["mapping"][ids[0]]["message"]["content"]["parts"]
            marker = next(p for p in text if isinstance(p, str)).split("]")[0][1:]
            prompts[marker] = node
    return prompts, detect(raw, roots)


class OperationTests(unittest.TestCase):
    def test_r02_only_later_edits_and_all_three_tails(self):
        prompts, operations = inspect_sample(2)
        self.assertEqual({n: op["type"] for n, op in operations.items()},
                         {prompts["R02-Q1-v1"]: "edit", prompts["R02-Q1-v2"]: "edit"})
        for version in range(3):
            request = prompts[f"R02-Q1-v{version}"]
            self.assertEqual(request.children[0].children, [prompts[f"R02-tail-v{version}"]])

    def test_r03_separate_identical_replies_and_tail_on_third(self):
        prompts, operations = inspect_sample(3)
        replies = prompts["R03-Q1"].children
        self.assertEqual(len(replies), 3)
        self.assertEqual({n: op["type"] for n, op in operations.items()},
                         {replies[1]: "retry", replies[2]: "retry"})
        self.assertEqual(replies[2].children, [prompts["R03-tail"]])

    def test_r04_nested_and_sibling_branches(self):
        prompts, operations = inspect_sample(4)
        q0, c1, c2, c3 = (prompts["R04-" + name] for name in ["Q0", "C1", "C2", "C3"])
        self.assertEqual(set(operations), {c1, c2, c3})
        self.assertTrue(all(op["type"] == "branch" for op in operations.values()))
        self.assertEqual(operations[c1], operations[c2])
        self.assertEqual(len(q0.messages), 4)
        self.assertEqual(set(q0.children[0].children), {prompts["R04-Q1"], c1, c2})
        self.assertEqual(c1.children[0].children, [c3])
        self.assertIn(operations[c3]["origin_conversation_id"], c1.messages)
        self.assertNotEqual(operations[c3]["anchor_message_id"], operations[c1]["anchor_message_id"])

    def test_r05_later_entry_is_an_edit_and_both_branches_are_preserved(self):
        prompts, operations = inspect_sample(5)
        self.assertEqual({n: op["type"] for n, op in operations.items()},
                         {prompts["R05-Q0-v1"]: "edit", prompts["R05-C1"]: "branch",
                          prompts["R05-C2"]: "branch"})

    def test_root_edits_require_an_earlier_start_in_the_same_conversation(self):
        def start(key, time):
            return key, "root", "user", {"create_time": time}

        raw = raw_for(
            conversation([start("A", 1), start("shared", None)], "left"),
            conversation([start("shared", None), start("B", 2), start("C", 2)], "right"),
        )
        roots = merge(build_turns(raw))
        self.assertEqual(len(roots), 1)
        self.assertFalse(detect(raw, roots))

    def test_r06_shared_retry_followed_by_a_branch_and_an_ordinary_edge(self):
        prompts, operations = inspect_sample(6)
        edited = prompts["R06-Q1-v1"]
        self.assertEqual(Counter(o["type"] for o in operations.values()),
                         {"edit": 1, "retry": 1, "branch": 1})
        self.assertEqual(operations[edited]["type"], "edit")
        retry, = (n for n in edited.children if n in operations)
        self.assertEqual(operations[retry]["type"], "retry")
        self.assertEqual(len(retry.messages), 2)
        self.assertEqual(set(retry.children), {prompts["R06-C1"], prompts["R06-C0-tail"]})
        self.assertEqual(operations[prompts["R06-C1"]]["type"], "branch")

    def test_r09_image_delivery_is_the_branch_anchor(self):
        prompts, operations = inspect_sample(9)
        image, = prompts["R09-Q1"].children
        branch = prompts["R09-C1"]
        self.assertEqual(set(operations), {branch})
        self.assertEqual(set(image.children), {branch, prompts["R09-C0-tail"]})
        self.assertEqual(len(image.messages), 2)
        for ids in image.messages.values():
            self.assertEqual(len(ids), 2)
            self.assertEqual(ids[-1], operations[branch]["anchor_message_id"])

    def test_branch_anchor_inside_a_reply_with_different_endpoints(self):
        rows = [("U", "root", "user"), ("I", "U", "tool")]
        origin = conversation(rows + [("S", "I", "assistant"), ("V", "S", "user")], "a")
        branch = conversation(rows + [("W", "I", "user")], "b")
        branch["mapping"]["I"]["message"]["metadata"]["branching_from_conversation_id"] = "a"
        raw = raw_for(origin, branch)
        roots = merge(build_turns(raw))
        operations = detect(raw, roots)
        node, = operations
        self.assertEqual(node.messages, {"b": ["W"]})
        self.assertEqual(operations[node], {
            "type": "branch", "basis": "branching_from_conversation_id",
            "origin_conversation_id": "a", "anchor_message_id": "I",
        })

    def test_branch_after_inherited_sibling_then_edit_of_first_new_question(self):
        shared = [("U", "root", "user"), ("A", "U", "assistant"), ("old", "A", "user")]
        origin = conversation(shared, "a")
        branch = conversation(shared + [("new", "A", "user"), ("edited", "A", "user")], "b")
        branch["mapping"]["A"]["message"]["metadata"]["branching_from_conversation_id"] = "a"
        raw = raw_for(origin, branch)
        operations = detect(raw, merge(build_turns(raw)))
        self.assertEqual({next(n.member_ids()): op["type"] for n, op in operations.items()},
                         {"new": "branch", "edited": "edit"})
