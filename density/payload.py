"""Compare existing papyrus_uv.py preparations from one source, without writing files.

Usage: python payload.py PREP2 PREP4 PREP8 [--budget-bytes N] [--json]

Minimum = surface.obj + receipt.json. Staged = all regular files in that
directory tree. Budgets use logical bytes. A smaller step can cost more or
less on a particular grid. File size does not estimate edit accuracy.
"""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import stat


CORE = ("surface.obj", "receipt.json")
PLANES = {"x.tif", "y.tif", "z.tif", "meta.json"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def kind(p):
    st = p.lstat()
    linked = getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    require(not linked and not stat.S_ISLNK(st.st_mode), f"Linked entry refused: {p}")
    return st.st_mode


def measure(root, p):
    """Read once. Only the small JSON receipt needs to stay in memory."""
    require(stat.S_ISREG(kind(p)), f"Expected a regular file: {p}")
    name = p.relative_to(root).as_posix()
    receipt = bytearray() if name == CORE[1] else None
    h, size = sha256(), 0
    with p.open("rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
            size += len(block)
            if receipt is not None:
                require(size <= 1 << 20, "Preparation receipt exceeds 1 MiB")
                receipt.extend(block)
    return dict(name=name, bytes=size, sha256=h.hexdigest()), receipt


def inventory(root):
    require(stat.S_ISDIR(kind(root)), f"Expected preparation directory: {root}")
    require(set(CORE) <= {p.name for p in root.iterdir()}, "Expected surface.obj and receipt.json")
    # Validate the preparation before opening any optional files.
    proof, data = measure(root, root / CORE[1])
    doc = json.loads(data)
    require(isinstance(doc, dict) and doc.get("format") == "papyrus-uv-edit/1"
            and "edited_sha256" not in doc and "receipt_sha256" not in doc,
            f"Expected a prepare receipt, not a restored mesh: {root}")
    require(all(type(doc.get(k)) is int and doc[k] > 0 for k in ("step","vertices","faces","complete"))
            and doc["step"] <= 64, "Invalid step or geometry counts")
    source = doc.get("source")
    require(isinstance(source, dict) and set(source) in (PLANES, PLANES | {"mask.tif"})
            and all(isinstance(h, str) and re.fullmatch("[a-f0-9]{64}", h) for h in source.values()),
            "Invalid source file identities")
    for key in ("shape", "scale"):
        a = doc.get(key)
        require(isinstance(a, list) and len(a) == 2 and all(
            (type(x) is int and x >= 2) if key == "shape" else
            (type(x) in (float,int) and math.isfinite(x) and x > 0) for x in a),
            f"Invalid {key}")
    obj, _ = measure(root, root / CORE[0])
    require(obj["bytes"] and obj["sha256"] == doc.get("obj_sha256"),
            f"surface.obj differs from receipt or is empty: {root}")
    files = [obj, proof]
    pending = [root]
    while pending:
        parent = pending.pop()
        for p in sorted(parent.iterdir()):
            if parent == root and p.name in CORE:
                continue
            if stat.S_ISDIR(kind(p)):
                pending.append(p)
            else:
                files.append(measure(root, p)[0])
    return doc, sorted(files, key=lambda r: r["name"])


def compare(folders, budget=None):
    if budget is not None:
        require(type(budget) is int and budget >= 0, "Use a nonnegative whole byte budget")
    roots = []
    for name in folders:
        raw = str(name).replace(chr(92), "/")
        require(not raw.startswith("//") and "://" not in raw, "Use local directories")
        roots.append(Path(name).absolute())
    require(roots, "Supply at least one preparation directory")
    for i, root in enumerate(roots):
        for p in (root, *root.parents):
            kind(p)
        for prev in roots[:i]:
            require(not (root.resolve().is_relative_to(prev.resolve()) or
                         prev.resolve().is_relative_to(root.resolve())), "Use separate directories")
    rows = []
    expected = None
    for n, root in enumerate(roots, 1):
        doc, files = inventory(root)
        identity = tuple(doc[k] for k in ("source","shape","scale","complete"))
        if expected is None:
            expected = identity
        require(identity == expected, "Input source, mask, shape, scale or complete-cell count differs")
        sizes = {r["name"]: r["bytes"] for r in files}
        minimum = sum(sizes[k] for k in CORE)
        staged = sum(sizes.values())
        row = dict(argument=n, directory=root.name, step=doc["step"], vertices=doc["vertices"],
                   faces=doc["faces"], obj_bytes=sizes[CORE[0]], receipt_bytes=sizes[CORE[1]],
                   minimum_bytes=minimum, extra_files=len(files)-2, extra_bytes=staged-minimum,
                   staged_bytes=staged, files=files)
        if budget is not None:
            row.update(minimum_fits=minimum <= budget, staged_fits=staged <= budget)
        rows.append(row)
    return dict(budget_bytes=budget, candidates=sorted(rows, key=lambda r: r["step"]))


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("folders", nargs="+", metavar="PREP")
    p.add_argument("--budget-bytes", type=int)
    p.add_argument("--json", action="store_true", help="Include relative filenames and SHA-256 digests")
    a = p.parse_args()
    try:
        report = compare(a.folders, a.budget_bytes)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        p.error(str(exc))
    if a.json:
        print(json.dumps(report, indent=2, allow_nan=False))
        return
    labels = ["arg","step","vertices","faces","OBJ","receipt","minimum","extras","staged"]
    keys = ["argument","step","vertices","faces","obj_bytes","receipt_bytes","minimum_bytes",
            "extra_bytes","staged_bytes"]
    if a.budget_bytes is not None:
        labels += ["min fits","all fit"]
        keys += ["minimum_fits","staged_fits"]
    lines = [labels] + [[str(row[k]) for k in keys] for row in report["candidates"]]
    widths = [max(map(len, col)) for col in zip(*lines)]
    for line in lines:
        print("  ".join(v.rjust(w) for v,w in zip(line,widths)))
    if a.budget_bytes is not None:
        print(f"Budget per candidate: {a.budget_bytes} bytes")
    print("Bytes. Minimum includes OBJ and receipt. Staged includes every additional file.")
    print("Arg is the directory's position on the command line. Size alone cannot predict edit error.")


if __name__ == "__main__":
    main()
