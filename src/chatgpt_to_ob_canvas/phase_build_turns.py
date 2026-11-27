from .diagnostics import report_warning
from .model import Reply, Request, Root


def _is_user(entry):
    return entry["message"]["author"]["role"] == "user"


def _next_users(mapping, children):
    """Recover the first user on each path through skipped continuations."""
    pending = list(reversed(children))
    while pending:
        key = pending.pop()
        if _is_user(mapping[key]):
            yield key
        else:
            pending.extend(reversed(mapping[key]["children"]))


def _build(source, mapping, warning_lines):
    root = Root(frozenset({source}))
    original_root = next((entry for entry in mapping.values() if entry["parent"] is None), None)
    if original_root is None or not original_root["children"]:
        raise ValueError(f"Conversation {source} is missing its root or initial user message")
    pending = [(root, key) for key in reversed(original_root["children"])]
    while pending:
        parent, key = pending.pop()
        entry = mapping[key]
        members = [key]
        node_type = Request if _is_user(entry) else Reply
        node = node_type(messages={source: members})
        parent.children.append(node)
        children = entry["children"]
        while isinstance(node, Reply) and children:
            continuations = [child for child in children if not _is_user(mapping[child])]
            if len(continuations) < len(children):
                if continuations:
                    report_warning(
                        f"{source} / {key}: skipping non-user continuations: {', '.join(continuations)}",
                        warning_lines,
                    )
                    children = list(_next_users(mapping, children))
                break
            if len(continuations) != 1:
                raise ValueError(f"{source} / {key}: reply has multiple non-user continuations")
            key = continuations[0]
            members.append(key)
            children = mapping[key]["children"]
        pending.extend((node, child) for child in reversed(children))
    return root


def build_turns(raw, *, warning_lines=None):
    return [_build(source, conv["mapping"], warning_lines) for source, conv in raw["conversations"].items()]
