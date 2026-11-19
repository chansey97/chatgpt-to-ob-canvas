from dataclasses import dataclass, field
from itertools import chain
from typing import Literal


@dataclass(eq=False)
class Node:
    kind: Literal["root", "request", "reply"]
    children: list["Node"] = field(default_factory=list)
    messages: dict[str, list[str]] = field(default_factory=dict)

    def member_ids(self):
        return chain.from_iterable(self.messages.values())

    def ordered_children(self):
        return sorted(self.children, key=lambda child: (child.kind, min(child.member_ids())))


def walk(roots):
    """Yield (parent, card) in Canvas preorder, omitting the logical roots."""
    for root in roots:
        pending = [(root, child) for child in reversed(root.ordered_children())]
        while pending:
            parent, node = pending.pop()
            yield parent, node
            pending.extend((node, child) for child in reversed(node.ordered_children()))
