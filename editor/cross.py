"""Check synthetic Blender crossings or shear an authorized local scale-0.05 OBJ."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter

import psutil

from fixture import generate
from verify_obj import verify


CASES = [
    (p, k, e)
    for p in ("defaults", "metric")
    for k, e in (
        ("plain", "identity"),
        ("plain", "shear"),
        ("groups", "shear"),
        ("loops", "shear"),
        ("reindexed", "shear"),
    )
]
CASES += [("metric", "plain", "reorder"), ("metric", "seam", "shear"), ("metric", "twins", "shear")]
CASES += [("metric", "plain", e) for e in ("flip", "move", "merge", "seam")]


def isolated(root):
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {"PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "LANG", "LC_ALL"}
    }
    folders = {
        "home": "USERPROFILE HOME",
        "temp": "TMP TEMP TMPDIR",
        "prefs": "APPDATA XDG_CONFIG_HOME",
        "local": "LOCALAPPDATA XDG_DATA_HOME",
        "cache": "XDG_CACHE_HOME BLENDER_USER_CACHE",
        "resources": "BLENDER_USER_RESOURCES",
        "config": "BLENDER_USER_CONFIG",
        "scripts": "BLENDER_USER_SCRIPTS",
        "data": "BLENDER_USER_DATAFILES",
        "extensions": "BLENDER_USER_EXTENSIONS",
    }
    for directory, keys in folders.items():
        d = root / directory
        d.mkdir(parents=True)
        env.update({k: str(d) for k in keys.split()})
    env.update(
        CUDA_VISIBLE_DEVICES="-1",
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        PYTHONNOUSERSITE="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    return env


def measure(cmd, env, work):
    # A fresh process makes startup and import costs visible for each case.
    with (work / "private.log").open("xb") as log:
        start = perf_counter()
        with subprocess.Popen(
            cmd, cwd=work, stdout=log, stderr=subprocess.STDOUT, env=env
        ) as child:
            process = psutil.Process(child.pid)
            if hasattr(process, "cpu_affinity"):
                allowed = process.cpu_affinity()
                if allowed:
                    process.cpu_affinity([allowed[0]])
            peak = 0
            while child.poll() is None:
                try:
                    info = process.memory_info()
                    peak = max(peak, getattr(info, "peak_wset", info.rss))
                except psutil.NoSuchProcess:
                    break
                if perf_counter() - start > 120:
                    child.kill()
                    child.wait()
                    raise RuntimeError("Editor timeout")
                try:
                    child.wait(timeout=0.01)
                except subprocess.TimeoutExpired:
                    pass
            code = child.wait(timeout=5)
    return dict(exit=code, wall_s=round(perf_counter() - start, 5), peak_bytes=peak)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def crossing(out, executable, as_module, profile, kind, edit, source=None):
    if source is None:
        work = out / f"{profile}-{kind}-{edit}"
        work.mkdir()
        source = generate(work / "original.obj", kind)
    else:
        work = out
    target = work / "returned.obj"
    receipt = work / "editor.json"
    script = Path(__file__).with_name("blender_edit.py").resolve()
    cmd = (
        [executable, "-I", "-B", script]
        if as_module
        else [
            executable,
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "--offline-mode",
            "--threads",
            "1",
            "--python-exit-code",
            "1",
            "--python",
            script,
            "--",
        ]
    )
    cmd += [
        "--input",
        source,
        "--output",
        target,
        "--receipt",
        receipt,
        "--profile",
        profile,
        "--edit",
        edit,
    ]
    before = digest(source)
    rec = dict(profile=profile, kind=kind, edit=edit, source_sha256=before)
    rec.update(measure(cmd, isolated(work / "private"), work))
    if digest(source) != before:
        raise RuntimeError("Source was modified")
    editor = json.loads(receipt.read_bytes()) if receipt.exists() else {}
    rec["editor_ok"] = rec["exit"] == 0 and editor.get("ok", False) and target.is_file()
    if not rec["editor_ok"]:
        rec.update(outcome="editor-error", phase=editor.get("phase"))
        return rec
    rec.update(
        obj_sha256=digest(target),
        input_bytes=source.stat().st_size,
        obj_bytes=target.stat().st_size,
        mtl_bytes=editor["mtl_bytes"],
        version=editor["version"],
        build=editor["build"],
        objects=editor["objects"],
        changed_corners=editor["sheared_corners"],
    )
    wanted = kind not in ("seam", "twins") and edit in ("identity", "shear", "reorder")
    try:
        rec["verification"] = verify(
            source, target, edit="identity" if edit == "identity" else "shear"
        )
    except ValueError as exc:
        rec.update(outcome="rejected", reason=str(exc))
    else:
        rec.update(outcome="accepted")
        v = rec["verification"]
        rec["ordered_xyz_preserved"] = (
            v["vertices_reordered"] == 0 and v["xyz"]["float32_changed_components"] == 0
        )
        rec["exact_corner_values"] = v["uv"]["max_abs"] == 0
    rec["expected"] = "accepted" if wanted else "rejected"
    return rec


def main():
    p = argparse.ArgumentParser(description=__doc__)
    binary = p.add_mutually_exclusive_group(required=True)
    binary.add_argument("--python", type=Path, help="Trusted interpreter with bpy")
    binary.add_argument("--blender", type=Path, help="Trusted desktop Blender executable")
    p.add_argument("--out", required=True, type=Path)
    task = p.add_mutually_exclusive_group()
    task.add_argument("--smoke", action="store_true", help="Check the metric shear case alone")
    task.add_argument(
        "--input", type=Path, help="One trusted prepared .obj at scale .05 (metric shear only)"
    )
    a = p.parse_args()
    for path in (a.python or a.blender, a.out, a.input):
        if path is None:
            continue
        text = str(path).replace(chr(92), "/")
        if text.startswith("//") or "://" in text:
            p.error("use only local paths")
    executable = (a.python or a.blender).resolve(strict=True)
    source = a.input.resolve(strict=True) if a.input else None
    out = a.out.resolve()
    out.mkdir(parents=True)
    if source is not None:
        if source.suffix.lower() != ".obj" or not source.is_file():
            p.error("provide a trusted local OBJ from prepare")
        result = crossing(out, executable, bool(a.python), "metric", "prepared", "shear", source)
        (out / "crossings.json").write_text(
            json.dumps([result], indent=2, allow_nan=False) + "\n", encoding="utf8"
        )
        if not (result.get("ordered_xyz_preserved") and result.get("exact_corner_values")):
            raise SystemExit(
                "Return failed the ordered XYZ or exact shear check. Keep it for diagnosis."
            )
        print("Passed ordered XYZ and exact shear checks. Use the original receipt with restore.")
        return
    results = []
    for case in [("metric", "plain", "shear")] if a.smoke else CASES:
        result = crossing(out, executable, bool(a.python), *case)
        results.append(result)
        print(*case, result["outcome"], result.get("reason", ""), flush=True)
        (out / "crossings.json").write_text(
            json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf8"
        )
    if any(r["outcome"] != r.get("expected") for r in results):
        raise SystemExit("One or more crossings need review. Keep all results.")
    if any(
        r["profile"] == "metric"
        and r["outcome"] == "accepted"
        and (
            not r["exact_corner_values"]
            or (r["edit"] != "reorder" and not r["ordered_xyz_preserved"])
        )
        for r in results
    ):
        raise SystemExit("Review metric precision or vertex order before attempting restore.")


if __name__ == "__main__":
    main()
