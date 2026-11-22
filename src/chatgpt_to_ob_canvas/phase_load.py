import json
from pathlib import Path

from .assets import check_member_name, open_archive, open_member


def load(input_path):
    path = Path(input_path)
    conversations = {}
    with open_archive(path) as archive:
        if archive is None:
            members = {p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file()}
        else:
            members = {info.filename for info in archive.infolist() if not info.is_dir()}
        for name in sorted(members):
            check_member_name(name)
            if "/" in name or not name.lower().endswith(".json"):
                continue
            with open_member(path, archive, name) as stream:
                try:
                    conversation = json.load(stream)
                except ValueError as exc:
                    raise ValueError(f"Invalid JSON in {name}: {exc}") from exc
            if isinstance(conversation, list) and len(conversation) == 1:
                conversation = conversation[0]
            if not isinstance(conversation, dict) or not isinstance(conversation.get("mapping"), dict):
                raise ValueError(f"{name} must contain one conversation with a 'mapping' object")
            source = conversation.get("conversation_id") or conversation.get("id")
            if not source or source in conversations:
                raise ValueError(f"Missing or duplicate conversation ID in {name}: {source!r}")
            conversations[source] = conversation
    if not conversations:
        raise ValueError("No conversation JSON files found at the root of the export")
    return {"input_path": path, "members": members, "conversations": conversations}
