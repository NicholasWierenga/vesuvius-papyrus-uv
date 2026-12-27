"""Re-edit a realized Papyrus UV chart on a smaller, step-two proxy."""
import argparse
from hashlib import sha256
import json
from math import fsum
import os
from pathlib import Path
import re
import stat
import sys
from tempfile import TemporaryDirectory

import numpy as np

REVISION = "114ad35482f32ea308037165f2b81368ad85bfe8"
PINS = {
    "adaptive": "8e75d190e30ff82a2bcb7f8db00cca6239e527ec87e02452e3dad64278a0a9a8",
    "edit_check": "fb4550f827281c63e8ee7c079ea6f2916444f2d036018e5bbe1d3e33363acef3",
    "lift": "7bbd325bd4b81d6b56ddc596cf57f7adf147b6c5ac45aaa63072b8d59116bd5c",
    "oracle": "2e46704d4798caef933450dda4bd8f3c6185c4cbf8df8a34c7bde03dfe3e1517",
    "papyrus_uv": "81158612adf559002e95c8abcde6216952346a0772f77404f04269c4c348084b",
    "patchobj": "7af11ff5cfcce26d9d46261a25426477c4ad75054eb89e107c17c22083c73149",
    "precision": "a62af083d326b1900ee497277fc2167fcb0a146c699689aff28d728e8aa0a49a",
    "warp": "b1ff36a5829d22719fd73bb738b62d3bf12cb86afa75363a1ad20ceca4d5f0b7",
}
VERSION = "papyrus-uv-residual/1"
MIB = 1 << 20


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def ordinary(path, directory=False):
    p = Path(path).absolute()
    need(not str(p).startswith(("//", "\\\\")) and p.resolve(strict=True) == p,
         "use canonical, unlinked local paths")
    s = p.lstat()
    need(not getattr(s, "st_file_attributes", 0) & 0x441400 and
         (stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode) and s.st_nlink == 1),
         "need a local directory or ordinary single-link file")
    return p


def complete(folder):
    p = ordinary(folder, True)
    ancestors = [p]
    if p.name.lower() in ("baseline","proxy","step1","detail"):
        ancestors.append(p.parent)
    for folder in ancestors:
        try:
            (folder / "INCOMPLETE").lstat()
        except FileNotFoundError:
            continue
        raise ValueError("incomplete input")
    return p


def source_tree(path):
    root = complete(path)
    for name in ("meta.json","x.tif","y.tif","z.tif"):
        ordinary(root/name)
    try:
        (root/"mask.tif").lstat()
    except FileNotFoundError:
        pass
    else:
        ordinary(root/"mask.tif")
    return root


def check_code(base):
    for name, pin in PINS.items():
        p = ordinary(base / (name + ".py"))
        need(sha256(p.read_bytes()).hexdigest() == pin, "wrong dependency: " + name)
        if name in sys.modules:
            need(Path(sys.modules[name].__file__).resolve() == p, "wrong import: " + name)


def bind(base):
    global app, io
    root = ordinary(base, True)
    check_code(root)
    sys.path.insert(0, str(root))
    try:
        import papyrus_uv as app
        import patchobj as io
    finally:
        sys.path.pop(0)
    check_code(root)
    return root


def snapshot(path, pin, limit):
    p = ordinary(path)
    complete(p.parent)
    need(type(pin) is str and re.fullmatch("[0-9a-f]{64}", pin), "expected independent SHA-256")
    return app._snapshot(p, "pinned input", pin, limit=limit)[0]


def put(path, data):
    with path.open("xb") as f:
        need(f.write(data) == len(data), "short write")
    pin = sha256(data).hexdigest()
    need(app.digest(path) == pin, "written bytes differ")
    return pin


def record(path, doc):
    return put(path, (json.dumps(doc, allow_nan=False, sort_keys=True, indent=2)+"\n").encode())


def restore(out, src, receipt, pin, edit, edit_pin):
    doc, stamp = app.deliver(out, src, receipt=receipt, pin=pin, edited=edit, edited_sha256=edit_pin)
    need(doc["edited_sha256_checked"] is True and doc["edited_sha256"] == edit_pin
         and doc["receipt_sha256"] == pin and app.digest(out / "receipt.json") == stamp
         and app.digest(out / "surface.obj") == doc["obj_sha256"], "restore identity")
    return doc, stamp


