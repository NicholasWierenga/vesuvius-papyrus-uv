"""One disposable headless Blender process, one direct OBJ edit and export.

Use --background --factory-startup --disable-autoexec --python-exit-code 1
--python blender_edit.py -- --input ... --output ... --receipt ...
--profile defaults|metric --edit shear|identity|flip|move|merge|seam|reorder.
With standalone bpy, run the same Python file and omit the separator.
Use fresh local output names and trusted input. Never run inside an open project.
"""
from argparse import ArgumentParser
from array import array
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys
from time import perf_counter

EDITS = ("identity", "shear", "flip", "move", "merge", "seam", "reorder")
AXES = dict(forward_axis="Y", up_axis="Z", global_scale=1.0)
READER = dict(AXES, clamp_size=0.0, use_split_objects=False, use_split_groups=False)
WRITER = dict(AXES, export_uv=True, export_selected_objects=False, export_normals=False,
              export_materials=False, apply_modifiers=False, export_triangulated_mesh=False)


def require(condition, why):
    if not condition:
        raise ValueError(why)


def settings(op, given):
    """Report stock RNA defaults with explicit arguments substituted, excluding paths."""
    result = {}
    for p in op.get_rna_type().properties:
        key = p.identifier
        if key in ("filepath", "directory", "filename", "files", "rna_type", "sort_method"):
            continue
        if p.type not in ("BOOLEAN", "INT", "FLOAT", "STRING", "ENUM"):
            continue
        if getattr(p, "is_array", False):
            continue
        value = given[key] if key in given else getattr(p, "default", None)
        if isinstance(value, (str, bool, int, float)):
            result[key] = value
    require(not given.keys() - result.keys(), "Unsupported Blender operator options")
    return result


def local_only(path):
    # The launcher already checks trusted, stationary local inputs. Block explicit
    # remote paths and external OBJ directives here as a second line of defense.
    text = str(path).replace(chr(92), "/")
    require(not text.startswith("//") and "://" not in text, "Use local paths only")


def no_dependencies(path):
    require(not os.path.lexists(path.with_suffix(".mtl")), "Adjacent material file")
    blocked = (b"mtllib", b"usemtl", b"maplib", b"usemap", b"shadow_obj",
               b"trace_obj", b"include", b"call", b"csh")
    with path.open("rb") as stream:
        for line in stream:
            if line[:1] in (b"v", b"f", b"#"):
                continue
            if line.removeprefix(bytes.fromhex("efbbbf")).lstrip()[:10].lower().startswith(blocked):
                raise ValueError("External OBJ material or file directive")


def read_items(items, field, width, code="f"):
    buffer = array(code, [0]) * (len(items) * width)
    if buffer:
        items.foreach_get(field, buffer)
    return buffer


def uv_field(mesh):
    layer = mesh.uv_layers.active
    require(layer is not None, "Mesh lacks an active UV layer")
    if hasattr(layer, "uv"):
        return layer.uv, "vector"
    return layer.data, "uv"


def bounds(values, width):
    view = memoryview(values)
    return dict(min=[min(view[k::width]) for k in range(width)],
                max=[max(view[k::width]) for k in range(width)])


def summarize(obj):
    mesh = obj.data
    require(mesh.vertices and mesh.polygons and mesh.loops, "Empty mesh")
    arity = Counter(read_items(mesh.polygons, "loop_total", 1, "i"))
    vertex = read_items(mesh.loops, "vertex_index", 1, "i")
    used = bytearray(len(mesh.vertices))
    for v in vertex:
        used[v] = 1
    digest = sha256(vertex)
    del vertex
    digest.update(read_items(mesh.polygons, "loop_total", 1, "i"))
    coords = read_items(mesh.vertices, "co", 3)
    xyz = bounds(coords, 3)
    digest.update(coords)
    del coords
    values, attr = uv_field(mesh)
    require(len(values) == len(mesh.loops), "Incomplete corner UV layer")
    uv = read_items(values, attr, 2)
    report = dict(vertices=len(mesh.vertices), used_vertices=used.count(1),
                  faces=len(mesh.polygons), edges=len(mesh.edges),
                  corners=len(mesh.loops), arity=dict(arity), uv_layers=len(mesh.uv_layers),
                  xyz_local=xyz, uv=bounds(uv, 2),
                  object_matrix=[list(r) for r in obj.matrix_world])
    # Compare only within this Blender session, before any export serialization.
    return report, digest.digest(), sha256(uv).digest()


