import mimetypes
import os
import re
from collections import Counter
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import quote, unquote
from zipfile import ZipFile

from .diagnostics import report_warning


def check_member_name(name: str):
    """Check a package-relative name. ZIP keys can contain timestamp colons."""
    parts = name.split("/")
    if any(part in {"", ".", ".."} for part in parts) or "\\" in name or PureWindowsPath(name).drive:
        raise ValueError(f"Invalid package-relative path: {name!r}")


def check_relative(name: str):
    """Accept a package path that will also be used as a local filename or vault path."""
    check_member_name(name)
    if ":" in name or (os.name == "nt" and any(_reserved(part) for part in name.split("/"))):
        raise ValueError(f"Invalid local path: {name!r}")


def _reserved(part):
    if hasattr(os.path, "isreserved"):
        return os.path.isreserved(part)
    return part.endswith((".", " ")) or PureWindowsPath(part).is_reserved()


def open_archive(path: Path):
    return nullcontext(None) if path.is_dir() else ZipFile(path)


def open_member(path: Path, archive: ZipFile | None, name: str):
    if archive is None and os.name == "nt":
        check_relative(name)
    else:
        check_member_name(name)
    if archive is not None:
        return archive.open(name)
    member = path / name
    if not member.resolve().is_relative_to(path.resolve()):
        raise ValueError(f"File is outside the input directory: {name}")
    return member.open("rb")


def mime_type(name):
    return mimetypes.guess_type(name, strict=False)[0] or ""


def locate(members, reference, mime="", file_id=None):
    """Return all plausible package paths. Callers may link only a unique match."""
    path = reference
    sandbox = path.startswith(("sandbox:/mnt/data/", "/mnt/data/"))
    for prefix in ("sandbox:/mnt/data/", "/mnt/data/", "sediment://", "file-service://"):
        if path.startswith(prefix):
            path = path[len(prefix):]
            if prefix in {"sediment://", "file-service://"}:
                file_id = path
            break
    explicit = "/" in path
    path = path.removeprefix("./")
    if path not in members:
        path = unquote(path)
    if ".." in path.split("/") or "\\" in path or ":" in path or path.startswith("/"):
        return set()

    def compatible(member):
        if not mime or mime == "application/octet-stream":
            return True
        actual = mime_type(member)
        return actual.startswith(mime) if mime.endswith("/") else actual == mime

    if explicit or "/" in path:
        if path in members:
            return {path}
        if not sandbox:
            return set()
        path = PurePosixPath(path).name
    named = {m for m in members if PurePosixPath(m).name == path and compatible(m)}
    if not file_id and path.startswith(("file-", "file_")) and "." not in path:
        file_id = path
    if len(named) == 1 or not file_id:
        return named
    token = re.compile(r"(?<![a-zA-Z0-9])" + re.escape(file_id) + r"(?![a-zA-Z0-9])")
    by_id = {m for m in named or members if token.search(PurePosixPath(m).name) and compatible(m)}
    return by_id or named


@dataclass
class Asset:
    name: str
    candidates: set[str]
    mime: str = ""
    ambiguous: bool = False

    @property
    def path(self):
        if len(self.candidates) == 1 and not self.ambiguous:
            return next(iter(self.candidates))
        return None

    def markdown(self, used, *, label=None, fragment="", title=""):
        name = re.sub(r"([\\\[\]])", r"\\\1", self.name)
        if label is None:
            label = name
        if self.path is None:
            if self.ambiguous or len(self.candidates) > 1:
                reason = "no unique match for the original file"
            else:
                reason = "original file not included in the export"
            display = label if name in label else f"{label} {name}".strip()
            return f"{display} ({reason})"
        used.add(self.path)
        is_image = self.mime.startswith("image/") or mime_type(self.path).startswith("image/")
        embed = "!" if is_image else ""
        return f"{embed}[{label}]({quote(self.path, safe='/')}{fragment}{title})"


def media_pointer(part):
    if not isinstance(part, dict):
        return None
    pointer = part.get("asset_pointer") or part.get("audio_asset_pointer")
    if isinstance(pointer, dict):
        return media_pointer(pointer)
    return pointer if isinstance(pointer, str) and pointer else None


def _media_mime(part, reference):
    declared = part.get("mime_type")
    if declared:
        return declared
    inferred = mime_type(reference)
    for family in ("image", "audio"):
        if family in part.get("content_type", ""):
            return inferred if inferred.startswith(family + "/") else family + "/"
    return inferred


def reference_name(reference):
    if reference.startswith("data:"):
        return "Embedded media"
    return unquote(reference).rsplit("/", 1)[-1]


def _same_image(attachment, part, mime):
    attachment_mime = attachment.get("mime_type") or mime_type(attachment.get("name", ""))
    if not mime.startswith("image/") or attachment_mime != mime:
        return False
    return all(attachment.get(a) is not None and attachment[a] == part.get(b)
               for a, b in (("size", "size_bytes"), ("width", "width"), ("height", "height")))


def message_assets(members, parts, attachments, source, message_id, warning_lines=None):
    """Pair attachment names with in-place media, leaving unpaired declarations to append."""
    media = {}
    media_types = {}
    for i, part in enumerate(parts):
        reference = media_pointer(part)
        if reference:
            mime = _media_mime(part, reference)
            media[i] = Asset(reference_name(reference), locate(members, reference, mime), mime)
            if mime.endswith("/") and media[i].path:
                mime = mime_type(media[i].path) or mime
            media_types[i] = mime

    declared = []
    matches = []
    for attachment in attachments:
        name = attachment.get("name") or attachment.get("id") or "Attachment"
        reference = attachment.get("asset_pointer") or attachment.get("path") or name
        mime = attachment.get("mime_type") or mime_type(name)
        asset = Asset(name, locate(members, reference, mime, attachment.get("id")), mime)
        declared.append(asset)
        direct = []
        for i, item in media.items():
            if item.path and asset.candidates:
                if item.path in asset.candidates:
                    direct.append(i)
            elif item.name in (name, attachment.get("id")):
                if not mime or not media_types[i] or mime.startswith(media_types[i]):
                    direct.append(i)
        if direct or asset.path:
            matches.append((direct, False))
        else:
            inferred = [i for i in media if _same_image(attachment, parts[i], media_types[i])]
            matches.append((inferred, True))

    match_counts = Counter(i for indices, _ in matches for i in indices)
    remaining = []
    for asset, (indices, inferred) in zip(declared, matches):
        if len(indices) == 1:
            i = indices[0]
            path = asset.path or media[i].path
            if match_counts[i] == 1 and (path or not inferred):
                if inferred:
                    report_warning(
                        f"{source} / {message_id}: matched {asset.name} to {path} "
                        "by image type, size in bytes, width, and height",
                        warning_lines,
                    )
                media[i] = Asset(asset.name, {path} if path else asset.candidates | media[i].candidates,
                                 asset.mime or media[i].mime)
                continue
        if indices and not asset.path:
            asset.ambiguous = len(indices) > 1 or match_counts[indices[0]] > 1
        remaining.append(asset)
    return media, remaining