def keys(uv, faces, width):
    """Tag a repeated lattice position by its incident upper/lower fan."""
    site = uv[:, 1]*width + uv[:, 0]
    _, inverse, counts = np.unique(site, return_inverse=True, return_counts=True)
    split = counts[inverse.reshape(-1)] > 1
    fan = np.zeros(len(uv), np.int64)
    if split.any():
        i, j = np.nonzero(split[faces])
        ids = faces[i, j]
        lower = uv[faces[i], 1].max(axis=1) > uv[ids, 1]
        fan[ids] = lower
        need(np.array_equal(fan[ids], lower), "mixed fan incidence")
    k = 2*site + fan
    need(len(np.unique(k)) == len(k), "ambiguous fan identity")
    return k


def parents(full, proxy, width):
    a, b = keys(*full, width), keys(*proxy, width)
    order = np.argsort(a)
    pos = np.searchsorted(a[order], b)
    need((pos < len(a)).all() and np.array_equal(a[order[pos]], b), "missing parent")
    need(np.array_equal(np.sort(a[a % 2 == 1]), np.sort(b[b % 2 == 1])), "lost fan")
    return order[pos]


def bits(t):
    return np.asarray(t, dtype=np.float32).view(np.uint32)


def prolong(full, proxy, parent, baseline, seed, new, width):
    """Interpolate displacement using exact closed-triangle visits of step two."""
    uv, faces = proxy
    sites = full[0][:, 1]*width + full[0][:, 0]
    unique, first, inv = np.unique(sites, return_index=True, return_inverse=True)
    inv = inv.reshape(-1)
    old = baseline[first]
    need(np.array_equal(bits(old[inv]),bits(baseline)), "conflicting old contact UV")
    low = np.full((len(unique), 2), np.inf)
    high = -low
    support = np.zeros_like(low, bool)
    need(np.array_equal(bits(baseline[parent]), bits(seed)), "wrong seed origin")
    # TwoSum on binary64 values. Preserve the subtraction error separately.
    delta = np.subtract(new, seed, dtype=np.float64)
    y = delta - new
    correction = (new - (delta-y)) - (seed + y)
    # Validate absolute charts through ordinary restore before reaching here.
    # Zero displacement is valid and has no positive-area test of its own.
    for start in range(0, len(faces), 4096):
        f = faces[start:start+4096]
        p = uv[f]
        e = p[:, 1:] - p[:, :1]
        det = app.lift._cross(e[:, 0], e[:, 1])
        need((det > 0).all(), "source orientation")
        for i, q in app.lift._visits(p):
            x = q - p[i, 0]
            a = app.lift._cross(x, e[i, 1])
            b = app.lift._cross(e[i, 0], x)
            weights = np.column_stack((det[i]-a-b, a, b))
            need((weights >= 0).all() and not (2*weights % det[i, None]).any(),
                 "unsupported step-two sample")
            owners = f[i]
            coeff = weights/det[i, None]
            # A distinct fan may share a position, but not a different displacement.
            key = q[:, 1]*width + q[:, 0]
            j = np.searchsorted(unique, key)
            need((j < len(unique)).all() and np.array_equal(unique[j], key), "exterior sample")
            active = np.any((weights > 0)[:, :, None] & (delta[owners] != 0), axis=1)
            targets = old[j].copy()
            # One compensated double sum of the old component plus weighted
            # displacements. Never subtract two separately lifted charts.
            for row, axis in zip(*np.nonzero(active)):
                terms = [targets[row, axis]]
                for k, weight in zip(owners[row], coeff[row]):
                    if weight:
                        terms.extend((weight*delta[k,axis], weight*correction[k,axis]))
                targets[row,axis] = fsum(terms)
            np.minimum.at(low, j, targets)
            np.maximum.at(high, j, targets)
            np.logical_or.at(support, j, active)
    need(np.isfinite(low).all() and np.array_equal(low, high), "missing or conflicting displacement")
    target = low[inv]
    need(np.array_equal(target[parent],new), "retained control drift")
    touched = support[inv]
    need(np.array_equal(bits(target)[~touched], bits(baseline)[~touched]), "off-support drift")
    return target, touched


def roster(kit):
    complete(kit)
    names = {"parent.json", "parent.obj", "seed.obj", "baseline", "proxy", "lineage.json"}
    need({p.name for p in kit.iterdir()} == names, "kit roster changed")
    for sub in ("baseline", "proxy"):
        need({p.name for p in complete(kit/sub).iterdir()} == {"surface.obj", "receipt.json"},
             "kit subdirectory changed")
    return {str(p.relative_to(kit).as_posix()): app.digest(ordinary(p))
            for p in kit.rglob("*") if p.name not in ("proxy", "baseline")}


