from dataclasses import dataclass, field
from itertools import chain
from typing import ClassVar


@dataclass(eq=False, kw_only=True)
class Node:
    kind: ClassVar[str]
    children: list["MessageNode"] = field(default_factory=list)

    def ordered_children(self):
        return sorted(self.children, key=lambda child: (child.kind, min(child.member_ids())))


@dataclass(eq=False)
class Root(Node):
    kind = "root"
    conversation_ids: frozenset[str]


@dataclass(eq=False)
class MessageNode(Node):
    messages: dict[str, list[str]]

    def member_ids(self):
        return chain.from_iterable(self.messages.values())


class Request(MessageNode):
    kind = "request"


class Reply(MessageNode):
    kind = "reply"


def walk(roots):
    """Yield (parent, card) in Canvas preorder. Each root has no parent."""
    for root in roots:
        pending = [(None, root)]
        while pending:
            parent, node = pending.pop()
            yield parent, node
            pending.extend((node, child) for child in reversed(node.ordered_children()))