def shear(values):
    """OBJ metric coordinates. Each source row spans 20 texture units."""
    changed = 0
    for i in range(0, len(values), 2):
        u, v = values[i], values[i+1]
        require(math.isfinite(u) and math.isfinite(v), "Nonfinite UV")
        phase = v % 2560.0
        values[i] = u + min(phase, 2560.0 - phase) / 5.0
        changed += values[i] != u
    return changed


def edit_uv(mesh):
    items, field = uv_field(mesh)
    uv = read_items(items, field, 2)
    changed = shear(uv)
    expected = sha256(uv).digest()
    items.foreach_set(field, uv)
    mesh.update()
    return changed, expected


def special(mesh, action):
    """One intentional change after the per-corner edit, within Blender."""
    face = mesh.polygons[0]
    if action == "flip":
        face.flip()
    elif action == "move":
        mesh.vertices[face.vertices[0]].co.x += 0.25
    elif action == "seam":
        seen = bytearray(len(mesh.vertices))
        for i, loop in enumerate(mesh.loops):
            v = loop.vertex_index
            if seen[v]:
                items, field = uv_field(mesh)
                uv = read_items(items, field, 2)
                uv[2*i] += 4.0
                items.foreach_set(field, uv)
                break
            seen[v] = 1
        else:
            raise ValueError("No shared vertex for a seam control")
    elif action in ("merge", "reorder"):
        import bmesh
        bm = bmesh.new()
        try:
            bm.from_mesh(mesh)
            bm.verts.ensure_lookup_table()
            if action == "merge":
                a, b = face.vertices[:2]
                bmesh.ops.weld_verts(bm, targetmap={bm.verts[b]: bm.verts[a]})
            else:
                bm.verts.index_update()
                bm.verts.sort(key=lambda v: -v.index)
                bm.verts.index_update()
            bm.to_mesh(mesh)
        finally:
            bm.free()
    else:
        raise ValueError("Unknown control")
    mesh.update()


def run(args, result):
    import bpy

    result["background"] = bool(bpy.app.background)
    require(result["background"] and not bpy.data.filepath, "Requires fresh headless Blender")
    result["version"] = bpy.app.version_string
    build = bpy.app.build_hash
    result["build"] = build.decode("ascii", errors="replace") if isinstance(build, bytes) else str(build)
    require("FINISHED" in bpy.ops.wm.read_factory_settings(use_empty=True),
            "Cannot obtain clean startup scene")
    preferences = bpy.context.preferences
    preferences.filepaths.use_scripts_auto_execute = False
    result["autoexec"] = preferences.filepaths.use_scripts_auto_execute
    require(not result["autoexec"], "Disable automatic scripts")
    if hasattr(preferences.system, "use_online_access"):
        preferences.system.use_online_access = False
    result["online_preference"] = getattr(preferences.system, "use_online_access", None)
    result["online_access"] = getattr(bpy.app, "online_access", None)
    require(not result["online_preference"] and not result["online_access"],
            "Disable Blender online access")
    scene = bpy.context.scene
    require(not list(scene.objects), "Startup scene was not empty")
    result["units"] = dict(system=scene.unit_settings.system, scale=scene.unit_settings.scale_length)
    importer = bpy.ops.wm.obj_import
    exporter = bpy.ops.wm.obj_export
    reader = READER if args.profile == "metric" else {}
    writer = WRITER if args.profile == "metric" else {}
    result.update(import_settings=settings(importer, reader), export_settings=settings(exporter, writer))
    result["phase"] = "import"
    start = perf_counter()
    require("FINISHED" in importer(filepath=str(args.input), **reader), "OBJ import did not finish")
    result["seconds"]["import"] = perf_counter() - start
    objects = list(bpy.context.scene.objects)
    result["objects"] = len(objects)
    require(objects and all(o.type == "MESH" for o in objects), "Expected mesh objects only")
    require(len({o.data.as_pointer() for o in objects}) == len(objects), "Shared mesh data")
    if args.profile == "metric":
        require(len(objects) == 1, "Unsplit import did not yield one mesh")
    result["phase"] = "inspect"
    before = [summarize(o) for o in objects]
    result["before"] = [m[0] for m in before]
    result["phase"] = "edit"
    start = perf_counter()
    corrections = [edit_uv(o.data) for o in objects] if args.edit != "identity" else []
    result["sheared_corners"] = sum(c[0] for c in corrections)
    if args.edit not in ("identity", "shear"):
        special(objects[0].data, args.edit)
    bpy.context.view_layer.update()
    result["seconds"]["edit"] = perf_counter() - start
    result["phase"] = "validate"
    after = [summarize(o) for o in objects]
    result["after"] = [m[0] for m in after]
    same = all(a[1] == b[1] for a, b in zip(before, after))
    result["indexed_xyz_faces_unchanged"] = same
    if args.edit in ("identity", "shear", "seam"):
        require(same, "Geometry or face references changed during UV-only edit")
    if args.edit in ("identity", "shear"):
        expected = [m[2] for m in before] if not corrections else [c[1] for c in corrections]
        require(expected == [m[2] for m in after], "Corner UV write-back mismatch")
    elif args.edit == "seam":
        require(corrections[0][1] != after[0][2], "Seam control had no effect")
    else:
        require(not same, "Requested geometry or order control had no effect")
    result["phase"] = "export"
    start = perf_counter()
    require("FINISHED" in exporter(filepath=str(args.output), **writer), "OBJ export did not finish")
    result["seconds"]["export"] = perf_counter() - start
    require(args.output.is_file() and args.output.stat().st_size > 0, "Missing OBJ output")
    result["obj_bytes"] = args.output.stat().st_size
    mtl = args.output.with_suffix(".mtl")
    result["mtl_bytes"] = mtl.stat().st_size if mtl.is_file() else 0
    result.update(ok=True, phase="done")


