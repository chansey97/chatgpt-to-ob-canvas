from collections import defaultdict

from .model import Reply, Request, Root, walk


def _mark_versions(parent, conversations, operations):
    version_type = Reply if isinstance(parent, Request) else Request
    siblings = defaultdict(list)
    for child in parent.children:
        if isinstance(child, version_type):
            for source, ids in child.messages.items():
                message = conversations[source]["mapping"][ids[0]]["message"]
                siblings[source].append((child, message))
    for versions in siblings.values():
        if len(versions) < 2:
            continue
        if version_type is Reply:
            for node, message in versions:
                metadata = message.get("metadata") or {}
                if message["author"]["role"] == "assistant" and metadata.get("message_type") == "variant":
                    operations[node] = {"type": "retry", "basis": "message_type"}
        else:
            dated = [(node, m["create_time"]) for node, m in versions if m.get("create_time") is not None]
            first = min((time for _, time in dated), default=None)
            for node, time in dated:
                if time > first:
                    operations[node] = {"type": "edit", "basis": "create_time"}


def _mark_branches(source, mapping, nodes, starts, operations):
    # Carry an anchor along its own raw parent path until the first new card.
    # A skipped continuation may carry the marker without belonging to a card.
    pending = {}
    additions = defaultdict(list)
    for key, entry in mapping.items():
        message = entry["message"]
        if message is None:
            continue
        node = nodes.get(key)
        anchor = pending.get(entry["parent"])
        if anchor is not None and node is not None:
            anchor_node, anchor_id, origin = anchor
            if node is not anchor_node and origin not in node.messages:
                if node not in starts:
                    additions[anchor_id, origin].append((node, message.get("create_time")))
                anchor = None
        origin = (message.get("metadata") or {}).get("branching_from_conversation_id")
        if origin and origin != source:
            anchor = (node, key, origin)
        if anchor is not None:
            pending[key] = anchor
    for (anchor_id, origin), candidates in additions.items():
        # The branch may retain an old sibling or later edit its own first prompt.
        # Only its earliest new card follows the branch operation itself.
        node, _ = min(candidates, key=lambda item: (item[1] is None, item[1]))
        operations[node] = {
            "type": "branch", "basis": "branching_from_conversation_id",
            "anchor_message_id": anchor_id, "origin_conversation_id": origin,
        }


def detect(raw, roots):
    conversations = raw["conversations"]
    operations = {}
    nodes = defaultdict(dict)
    starts = {child for root in roots for child in root.children}
    for _, node in walk(roots):
        _mark_versions(node, conversations, operations)
        if isinstance(node, Root):
            continue
        for source, ids in node.messages.items():
            nodes[source].update(dict.fromkeys(ids, node))
    for source in sorted(conversations):
        _mark_branches(source, conversations[source]["mapping"], nodes[source], starts, operations)
    return operations
