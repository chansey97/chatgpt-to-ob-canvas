from pathlib import PurePosixPath

from .assets import check_relative
from .model import walk


def build(roots, operations, markdown, positions, *, mode="text", vault_prefix=""):
    if mode not in {"text", "file"}:
        raise ValueError(f"Unknown output mode: {mode}")
    prefix = PurePosixPath(vault_prefix.replace("\\", "/"))
    if prefix.parts:
        check_relative(prefix.as_posix())

    nodes = []
    edges = []
    files = {}
    canvas_ids = {}
    for parent, node in walk(roots):
        card_id = f"card-{len(nodes) + 1}"
        canvas_ids[node] = card_id
        card = {"id": card_id, "type": mode, **positions[node]}
        if mode == "text":
            card["text"] = markdown[node]
        else:
            source = min(node.messages, key=lambda s: (-len(node.messages[s]), s))
            filename = node.messages[source][0] + ".md"
            check_relative(filename)
            if "/" in filename or filename in files:
                raise ValueError(f"Cannot create a separate file for this card: {filename!r}")
            files[filename] = markdown[node]
            card["file"] = (prefix / filename).as_posix()
        nodes.append(card)
        if parent.kind != "root":
            parent_id = canvas_ids[parent]
            edge = {"id": f"edge:{parent_id}:{card_id}", "fromNode": parent_id, "fromSide": "bottom",
                    "toNode": card_id, "toSide": "top", "toEnd": "arrow"}
            if node in operations:
                edge["label"] = operations[node]["type"]
            edges.append(edge)
    return {"nodes": nodes, "edges": edges}, files
