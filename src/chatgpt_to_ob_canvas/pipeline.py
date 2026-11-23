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


def convert(input_path, output_path, *, mode="text", vault_prefix=""):
    raw = phase_load.load(input_path)
    local_roots = phase_build_turns.build_turns(raw)
    roots = phase_merge.merge(local_roots)
    operations = phase_operations.detect(raw, roots)
    root_sources = phase_render.ordered_root_sources(raw, roots)
    markdown, resources = phase_render.render(raw, roots, root_sources=root_sources)
    positions = phase_layout.layout(roots, markdown)
    canvas, files = phase_canvas.build(roots, operations, markdown, positions,
                                      mode=mode, vault_prefix=vault_prefix, root_sources=root_sources)
    phase_write.write(raw, canvas, files, resources, output_path)
