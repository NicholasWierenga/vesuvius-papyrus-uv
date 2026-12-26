"""Local helper, executed separately to measure memory and latency of preparation."""
import sys
from pathlib import Path

release, mode, source, out = sys.argv[1:]
sys.path.insert(0, release)
import patchobj as io

if mode == "stock":
    mesh = io.pruned(io.read(Path(source)))
    io.write(Path(out), mesh.points, mesh.vt, mesh.faces)
else:
    xyz, live, scale, _ = io.load_surface(Path(source))
    uv, faces = io.full_grid(live)
    tex = io.metric(uv, scale)
    if mode == "formula":
        tex[:, 0] -= tex[:, 1] / 16
    else:
        io.require(mode == "full", "unknown preparation")
    io.write(Path(out), io.sample(xyz, uv), tex, faces)
