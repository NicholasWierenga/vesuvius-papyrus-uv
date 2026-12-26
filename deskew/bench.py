"""One serial Windows CPU run for the selected tracing. Keep the job directory private."""
import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import psutil

HERE = Path(__file__).resolve().parent
ORDER = ("full", "adaptive", "stock4", "stock8", "formula")


def check(value, msg):
    if not value:
        raise ValueError(msg)


def load(path):
    return json.loads(path.read_bytes())


def save(path, value):
    with path.open("x", encoding="utf8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(root, name, cmd, timing):
    log = root / name
    log.mkdir()
    env = isolated(log / "profile")
    env.update(OPENCV_OPENCL_RUNTIME="disabled", OPENCV_FOR_THREADS_NUM="1", TBB_NUM_THREADS="1")
    peak = rss = peak_n = samples = 0
    with (log / "stdout.log").open("xb") as stdout, (log / "stderr.log").open("xb") as stderr:
        start = time.perf_counter()
        with subprocess.Popen(cmd, cwd=log, env=env, stdout=stdout, stderr=stderr) as child:
            disk = psutil.Process(child.pid)
            disk.cpu_affinity([disk.cpu_affinity()[0]])
            while child.poll() is None:
                try:
                    processes = [disk, *disk.children(recursive=True)]
                    stats = [p.memory_info() for p in processes]
                    peak = max(peak, *(s.peak_wset for s in stats))
                    rss = max(rss, sum(s.rss for s in stats))
                    peak_n = max(peak_n, len(stats))
                    samples += 1
                except psutil.NoSuchProcess:
                    pass
                if time.perf_counter() - start > 75:
                    child.kill()
                    raise RuntimeError("stage timeout")
                try:
                    child.wait(timeout=.01)
                except subprocess.TimeoutExpired:
                    pass
            code = child.wait()
    timing[name] = dict(exit=code, seconds=time.perf_counter() - start,
                        process_peak=peak, tree_sampled_rss=rss, processes=peak_n, samples=samples)
    print(root.name, name, code, round(timing[name]["seconds"], 3), peak, flush=True)
    check(code == 0, "failed stage " + name)
    return log / "stdout.log"


def trial(name, cfg):
    folder = cfg.out / name
    folder.mkdir()
    timing = {}
    record = dict(timing=timing)
    python = [sys.executable, "-B"]
    app = python + [cfg.release / "papyrus_uv.py"]
    make = python + [HERE / "make.py", cfg.release]
    before = folder / "input.obj"
    edited = folder / "edited.obj"
    native = cfg.bin / "vc_obj2tifxyz.exe"
    exporter = cfg.bin / "vc_tifxyz2obj.exe"

    def launch(tag, command):
        return run(folder, tag, command, timing)

    def native_return(origin, tag):
        launch(tag, [native, origin, folder / (tag + ".tifxyz"), "--uv-metric", "--uv-downsample=4"])

    started = time.perf_counter()
    try:
        if name == "adaptive":
            prep = folder / "proxy"
            before = prep / "surface.obj"
            record["receipt"] = load(launch("prepare", app + ["prepare", cfg.source, prep, "--step", "8"]))["sha256"]
            check(digest(prep / "receipt.json") == record["receipt"], "receipt mismatch")
        elif name.startswith("stock"):
            pct = {"stock4": "6.25", "stock8": "1.5"}[name]
            raw = folder / "stock.obj"
            launch("export", [exporter, cfg.source, raw, "--keep=" + pct])
            launch("prepare", make + ["stock", raw, before])
        elif name == "formula":
            launch("prepare", make + ["formula", cfg.source, edited])
        else:
            launch("prepare", make + ["full", cfg.source, before])
        if name != "formula":
            record["input_pin"] = digest(before)
            launch("blender", [cfg.bpy, "-I", "-B", HERE / "editor_job.py", "--input", before,
                   "--output", edited, "--receipt", folder / "editor.json", "--profile", "metric", "--edit", "shear"])
            report = load(folder / "editor.json")
            check(report["ok"] and report["build"] == "4b433dc91dcc" and report["indexed_xyz_faces_unchanged"], "editor")
            check(digest(before) == record["input_pin"], "modified input")
        record["edit_pin"] = digest(edited)
        save(folder / "digests.json", {k:v for k,v in record.items() if k != "timing"})
        if name == "adaptive":
            record["common_elapsed"] = time.perf_counter() - started
            try:
                launch("restore", app + ["restore", cfg.source, folder / "detail", "--receipt",
                       prep / "receipt.json", "--sha256", record["receipt"], "--edited", edited,
                       "--edited-sha256", record["edit_pin"]])
                native_return(folder / "detail/surface.obj", "native")
            finally:
                record["total_s"] = time.perf_counter() - started
                direct_start = time.perf_counter()
                native_return(edited, "direct")
                record["direct_s"] = record["common_elapsed"] + time.perf_counter() - direct_start
        else:
            native_return(edited, "native")
            record["total_s"] = time.perf_counter() - started
        check(digest(edited) == record["edit_pin"], "edited snapshot changed")
        record["done"] = True
    except (ValueError, RuntimeError, KeyError, OSError) as exc:
        record.update(done=False, reason=str(exc))
        print(name, str(exc), flush=True)
    save(folder / "trial.json", record)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("release", "bin", "bpy", "source", "out"):
        p.add_argument("--" + arg, type=lambda s: Path(s).resolve(), required=True)
    p.add_argument("--preflight", action="store_true", help="check pins only")
    cfg = p.parse_args()
    for key, value in load(HERE / "software.json").items():
        check(digest(cfg.release / key) == value, "release changed " + key)
    for key, value in load(HERE / "source.json")["sha256"].items():
        check(digest(cfg.source / key) == value, "source hash")
    check({p.name for p in cfg.source.iterdir()} == {"x.tif", "y.tif", "z.tif", "meta.json"}, "source layout")
    check(digest(cfg.bin / "vc_obj2tifxyz.exe") == "8ca9e709e2b3eafe0f4c99d8e61c35399b29c168d2eef6683325223ab4b0bb76", "importer")
    check(digest(cfg.bin / "vc_tifxyz2obj.exe") == "830db4ff46988394e79ee3a198b16a9f852d13d578ecab601cf832d9fc5447a3", "exporter")
    check(digest(HERE / "editor_job.py") == "f1d9c8c4057b408cde7ef0047a225344cb41607c19536f0373f104f6402010b8", "editor pin")
    editor_root = cfg.bpy.parent.parent if cfg.bpy.parent.name.lower() == "scripts" else cfg.bpy.parent
    check(digest(editor_root / "Lib/site-packages/bpy/__init__.pyd") == "2628b3a254bed09ac272568203cc6ce5d637e587c5887ea64dfb3468a070abdc","bpy pin")
    global isolated
    sys.path.insert(0, str(cfg.release / "editor"))
    from cross import isolated
    if cfg.preflight:
        print("All file pins passed.")
        return
    cfg.out.mkdir()
    for name in ORDER:
        trial(name, cfg)
    baseline = cfg.out / "before"
    baseline.mkdir()
    timing = {}
    raw = baseline / "stock.obj"
    run(baseline, "export", [cfg.bin / "vc_tifxyz2obj.exe", cfg.source, raw, "--keep=100"], timing)
    run(baseline, "native", [cfg.bin / "vc_obj2tifxyz.exe", raw, baseline / "native.tifxyz",
                             "--uv-metric", "--uv-downsample=4"], timing)
    save(baseline / "trial.json", dict(timing=timing))


if __name__ == "__main__":
    main()
