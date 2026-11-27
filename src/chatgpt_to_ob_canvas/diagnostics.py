import sys


def report_warning(message: str, warning_lines: list[str] | None) -> None:
    line = f"WARNING {message}"
    print(line, file=sys.stderr, flush=True)
    if warning_lines is not None:
        warning_lines.append(line)
