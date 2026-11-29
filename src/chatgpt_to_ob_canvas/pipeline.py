from . import (
    phase_build_turns,
    phase_canvas,
    phase_layout,
    phase_load,
    phase_merge,
    phase_operations,
    phase_render,
    phase_write,
)


def convert(input_path, output_path, *, mode="text", vault_prefix="", write_log=False):
    warning_lines = [] if write_log else None
    raw = phase_load.load(input_path)
    local_roots = phase_build_turns.build_turns(raw, warning_lines=warning_lines)
    roots = phase_merge.merge(local_roots)
    operations = phase_operations.detect(raw, roots)
    card_roots, resources = phase_render.render(raw, roots, operations, warning_lines=warning_lines)
    positions = phase_layout.layout(card_roots)
    canvas, files = phase_canvas.build(card_roots, positions, mode=mode, vault_prefix=vault_prefix)
    phase_write.write(raw, canvas, files, resources, output_path, warning_lines=warning_lines)