def rebuild(tmp, src, receipt, rp, edit, ep):
    kit = tmp/"kit"
    kit.mkdir()
    old = snapshot(receipt, rp, MIB)
    put(kit/"parent.json", old)
    put(kit/"parent.obj", snapshot(edit, ep, io.MAX_OBJ_BYTES))
    step = json.loads(old)["step"]
    need(type(step) is int and step in range(1,65), "old preparation step")
    previous, previous_pin = app.deliver(tmp/"previous", src, step=step)
    need(previous_pin == rp, "old receipt does not reproduce exactly")
    doc, bp = restore(kit/"baseline",src,kit/"parent.json",rp,kit/"parent.obj",ep)
    xyz, live, scale, source = io.load_surface(src)
    need(source == previous["source"] == doc["source"], "source drift")
    full, proxy = (app.adaptive.triangles(live, n) for n in (1,2))
    need(len(proxy[0]) < len(full[0]), "no smaller step-two proxy")
    p, pp = app.deliver(kit/"proxy",src,step=2)
    need(p["source"] == source, "proxy source drift")
    base = io.read(kit/"baseline"/"surface.obj")
    app.verify_topology(base, io.sample(xyz,full[0]), full[1])
    parent = parents(full,proxy,live.shape[1])
    seed = kit/"seed.obj"
    io.write(seed,io.sample(xyz,proxy[0]),base.vt[parent],proxy[1])
    sp = app.digest(seed)
    seeded, seed_stamp = restore(tmp/"seed-proof",src,kit/"proxy"/"receipt.json",pp,seed,sp)
    mapped = io.read(seed).vt
    need(np.array_equal(bits(mapped),bits(base.vt[parent])), "seed serialization changed")
    ordinary_vt = io.read(tmp/"seed-proof"/"surface.obj").vt
    diff = np.linalg.norm(ordinary_vt-base.vt,axis=1)
    facts = dict(schema=VERSION, dependency=REVISION, implementation=app.digest(Path(__file__)),
                 source=source, old_step=step, parent_receipt=rp, parent_edit=ep,
                 baseline_obj=doc["obj_sha256"], baseline_receipt=bp,
                 proxy_receipt=pp, proxy_obj=p["obj_sha256"], seed=sp, seed_restore=seed_stamp,
                 full_vertices=len(base.vt), proxy_vertices=len(parent), step=2,
                 ordinary_noop_changes=int(np.count_nonzero(diff)), ordinary_noop_max=float(diff.max()))
    kp = record(kit/"lineage.json",facts)
    return kit,kp,facts,(xyz,live,scale,full,proxy,parent,base.vt,mapped)


def apply_edit(tmp, src, kit, kp, edited, edit_pin):
    facts = json.loads(snapshot(kit/"lineage.json",kp,MIB))
    expect = roster(kit)
    fresh,pin,verified,arrays = rebuild(tmp,src,kit/"parent.json",facts["parent_receipt"],
                                        kit/"parent.obj",facts["parent_edit"])
    need(pin == kp and roster(fresh) == expect, "kit or seed differs from reconstruction")
    xyz,live,scale,full,proxy,parent,base,seed = arrays
    raw = snapshot(edited, edit_pin, io.MAX_OBJ_BYTES)
    put(tmp/"edited.obj",raw)
    mesh = io.parse(raw)
    restore(tmp/"absolute",src,fresh/"proxy"/"receipt.json",verified["proxy_receipt"],
            tmp/"edited.obj",edit_pin)
    pristine = io.metric(proxy[0],scale)
    need(np.array_equal(seed,pristine) or not np.array_equal(mesh.vt,pristine),
         "pristine proxy is not the prepared seed; exact resets are unsupported")
    target,touched = prolong(full,proxy,parent,base,seed,mesh.vt,live.shape[1])
    points = io.sample(xyz,full[0])
    rounded = target.astype(np.float32)
    chart = io.Mesh(points,rounded.astype(np.float64),full[1],raw_vt=target)
    prec = app.precision.check(chart,full[1],scale,full[0])
    ready = tmp/"result"
    ready.mkdir()
    prep,pp = app.deliver(ready/"step1",src,step=1)
    need(prep["source"] == verified["source"], "step-one source drift")
    candidate = ready/"candidate.obj"
    io.write(candidate,points,rounded,full[1])
    cp = app.digest(candidate)
    detail,dp = restore(ready/"detail",src,ready/"step1"/"receipt.json",pp,candidate,cp)
    out = io.read(ready/"detail"/"surface.obj")
    app.verify_topology(out,points,full[1])
    need(cp == detail["obj_sha256"] and np.array_equal(bits(out.vt),bits(rounded)), "return drift")
    need(np.array_equal(out.vt[parent],mesh.vt), "edited knot drift")
    need(detail["source"] == verified["source"] and detail["step"] == 1, "wrong return")
    changed = bits(out.vt) != bits(base)
    need(not (changed & ~touched).any(), "unintended change")
    if not touched.any():
        need(cp == verified["baseline_obj"], "no-op OBJ drift")
    need(roster(kit) == expect, "kit changed during application")
    summary = dict(schema=VERSION,kit=kp,edited=edit_pin,step1_receipt=pp,candidate=cp,
                   detail_receipt=dp,baseline=verified["baseline_obj"],
                   support_vertices=int(touched.any(1).sum()),changed_vertices=int(changed.any(1).sum()),
                   outside_support_changes=int((changed & ~touched).sum()),
                   changed_knots=int((mesh.vt!=seed).any(1).sum()),
                   raw_only_components=int(((mesh.raw_vt!=seed)&(mesh.vt==seed)).sum()),
                   max_rounding_uv=prec["max_rounding_uv"])
    return ready,record(ready/"summary.json",summary),summary


