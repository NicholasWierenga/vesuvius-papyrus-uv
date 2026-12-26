"""Four separated planar patches and their analytic metric-grid imports.

Put the B10-uv source directory on sys.path. No external importer is invoked.
Only the rectangular, integer-translation fixtures below use this closed form.
"""

import json
from pathlib import Path

import numpy as np
import tifffile

# Left edges in the edited metric chart. The first and last never move.
LEFT = {
    "none": (0, 80, 160, 240),
    "gap6": (0, 81, 127, 240),
    "gap2": (0, 81, 123, 240),
}


def _grid(path, xyz, scale):
    path.mkdir()
    valid = xyz[xyz[..., 2] > 0]
    meta = dict(
        format="tifxyz",
        type="seg",
        scale=[scale, scale],
        uuid=path.stem,
        bbox=[valid.min(axis=0).tolist(), valid.max(axis=0).tolist()],
    )
    (path / "meta.json").write_text(json.dumps(meta, sort_keys=True), encoding="ascii")
    for name, values in zip("xyz", xyz.transpose(2, 0, 1)):
        tifffile.imwrite(path / (name + ".tif"), values, metadata=None)


def _source():
    xyz = np.full((3, 15, 3), -1, np.float32)
    for k in range(4):
        # Three live columns, one empty column, then the next component.
        patch = xyz[:, 4 * k : 4 * k + 3]
        patch[..., 0] = 100 + 580 * k + np.arange(3) * 20
        patch[..., 1] = [[100], [120], [140]]
        patch[..., 2] = 500
    return xyz


def _analytic(left):
    # In these native rectangular imports, include left and bottom edges,
    # exclude right and top. All vertices land exactly on the subpixel grid.
    v, u = np.mgrid[0:41:4, 0:281:4]
    xyz = np.full((*u.shape, 3), -1, np.float32)
    for k, edge in enumerate(left):
        local = u - edge
        inside = (local >= 0) & (local < 40) & (v > 0)
        xyz[inside, 0] = 100 + 580 * k + local[inside]
        xyz[inside, 1] = 100 + v[inside]
        xyz[inside, 2] = 500
    return xyz


def _translate(obj, edit, left):
    # Change texture U only. Preserve all vertex, normal and face records.
    with obj.open(encoding="ascii") as src, edit.open("x", encoding="ascii", newline="\n") as dst:
        for line in src:
            if line.startswith("vt "):
                _, u, v = line.split()
                island, local = divmod(float(u), 80)
                if island not in range(4) or local not in (0, 20, 40):
                    raise ValueError("unexpected source texture coordinate")
                line = f"vt {left[int(island)] + int(local)} {v}\n"
            dst.write(line)


def make(root, case):
    """Create root/case once. Return source, restored folder and analytic grid."""
    import papyrus_uv

    if case not in LEFT:
        raise ValueError("expected none, gap6 or gap2")
    folder = Path(root) / case
    folder.mkdir(parents=True)
    source, prepared = folder / "source.tifxyz", folder / "prepared"
    edit, restored = folder / "edited.obj", folder / "restored"
    returned = folder / "returned.tifxyz"
    _grid(source, _source(), 0.05)
    _, pin = papyrus_uv.deliver(prepared, source, step=8)
    _translate(prepared / "surface.obj", edit, LEFT[case])
    papyrus_uv.deliver(
        restored,
        source,
        receipt=prepared / "receipt.json",
        pin=pin,
        edited=edit,
        edited_sha256=papyrus_uv.digest(edit),
    )
    _grid(returned, _analytic(LEFT[case]), 0.25)
    return source, restored, returned
