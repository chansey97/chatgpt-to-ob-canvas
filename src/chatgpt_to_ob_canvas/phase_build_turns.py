import sys

from .model import Node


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


def _build(source, mapping):
    root = Node("root")
    original_root = next((entry for entry in mapping.values() if entry["parent"] is None), None)
    if original_root is None or not original_root["children"]:
        raise ValueError(f"{source} 缺少原始根或起始提问")
    pending = [(root, key) for key in reversed(original_root["children"])]
    while pending:
        parent, key = pending.pop()
        entry = mapping[key]
        kind = "request" if _is_user(entry) else "reply"
        members = [key]
        node = Node(kind, messages={source: members})
        parent.children.append(node)
        children = entry["children"]
        while kind == "reply" and children:
            continuations = [child for child in children if not _is_user(mapping[child])]
            if len(continuations) < len(children):
                if continuations:
                    print(f"WARNING {source} / {key}：跳过非 User 续写 {', '.join(continuations)}",
                          file=sys.stderr)
                    children = list(_next_users(mapping, children))
                break
            if len(continuations) != 1:
                raise ValueError(f"{source} / {key}：Reply 内存在多条非 User 续写")
            key = continuations[0]
            members.append(key)
            children = mapping[key]["children"]
        pending.extend((node, child) for child in reversed(children))
    return root


def build_turns(raw):
    return [_build(source, conv["mapping"]) for source, conv in raw["conversations"].items()]
