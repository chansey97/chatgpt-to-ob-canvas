import heapq
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from itertools import pairwise
from math import floor

from .assets import Asset, locate, media_pointer, message_assets, reference_name
from .markdown_links import markdown_text
from .model import Request, Root, walk


@dataclass(eq=False)
class Card:
    kind: str
    representative_id: str
    representative_timestamp: float | None
    text: str
    incoming_label: str | None = None
    children: list["Card"] = field(default_factory=list)


def _ordered_messages(node, sources):
    owners = defaultdict(list)
    successors = defaultdict(set)
    indegree = defaultdict(int)
    for source in sources:
        ids = node.messages[source]
        for key in ids:
            owners[key].append(source)
        for before, after in pairwise(ids):
            if after not in successors[before]:
                successors[before].add(after)
                indegree[after] += 1
    # Registration order breaks ties only among messages that are ready now.
    rank = {key: i for i, key in enumerate(owners)}
    ready = [(rank[key], key) for key in owners if not indegree[key]]
    heapq.heapify(ready)
    count = 0
    while ready:
        _, key = heapq.heappop(ready)
        yield key, owners[key]
        count += 1
        for after in successors[key]:
            indegree[after] -= 1
            if not indegree[after]:
                heapq.heappush(ready, (rank[after], after))
    if count != len(owners):
        raise ValueError(f"Conflicting message order across conversations: {', '.join(sources)}")


def _parts(content):
    if media_pointer(content):
        return [content]
    return content.get("parts") or []


def _result_images(metadata):
    results = (metadata.get("aggregate_result") or {}).get("messages") or []
    return [result["image_url"] for result in results if result.get("image_url")]


def _fallback(metadata):
    return (metadata.get("model_dil_v2") or {}).get("fallbackMarkdown") or ""


def is_explicit(message):
    meta = message.get("metadata") or {}
    content = message.get("content") or {}
    kind = content.get("content_type")
    if (message.get("recipient") not in (None, "all") or meta.get("is_visually_hidden_from_conversation")
            or kind in {"user_editable_context", "model_editable_context"}):
        return False
    role = message["author"]["role"]
    if role == "user":
        return True
    parts = _parts(content)
    delivery = bool(meta.get("attachments") or _result_images(meta)
                    or any(media_pointer(p) for p in parts))
    if role == "tool":
        return (delivery and message["author"].get("name") != "file_search"
                and meta.get("command") != "context_stuff")
    if (role != "assistant" or message.get("channel") == "analysis"
            or meta.get("is_thinking_preamble_message")):
        return False
    if kind in {"thoughts", "reasoning_recap"}:
        return False
    return (kind != "text" or delivery or bool(_fallback(meta).strip())
            or any(isinstance(p, (dict, list)) or (isinstance(p, str) and p.strip()) for p in parts))


def _fenced(text, language=""):
    runs = re.findall(r"`+", text)
    fence = "`" * max(3, max(map(len, runs), default=0) + 1)
    newline = "" if text.endswith("\n") else "\n"
    return f"{fence}{language}\n{text}{newline}{fence}"


def _json_block(value):
    return _fenced(json.dumps(value, ensure_ascii=False, indent=2), "json")


def _other_content(content):
    kind = content.get("content_type")
    if kind in {"code", "execution_output"}:
        text = content.get("text") or ""
        language = content.get("language") or ""
        return _fenced(text, language if language != "unknown" else "") if text.strip() else ""
    if kind == "thoughts":
        return "\n\n".join(value for thought in content.get("thoughts", [])
                           for value in (thought.get("summary"), thought.get("content")) if value)
    if kind == "reasoning_recap":
        return content.get("content") or ""
    if any(value not in (None, "", [], {}) for key, value in content.items() if key != "content_type"):
        return _json_block(content)
    return ""


