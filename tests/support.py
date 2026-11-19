from pathlib import Path


SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def sample(number):
    path, = SAMPLES.glob(f"*-r{number:02d}-*.zip")
    return path


def conversation(rows, source="chat", title="示例", created=1):
    """Rows are (message ID, parent ID, role, optional message fields)."""
    mapping = {"root": {"parent": None, "children": [], "message": None}}
    for key, parent, role, *fields in rows:
        message = {
            "id": key, "author": {"role": role},
            "content": {"content_type": "text", "parts": [key]},
            "metadata": {}, "create_time": len(mapping),
        }
        if fields:
            message.update(fields[0])
        mapping[key] = {"parent": parent, "children": [], "message": message}
        mapping[parent]["children"].append(key)
    return {"conversation_id": source, "title": title, "mapping": mapping, "create_time": created}


def raw_for(*conversations, members=()):
    return {"conversations": {c["conversation_id"]: c for c in conversations},
            "members": set(members)}