def main(argv):
    p = ArgumentParser(allow_abbrev=False)
    for name in ("input", "output", "receipt"):
        p.add_argument("--"+name, type=Path, required=True)
    p.add_argument("--profile", choices=("defaults", "metric"), default="defaults")
    p.add_argument("--edit", choices=EDITS, default="shear")
    args = p.parse_args(argv)
    start = perf_counter()
    result = dict(ok=False, phase="paths", edit=args.edit, profile=args.profile,
                  input=args.input.name, output=args.output.name, seconds={})
    try:
        for path in (args.input, args.output, args.receipt):
            local_only(path)
        args.input = args.input.resolve(strict=True)
        local_only(args.input)
        args.output = args.output.absolute()
        require(args.input.is_file() and args.input.suffix.lower() == ".obj", "Expected OBJ input")
        require(args.output.suffix == ".obj" and args.output.parent.is_dir(), "Expected fresh .obj")
        require(args.receipt.suffix.lower() == ".json" and args.receipt.parent.is_dir(),
                "Expected fresh .json")
        require(not any(os.path.lexists(f) for f in
                        (args.output, args.receipt, args.output.with_suffix(".mtl"))),
                "Output or sidecar already exists")
        result["input_bytes"] = args.input.stat().st_size
        no_dependencies(args.input)
        result["phase"] = "startup"
        run(args, result)
    except Exception as exc:
        # The launcher's private stderr retains the traceback and local paths.
        result["error_type"] = type(exc).__name__
        result["reason"] = str(exc) if isinstance(exc, ValueError) and not any(
            sep in str(exc) for sep in ("/", "\\")) else "See launcher stderr"
        raise
    finally:
        result["seconds"]["total"] = perf_counter() - start
        local_only(args.receipt)
        try:
            payload = json.dumps(result, indent=2, sort_keys=True, allow_nan=False)
        except (ValueError, TypeError):
            payload = json.dumps(dict(ok=False, phase="receipt", reason="Invalid metrics"))
            with args.receipt.open("x", encoding="utf8") as f:
                f.write(payload + "\n")
            raise
        with args.receipt.open("x", encoding="utf8") as f:
            f.write(payload + "\n")


if __name__ == "__main__":
    def no_network(event, _args):
        if event in ("socket.connect","socket.getaddrinfo","socket.bind"):
            raise RuntimeError("This synthetic editor run must stay offline")
    sys.addaudithook(no_network)
    arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    main(arguments)
