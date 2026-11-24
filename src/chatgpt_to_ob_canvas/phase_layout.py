import unicodedata

from .markdown_links import LINK, segments
from .model import Root, walk


WIDTH = 640


def _card_height(markdown):
    if markdown.startswith("---\n"):
        _, separator, body = markdown[4:].partition("\n---\n")
        if separator:
            markdown = body.lstrip("\n")
    images = 0

    def displayed(match):
        nonlocal images
        if match["image"]:
            images += 1
            return " "
        return match["label"]

    text = "".join(chunk if code else LINK.sub(displayed, chunk)
                   for code, chunk in segments(markdown, fold_callouts=True))
    lines = 0
    for line in text.splitlines():
        units = sum(2 if unicodedata.east_asian_width(c) in {"W", "F"} else 1 for c in line.expandtabs(4))
        lines += max(1, (units + 71) // 72)
    return max(260, min(1200, 100 + lines * 22 + images * 340))


def layout(roots, cards):
    positions = {}
    x = 0
    for parent, node in walk(roots):
        if parent is None:
            y = 0
        else:
            if isinstance(parent, Root) and x:
                x += 220 - 80  # Keep 220 px between initial request subtrees.
            above = positions[parent]
            y = above["y"] + above["height"] + 140
        positions[node] = {"x": x, "y": y, "width": WIDTH, "height": _card_height(cards[node]["text"])}
        if not node.children:
            x += WIDTH + 80

    # Leaf columns keep entire sibling subtrees disjoint even for unequal card heights.
    for node in reversed(positions):
        if node.children:
            child_x = [positions[child]["x"] for child in node.children]
            positions[node]["x"] = (min(child_x) + max(child_x)) // 2
    return positions
