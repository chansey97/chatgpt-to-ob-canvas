import argparse
import io
import sys
from zipfile import BadZipFile

from . import __version__
from .pipeline import convert


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors=stream.errors)

    parser = argparse.ArgumentParser(
        prog="chatgpt-to-ob-canvas", description="Convert ChatGPT Exporter conversations to an Obsidian Canvas file."
    )
    parser.add_argument("input", metavar="INPUT", help="Export ZIP file or extracted directory")
    parser.add_argument("-o", "--output", default="output", help="New or empty output directory (default: %(default)s)")
    parser.add_argument("--mode", choices=("text", "file"), default="text",
                        help="Embed card text or write a Markdown file for each card (default: %(default)s)")
    parser.add_argument("--vault-prefix", default="", metavar="PATH",
                        help="Path to the output directory relative to the vault root")
    parser.add_argument("--write-log", action="store_true",
                        help="Save warnings to chatgpt-to-ob-canvas.log next to the canvas (off by default)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)
    try:
        convert(args.input, args.output, mode=args.mode, vault_prefix=args.vault_prefix,
                write_log=args.write_log)
    except (OSError, ValueError, KeyError, BadZipFile) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
    return 0
