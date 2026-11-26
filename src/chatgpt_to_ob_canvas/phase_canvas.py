from pathlib import PurePosixPath

from .assets import check_relative
from .model import walk


def build(card_roots, positions, *, mode="text", vault_prefix=""):
    if mode not in {"text", "file"}:
        raise ValueError(f"Unknown output mode: {mode}")
    prefix = PurePosixPath(vault_prefix.replace("\\", "/"))
    if prefix.parts:
        check_relative(prefix.as_posix())

    nodes = []
    edges = []
    files = {}
    canvas_ids = {}
    for parent, card in walk(card_roots):
        card_id = f"card-{len(nodes) + 1}"
        canvas_ids[card] = card_id
        node = {"id": card_id, "type": mode, **positions[card]}
        if mode == "text":
            node["text"] = card.text
        else:
            filename = f"{card.kind}-{card.representative_id}.md"
            check_relative(filename)
            if "/" in filename or filename in files:
                raise ValueError(f"Cannot create a separate file for this card: {filename!r}")
            files[filename] = card.text
            node["file"] = (prefix / filename).as_posix()
        nodes.append(node)
        if parent is not None:
            parent_id = canvas_ids[parent]
            edge = {"id": f"edge:{parent_id}:{card_id}", "fromNode": parent_id, "fromSide": "bottom",
                    "toNode": card_id, "toSide": "top", "toEnd": "arrow"}
            if card.incoming_label is not None:
                edge["label"] = card.incoming_label
            edges.append(edge)
    return {"nodes": nodes, "edges": edges}, files
