# Replay the finer proxies on the fixed curved edit

**The new trials used steps 4 and 2.** The step-8 compatibility run, full stock and same-writer references and jhrch7 step-8 lift are earlier results. This check measures agreement with one imposed texture edit on the same seven meshes. It provides no anatomical ground truth.

## Local prerequisites

Use an authorized local TIFXYZ folder matching [sources.json](../sources.json), including the four exact file hashes. The seven inputs have both scales 0.05 and no local mask sidecar. Never remove a real mask to force a match. Keep source, edits, receipts, expanded OBJ and native outputs private. Retain [data attribution](../DATA.md), tracer notices and applicable [CC BY-NC 4.0 terms](https://creativecommons.org/licenses/by-nc/4.0/). MIT covers the original software. Data rights and third-party binaries remain separate.

Use Python 3.12 with [the pinned packages](../requirements.txt) and the [Villa 54e1f07](https://github.com/ScrollPrize/villa/commit/54e1f07ad8097953035351f4b1db834ee1d59c99) converters and runtime libraries. See [native hashes](../REPRODUCE.md). Use the root-level Python environment that installs those requirements. [OPERATOR.sha256](OPERATOR.sha256) records the exact study code. [PUBLIC.sha256](PUBLIC.sha256) lists the replay files after converting CRLF to LF for Git. Only `lift.py` and `oracle.py` change digests under this conversion. Never normalize receipt, mesh or edited OBJ bytes.

## Replay one registered case

Run from the repository root in PowerShell. Change the paths and select a key from [sources.json](../sources.json). Use a fresh directory outside the mesh and source tree for each case. Keep the preparation and edit hashes separately. Neither authenticates an editor.

```powershell
$ErrorActionPreference = 'Stop'
$env:OMP_NUM_THREADS = $env:OPENBLAS_NUM_THREADS = $env:MKL_NUM_THREADS = '1'
$env:OPENCV_FOR_THREADS_NUM = $env:TBB_NUM_THREADS = '1'
$env:CUDA_VISIBLE_DEVICES = '-1'
$id = '0841'
$source = 'D:\private\input.tifxyz'
$bin = 'D:\Villa\bin'
$work = 'D:\private\new-0841'
$importer = Join-Path $bin 'vc_obj2tifxyz.exe'
if ((Get-FileHash $importer).Hash -ne '8ca9e709e2b3eafe0f4c99d8e61c35399b29c168d2eef6683325223ab4b0bb76') { throw 'Importer mismatch' }
$info = (Get-Content -Raw sources.json | ConvertFrom-Json).$id
if (!$info -or (Test-Path (Join-Path $source 'mask.tif'))) { throw 'Unmatched source' }
foreach ($file in $info.sha256.PSObject.Properties) {
    if ((Get-FileHash (Join-Path $source $file.Name)).Hash -ne $file.Value) { throw 'Input mismatch' }
}
New-Item -ItemType Directory -Path $work | Out-Null
```

The locked rectangle is in source cells, ordered `a,c,b,d`. It is the intersection of face-used UV bounds of the five original unmodified editors. It stays fixed across both new steps. A separate rectangle per density would change the edit. The following helper uses the [published mapping](../nonlinear/edit.py) and [frozen rectangles](../nonlinear/cases.csv).

```powershell
$edit = @'
import csv, sys, pathlib
import patchobj as io
from nonlinear.edit import edit_metric
case, src, dest = sys.argv[1:]
with open('nonlinear/cases.csv', newline='', encoding='utf-8-sig') as f:
    row, = (r for r in csv.DictReader(f) if r['scroll'] == 'PHerc' + case)
box = tuple(float(row[k]) for k in ('a','c','b','d'))
m = io.pruned(io.read(pathlib.Path(src)))
io.write(pathlib.Path(dest), m.points, edit_metric(m.vt, box), m.faces)
'@
foreach ($step in 4,2,8) {
    $prep = Join-Path $work "proxy-$step"
    $detail = Join-Path $work "detail-$step"
    $edited = Join-Path $work "edited-$step.obj"
    $raw = python -B papyrus_uv.py prepare $source $prep --step $step
    if ($LASTEXITCODE) { throw "prepare $step failed" }
    $pin = ($raw | ConvertFrom-Json).sha256
    $edit | python -B - $id "$prep/surface.obj" $edited
    if ($LASTEXITCODE) { throw "edit $step failed" }
    $editPin = (Get-FileHash $edited).Hash.ToLowerInvariant()
    $raw = python -B papyrus_uv.py restore $source $detail --receipt "$prep/receipt.json" --sha256 $pin --edited $edited --edited-sha256 $editPin
    if ($LASTEXITCODE -or !($raw | ConvertFrom-Json).edited_sha256_checked) { throw "restore $step failed" }
    & $importer "$detail/surface.obj" "$work/restored-$step.tifxyz" --uv-metric --uv-downsample=4
    if ($LASTEXITCODE) { throw "restored import $step failed" }
}
```

The loop uses one restored import per setting. It includes step 8 so a new user can compare with it. We used the previously recorded replay at that step. Keep failed attempts in any panel report, including any missing returns. `reproduce.py` runs the separate aligned shear at step 8. Running `nonlinear/edit.py` alone checks a generated array.

## Read the result

Inspect each detailed `receipt.json`. The precision guard validates the parsed float64 chart and rejects Euclidean float32 conversion movement greater than 1/1024 metric UV unit at any referenced vertex. It also checks axis span, native coordinates, lifted triangles and the raster-snapped chart. Use the package writer to serialize metric texture values. Keep XYZ, vertex order, oriented topology and one texture coordinate per referenced vertex. Do not normalize the chart. Forward UV movement and in-face interpolation error cannot guarantee the same native sample membership or a bound on returned XYZ error.

The native reference rasters are private. To create a local comparison, apply the same edit to a verified full export. The new study reused its existing controls.

```powershell
if ((Get-FileHash "$bin/vc_tifxyz2obj.exe").Hash -ne '830db4ff46988394e79ee3a198b16a9f852d13d578ecab601cf832d9fc5447a3') { throw 'Exporter mismatch' }
& "$bin/vc_tifxyz2obj.exe" $source "$work/full.obj" --keep=100
if ($LASTEXITCODE) { throw 'full export failed' }
$edit | python -B - $id "$work/full.obj" "$work/full-edit.obj"
if ($LASTEXITCODE) { throw 'full edit failed' }
& $importer "$work/full-edit.obj" "$work/reference.tifxyz" --uv-metric --uv-downsample=4
if ($LASTEXITCODE) { throw 'full reimport failed' }
```

Use face-referenced texture extrema divided by four and verify integral offsets, extents and decoded shape. Never derive registration from saved TIFXYZ scale. Count added and lost valid points and four-corner quads on the union. Compare XYZ at matched valid positions, retaining the exact intersection denominator for each contrast. A pairwise RMSE and a common-across-methods RMSE can differ. No analytical inverse of the curved edit supplies a full native reference. Report preparation plus receipt bytes separately from the expanded temporary OBJ and the returned grid.

## Check the local files

Run these commands in the same PowerShell session after the full return succeeds.

```powershell
python -B density/payload.py "$work/proxy-2" "$work/proxy-4" "$work/proxy-8"
if ($LASTEXITCODE) { throw 'Payload comparison failed' }
python -B density/returns.py --reference "$work/full-edit.obj" "$work/reference.tifxyz" `
    --candidate step2 "$work/detail-2/surface.obj" "$work/restored-2.tifxyz" `
    --candidate step4 "$work/detail-4/surface.obj" "$work/restored-4.tifxyz" `
    --candidate step8 "$work/detail-8/surface.obj" "$work/restored-8.tifxyz"
if ($LASTEXITCODE) { throw 'Return comparison failed' }
```

Compare point and quad counts and the `pair` statistics to the matching rows in [cases.csv](cases.csv). The `common` output of that command omits the published adaptive control, so its denominator can differ. To reproduce the complete shared-site denominator, also supply the previously produced lifted jhr8 OBJ and its matching native return as another candidate, following the [comparison methods](../nonlinear/README.md). The earlier transfer harness for that third-party control is separate from this add-on. The same-writer full control has identical support and geometry to the reference and therefore does not change the common set.

The two reader utilities were checked against existing files from all seven cases. We did not execute the replay walkthrough as a second native trial. The comparison uses point-weighted pooling of raw distance vectors for quantiles. For an aggregate RMSE, sum the products of each case's squared RMSE and its position count, divide by the sum of counts, then take the square root. Do not average the per-case percentiles.