def _message_body(message, source, members, resources):
    content = message.get("content") or {}
    meta = message.get("metadata") or {}
    kind = content.get("content_type")
    parts = _parts(content)
    media, attachments = message_assets(members, parts, meta.get("attachments") or [], source, message["id"])
    used = set()
    blocks = []
    fallback = _fallback(meta) if kind == "text" else ""
    use_fallback = bool(fallback.strip())
    if use_fallback:
        original = "\n".join(p for p in parts if isinstance(p, str))
        blocks.append(markdown_text(fallback, meta, members, used, original))
    if kind in {"text", "multimodal_text"} or media_pointer(content):
        for i, part in enumerate(parts):
            if i in media:
                if not use_fallback or media[i].path not in used:
                    blocks.append(media[i].markdown(used))
            elif isinstance(part, str):
                if part.strip() and not use_fallback:
                    blocks.append(markdown_text(part, meta, members, used))
            elif not use_fallback:
                blocks.append(_json_block(part))
    else:
        blocks.append(markdown_text(_other_content(content), meta, members, used))
    for reference in _result_images(meta):
        asset = Asset(reference_name(reference), locate(members, reference, "image/"), "image/")
        if asset.path not in used:
            blocks.append(asset.markdown(used))
    for asset in attachments:
        if asset.path not in used:
            blocks.append(asset.markdown(used))
    resources.update(used)
    body = "\n\n".join(b for b in blocks if b.strip()) or "(No content)"
    if is_explicit(message):
        return body
    author = message["author"]
    details = [author["role"], author.get("name"), kind, message["id"]]
    heading = "> [!note]- " + " - ".join(d for d in details if d)
    return "\n".join([heading, *(f"> {line}" if line else ">" for line in body.splitlines())])


def _message_timestamp(conversations, message_id, owners):
    for source in owners:
        message = conversations[source]["mapping"][message_id]["message"]
        timestamp = message.get("create_time")
        if timestamp is not None:
            return timestamp
    return None


def _format_timestamp(timestamp):
    if timestamp is None:
        return "Time unavailable"
    local = datetime.fromtimestamp(floor(timestamp))
    hour = local.hour % 12 or 12
    period = "AM" if local.hour < 12 else "PM"
    return f"{local.month}/{local.day}/{local.year}, {hour}:{local:%M:%S} {period}"


def _build_card_forest(raw, roots, operations):
    conversations = raw["conversations"]
    card_roots = []
    cards_by_node = {}
    resources = set()

    def source_key(source):
        time = conversations[source].get("create_time")
        return time is None, time, source

    for parent, node in walk(roots):
        source_ids = node.conversation_ids if isinstance(node, Root) else node.messages
        sources = sorted(source_ids, key=source_key)
        frontmatter = ["---", "sources:"]
        for source in sources:
            title = conversations[source].get("title") or ""
            frontmatter.extend([f"  - conversation_id: {json.dumps(source, ensure_ascii=False)}",
                                f"    title: {json.dumps(title, ensure_ascii=False)}"])
        frontmatter.append("---")
        if isinstance(node, Root):
            representative_id = sources[0]
            timestamp = conversations[representative_id].get("create_time")
            blocks = ["## Conversation root"]
        else:
            messages = list(_ordered_messages(node, sources))
            representative_id, owners = messages[0]
            timestamp = _message_timestamp(conversations, representative_id, owners)
            blocks = ["## You" if isinstance(node, Request) else "## ChatGPT"]
            for message_id, owners in messages:
                source = owners[0]
                message = conversations[source]["mapping"][message_id]["message"]
                blocks.append(_message_body(message, source, raw["members"], resources))
        card = Card(
            kind=node.kind, representative_id=representative_id, representative_timestamp=timestamp,
            text="\n\n".join(["\n".join(frontmatter), _format_timestamp(timestamp), *blocks]),
            incoming_label=operations[node]["type"] if node in operations else None,
        )
        cards_by_node[node] = card
        if parent is None:
            card_roots.append(card)
        else:
            cards_by_node[parent].children.append(card)
    return card_roots, resources


def _sort_card_forest(card_roots):
    def sort_key(card):
        timestamp = card.representative_timestamp
        return timestamp is None, timestamp, card.representative_id

    card_roots.sort(key=sort_key)
    for _, card in walk(card_roots):
        card.children.sort(key=sort_key)


def render(raw, roots, operations):
    card_roots, resources = _build_card_forest(raw, roots, operations)
    _sort_card_forest(card_roots)
    return card_roots, resources
