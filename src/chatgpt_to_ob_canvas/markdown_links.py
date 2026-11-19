"""Recognize Markdown links without interpreting examples inside code."""

import re

from .assets import Asset, locate, reference_name


# Accept angle-bracket destinations, escaped punctuation and parentheses in filenames.
_LABEL = r"(?P<image>!)?\[(?P<label>(?:\\.|[^\\\[\]\n]|\[[^\]\n]*\])*)\]"
_DEST = r'''[ \t]*(?:<(?P<angle>[^>\n]*)>|(?P<path>(?:\\.|[^\\()\r\n]|\((?:\\.|[^\\()\r\n])*\))*?))
    (?P<title>[ \t]+(?:"[^"\n]*"|'[^'\n]*'|\([^()\n]*\)))?[ \t]*'''
LINK = re.compile(_LABEL + r"\(" + _DEST + r"\)", re.VERBOSE)
_DEFINITION = re.compile(r"^[ ]{0,3}\[(?P<id>[^\]\n]+)\]:" + _DEST + "$", re.MULTILINE | re.VERBOSE)
_REFERENCE = re.compile(_LABEL + r"(?:\[(?P<id>[^\]\n]*)\])?(?![\[(:])")
_FENCE = re.compile(r"^(?: {0,3}>[ \t]?)* {0,3}(`{3,}|~{3,})")
_CALLOUT = re.compile(r"^> \[![\w-]+\]-[ \t]*")
_INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`)[\s\S]*?(?<!`)\1(?!`)")


def _inline_segments(lines):
    text = "".join(lines)
    start = 0
    for match in _INLINE_CODE.finditer(text):
        yield False, text[start:match.start()]
        yield True, match[0]
        start = match.end()
    yield False, text[start:]


def segments(markdown, *, fold_callouts=False):
    """Yield (is_code, text), preserving delimiters and original whitespace."""
    prose = []
    fence = ""
    folded = False
    for line in markdown.splitlines(keepends=True):
        if fold_callouts and not fence:
            title = _CALLOUT.match(line)
            if title:
                line = line[title.end():]
                folded = True
            elif folded and line.startswith(">"):
                continue
            else:
                folded = False
        marker = _FENCE.match(line)
        if fence:
            yield True, line
            if marker and marker[1].startswith(fence) and not line[marker.end():].strip():
                fence = ""
        elif marker or line.startswith(("    ", "\t")):
            yield from _inline_segments(prose)
            prose.clear()
            yield True, line
            if marker:
                fence = marker[1]
        else:
            prose.append(line)
    yield from _inline_segments(prose)


def _asset_link(label, image, destination, members, used):
    url = destination["angle"] if destination["angle"] is not None else destination["path"]
    url = re.sub(r"\\([\\()\[\]])", r"\1", url)
    if not url or url.startswith(("#", "//")):
        return None
    local_schemes = ("sandbox:", "sediment://", "file-service://")
    if re.match(r"^[a-z][\w+.-]*:", url, re.I) and not url.startswith(local_schemes):
        return None
    path, hash_mark, fragment = url.partition("#")
    path = path.partition("?")[0]
    mime = "image/" if image else ""
    asset = Asset(reference_name(path), locate(members, path, mime), mime)
    return asset.markdown(used, label=label, fragment=hash_mark + fragment, title=destination["title"] or "")


def _restore_math(match, original):
    # The exporter sometimes escapes math in fallbackMarkdown (R08).
    equation = re.sub(r"\\([\\$^_*{}\[\]()|.+-])", r"\1", match[0])
    return equation if equation in original else match[0]


def markdown_text(text, metadata, members, used, original=""):
    chunks = list(segments(text))
    definitions = {}
    for code, chunk in chunks:
        if not code:
            for match in _DEFINITION.finditer(chunk):
                definitions.setdefault(match["id"].casefold(), match)
    filenames = {a.get("id"): a.get("name") for a in metadata.get("attachments") or [] if a.get("id")}
    citations = {}
    for ref in metadata.get("content_references") or []:
        if ref.get("type") in {"file", "file_citation"} and ref.get("matched_text"):
            name = ref.get("name") or ref.get("file_name") or filenames.get(ref.get("file_id"))
            if name:
                citations[ref["matched_text"]] = name

    def replace_reference(match):
        key = (match["id"] or match["label"]).casefold()
        if key in definitions:
            link = _asset_link(match["label"], match["image"], definitions[key], members, used)
            if link is not None:
                return link
        return match[0]

    def prose(chunk):
        if original and r"\$" in chunk:
            chunk = re.sub(r"(?P<fence>\\\$\\\$|\\\$)(?!\\\$).*?(?P=fence)(?!\\\$)",
                           lambda m: _restore_math(m, original), chunk, flags=re.DOTALL)
        for marker, name in citations.items():
            chunk = chunk.replace(marker, name)
        return _REFERENCE.sub(replace_reference, chunk) if definitions else chunk

    result = []
    for code, chunk in chunks:
        if code:
            result.append(chunk)
            continue
        start = 0
        for match in LINK.finditer(chunk):
            result.append(prose(chunk[start:match.start()]))
            link = _asset_link(match["label"], match["image"], match, members, used)
            result.append(match[0] if link is None else link)
            start = match.end()
        result.append(prose(chunk[start:]))
    return "".join(result)