def deliver(base, source, out, *, kit=None, kit_sha256=None, edited=None, edited_sha256=None,
            receipt=None, receipt_sha256=None, old_edit=None, old_sha256=None, on_ready=None):
    prior = (receipt,receipt_sha256,old_edit,old_sha256)
    later = (kit,kit_sha256,edited,edited_sha256)
    used,unused = (prior,later) if kit is None else (later,prior)
    need(all(a is not None for a in used) and all(a is None for a in unused),
         "supply exactly one complete argument set")
    dependency = bind(base)
    src = source_tree(source)
    dest = Path(out).absolute()
    parent = complete(dest.parent)
    roots = [src,dependency]
    if kit is not None:
        kit = complete(kit)
        roots.append(kit)
    need(dest.name not in ("",".","..") and not os.path.lexists(dest)
         and all(not dest.is_relative_to(p) for p in roots), "use a fresh separate destination")
    with TemporaryDirectory(dir=parent,prefix=".residual-") as work:
        tmp = Path(work)
        if kit is None:
            ready,pin,doc,_ = rebuild(tmp,src,receipt,receipt_sha256,old_edit,old_sha256)
            pins = ((receipt,receipt_sha256),(old_edit,old_sha256))
        else:
            ready,pin,doc = apply_edit(tmp,src,kit,kit_sha256,edited,edited_sha256)
            pins = ((edited,edited_sha256),)
        for p,digest in pins:
            complete(Path(p).absolute().parent)
            need(app.digest(ordinary(p)) == digest, "input changed")
        facts = json.loads((tmp/"kit"/"lineage.json").read_bytes())
        need(io.load_surface(source_tree(src))[3] == facts["source"], "source changed")
        check_code(dependency)
        need(not os.path.lexists(dest), "destination appeared")
        (ready/"INCOMPLETE").touch(exist_ok=False)
        ready.rename(dest)
    if on_ready is not None:
        on_ready(doc,pin)
    (dest/"INCOMPLETE").unlink()
    return doc,pin


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("--base",type=Path,required=True,help="trusted pinned Papyrus UV checkout")
    sub = parser.add_subparsers(dest="action",required=True)
    for action in ("prepare","apply"):
        cmd = sub.add_parser(action,allow_abbrev=False)
        cmd.add_argument("source",type=Path)
        if action=="apply":
            cmd.add_argument("kit",type=Path)
        cmd.add_argument("out",type=Path)
        for opt in (("receipt","receipt-sha256","old-edit","old-sha256") if action=="prepare"
                    else ("kit-sha256","edited","edited-sha256")):
            cmd.add_argument("--"+opt,required=True,type=str if opt.endswith("sha256") else Path)
    argv = list(sys.argv[1:] if argv is None else argv)
    switches = [x.partition("=")[0] for x in argv if x.startswith("--")]
    if len(set(switches)) != len(switches):
        parser.error("duplicate option")
    args = vars(parser.parse_args(argv))
    action = args.pop("action")
    def announce(report,pin):
        print(json.dumps(dict(action=action,sha256=pin,report=report),allow_nan=False),flush=True)
    try:
        deliver(**args,on_ready=announce)
    except (ValueError,OSError,ArithmeticError,RuntimeError,TypeError,KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
