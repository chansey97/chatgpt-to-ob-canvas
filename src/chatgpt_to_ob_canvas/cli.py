import argparse
from zipfile import BadZipFile

from . import __version__
from .pipeline import convert


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="chatgpt-to-ob-canvas", description="将 ChatGPT Exporter 对话导出为 Obsidian Canvas。"
    )
    parser.add_argument("input", metavar="INPUT", help="导出 ZIP 或其解压目录")
    parser.add_argument("-o", "--output", default="output", help="新建或空输出目录（默认 output）")
    parser.add_argument("--mode", choices=("text", "file"), default="text",
                        help="内嵌文本或独立 Markdown 文件（默认 text）")
    parser.add_argument("--vault-prefix", default="", metavar="PATH", help="输出目录在 Vault 中的相对路径")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)
    try:
        convert(args.input, args.output, mode=args.mode, vault_prefix=args.vault_prefix)
    except (OSError, ValueError, KeyError, BadZipFile) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
    return 0
