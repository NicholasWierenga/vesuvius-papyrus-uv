"""Synthetic-only regression. Add B10-uv to the Python path before running."""

from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import tifffile

if __package__:
    from .fixtures import make
else:
    from fixtures import make


def _components(cells):
    pending = set(zip(*np.where(cells)))
    count = 0
    while pending:
        count += 1
        stack = [pending.pop()]
        while stack:
            i, j = stack.pop()
            for point in [(i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)]:
                if point in pending:
                    pending.remove(point)
                    stack.append(point)
    return count


def _measure(path):
    xyz = np.stack([tifffile.imread(path / f"{axis}.tif") for axis in "xyz"], axis=-1)
    good = np.all(xyz >= 0, axis=2)
    assert good.shape == (11, 71)
    edges = good[:, :-1] & good[:, 1:]
    cells = edges[1:] & edges[:-1]
    jump = np.linalg.norm(np.diff(xyz, axis=1), axis=-1)
    # Synthetic islands occupy [100+580*k, 140+580*k] in physical x.
    owner = (xyz[..., 0] - 100) // 580
    corners = np.lib.stride_tricks.sliding_window_view(owner, (2, 2))
    mixed = cells & (np.ptp(corners, axis=(2, 3)) > 0)
    return tuple(map(int, (good.sum(), cells.sum(), _components(cells), mixed.sum()))) + (
        float(jump[edges].max()),
    )


def test_islands():
    with TemporaryDirectory() as root:
        for case, expected in [
            ("none", (400, 324, 4, 0, 4)),
            ("gap6", (400, 324, 4, 0, 4)),
            ("gap2", (400, 333, 3, 9, 542)),
        ]:
            _, _, path = make(Path(root), case)
            actual = _measure(path)
            print(case, actual)
            assert actual == expected


if __name__ == "__main__":
    test_islands()
