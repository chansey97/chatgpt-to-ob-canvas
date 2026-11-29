import json
import shutil
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from .assets import check_relative, open_archive, open_member


CANVAS_NAME = "chatgpt-to-ob-canvas.canvas"
LOG_NAME = "chatgpt-to-ob-canvas.log"


def write(raw, canvas, files, resources, output_path, *, warning_lines=None):
    output = Path(output_path)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError(f"Output directory is not empty: {output}")
    path = Path(raw["input_path"])
    with TemporaryDirectory(dir=output) as tmp:
        stage = Path(tmp)
        for name, body in files.items():
            check_relative(name)
            with (stage / name).open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(body)
        with (stage / CANVAS_NAME).open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(canvas, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        if warning_lines is not None:
            with (stage / LOG_NAME).open("x", encoding="utf-8", newline="\n") as stream:
                for line in warning_lines or ("Warnings: 0",):
                    stream.write(line + "\n")
        with open_archive(path) as archive:
            for name in sorted(resources):
                if name not in raw["members"]:
                    raise ValueError(f"Resource is not listed in the input package: {name}")
                check_relative(name)
                with open_member(path, archive, name) as source:
                    target = stage / name
                    if not target.resolve().is_relative_to(stage.resolve()):
                        raise ValueError(f"Resource path is outside the output directory: {name}")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as dest:
                        shutil.copyfileobj(source, dest)

        # Stage inside the empty output directory, then publish the Canvas last.
        # A competing conversion sees the stage and cannot overwrite this one.
        if any(item.resolve() != stage.resolve() for item in output.iterdir()):
            raise ValueError(f"Output directory is not empty: {output}")
        with ExitStack() as rollback:
            for item in sorted(stage.iterdir(), key=lambda p: p.name == CANVAS_NAME):
                destination = output / item.name
                item.rename(destination)
                rollback.callback(destination.rename, item)
            rollback.pop_all()
