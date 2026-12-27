# Edit a small OBJ and keep the original papyrus geometry

**Use the compact OBJ for UV editing only.** Keep the original TIFXYZ. Edit the texture coordinates in its compact proxy, then transfer that edit back to the original XYZ vertices and full set of supported triangles. Import the detailed OBJ with Villa. A small proxy can preserve every valid surface cell and still interpolate the wrong 3D positions between vertices.

The two UV coordinates describe the flat layout. This CPU workflow lets an external editor change that layout while keeping the XYZ positions, vertex order, oriented triangles and metric units. It leaves the original TIFXYZ untouched. The operator supplies the actual layout change. A receipt links the geometry, preparation and edit bytes.

On three reserved public tracings the editable files and receipts totaled **602 kB**, compared with **28.0 MB** for full OBJs from the same writer. After one grid-aligned shear, Villa reproduced all 3,725,475 reference positions. A [different, curved edit](nonlinear/README.md) showed the limit. The restored geometry reduced RMS error on every tracing, but maximum errors still reached 7.98 voxels. If the intended edit bends sharply between vertices, use a finer editing mesh and check it against the full surface.

[Generated demo](#first-run) · [Blender settings](editor/USAGE.md) · [Side-by-side results](RESULTS.md) · [Limits](METHOD.md) · [Source and credit](DATA.md)

[Check the imported grid](finalcheck/README.md) · [Fresh Blender trial](deskew/README.md) · [Choosing mesh density](density/README.md) · [An earlier Villa alternative](LEGACY.md) · [Solver trial](SOLVER.md)

**Already edited the mesh?** [Continue on a step-2 proxy](reedit/README.md) to apply just the next displacement. A [worked example](reedit/TWO_EDITS.md) shows why ordinary interpolation on a new grid can move 18 UV pairs before any further edit. The [saved-chart comparison](reedit/RESULTS.md) measures both the smaller editing files and the extra storage for verification.

An older Villa transfer utility matched all seven aligned results when given the same small meshes. On a separate tracing, a scripted Blender correction reproduced all 803,979 reference positions. The checker still found one partially unsupported cell. Matching the reference only establishes agreement with what the importer produced.

![Position error and coverage for Villa coarse import, compact import and restoration on three public tracings after the grid-aligned edit](figures/OBJ-primary.png)

Pink shows lost positions. Green in the final column indicates agreement with the reference for **this edit**. The first two columns show why keeping the outline alone is insufficient. Several other methods also matched the final positions with the transfer step. [Full results and counterexamples](RESULTS.md).

## First run

Use a fresh Python 3.12 environment. Run from this directory, with new output names for every invocation. Only the last command requires the optional native Villa converters.

```sh
python -m pip install -r requirements.txt
python -B reproduce.py generated
python -B reproduce.py generated-native --bin /path/to/VC3D/bin
```

The generated example includes a block of masked vertices, a thin slit, an indented edge, partial tiles and a curved surface. Look for 8,262 supported cells, 318 editable faces and 16,524 detailed faces. With the pinned native programs the lifted return matched the full-resolution edited reference. See [reproduction](REPRODUCE.md).

## Work on an authorized surface

Use a separate private folder per input and revision. Keep the source untouched. Choose a data directory with `meta.json`, matching `x.tif`, `y.tif`, `z.tif` and the original `mask.tif` if one exists. The following PowerShell commands assume `$source` and `$bin` already designate those input and native program directories.

```powershell
$prep = python -B papyrus_uv.py prepare $source work-proxy --step 8 | ConvertFrom-Json
$prep
```

Keep the printed preparation receipt SHA-256 separately. Open `work-proxy/surface.obj` in a UV editor. Preserve the XYZ frame, units, vertex order and face winding. Keep one UV pair per vertex. Disable welding, splitting, automatic normalization, mesh modifiers and vertex reordering. Do not rescale to the unit square. Do not change geometry, split texture seams or remove triangles. Save an **edited copy** as `edited.obj`.

In **Blender 4.5.18**, the [scripted example](editor/USAGE.md) uses Y forward, Z up and scale 1 on both import and export. The default axis conversions changed the stored positions on five generated cases. The paired settings preserved both [development examples](editor/RESULTS.md). These checks use Blender's Python interface.

At the time the intended edit is finalized, independently record its SHA-256 with the original preparation receipt hash and source identity. Check the association in the editor or trusted job record. Supply that previously recorded digest as `$editPin`. A bare OBJ carries no trusted source or editor identity. Even matching vertices and faces can refer to another pitch or surface revision. Hashing whatever file is currently present cannot establish that it was the intended edit.

```powershell
$result = python -B papyrus_uv.py restore $source detail --receipt work-proxy/receipt.json --sha256 $prep.sha256 --edited edited.obj --edited-sha256 $editPin | ConvertFrom-Json
$result
```

**Check the before and after raster dimensions** in `before_yx` and `after_yx` (rows, columns). Inspect the UV displacement estimates, warnings and `detail/receipt.json`. A small or zero transfer error means the new mesh follows the supplied UV edit closely. It says nothing about the intended dimensions, authorship or validity of the flattening. A normalized or wrongly scaled chart can be unusable. If dimensions or provenance are wrong, stop and correct the edit. A digest mismatch, changed source, seam, overlap, flipped or collapsed triangle stops the operation.

**Inspect gaps after import.** Keep separate patches well apart in the texture layout. Close islands can become neighbors on a sampled grid even if they were separate on the detailed OBJ. A [four-island counterexample](METHOD.md#inspect-the-sampled-grid) produced nine false cells and a 542-voxel jump with zero reported transfer discrepancy. Counts and dimensions alone missed the join. Inspect components, neighboring 3D distances and narrow slits before use.

When satisfied with the measurements, import **detail/surface.obj** into a new private output directory using these exact options.

```powershell
& "$bin\vc_obj2tifxyz.exe" detail/surface.obj returned.tifxyz --uv-metric --uv-downsample=4
```

Run the optional check from the repository root using the **restore** receipt digest recorded above. Run it on the returned files before using them for interpolation.

```powershell
python -B -m finalcheck $source detail returned.tifxyz --sha256 $result.sha256
$LASTEXITCODE
```

Only exit 0 means the [listed checks](finalcheck/README.md) passed. Exit 1 warns about the returned grid and exit 2 means the check could not reach a decision. Neither a pass nor matching coordinates establish the intended scale or physical continuity.

Check the actual output shape and support, new scale and quality in the intended downstream application. Use the modern importer. The grid checks and experiments here apply to official Windows Villa [54e1f07](https://github.com/ScrollPrize/villa/commit/54e1f07ad8097953035351f4b1db834ee1d59c99). Changes in importer flags or versions can change sample membership. The checked sampling step is approximately four metric UV units. The scale saved by Villa may differ from 0.25 because it is measured from the output XYZ.

## Scope and results

For one controlled UV shear on seven existing public grids, the editable OBJ plus receipt took 1.28 MB total. The same writer needed 57.45 MB for the original full grids. Native returns matched 7,662,350 supported XYZ samples, including exact support and reconstructed quad membership. The original grids and expanded full-density OBJs are required at restoration. This is an editing and interchange saving. It does not reduce the final TIFXYZ or substantial temporary storage.

Most observed stock losses were eroded edges. **No enclosed hole was filled by stride 8 in the real seven-grid panel.** Interior-hole behavior was demonstrated with generated fixtures. Several simple alternatives tied in return accuracy when given the same transfer. One smaller Delaunay proxy also tied. No proof of physical accuracy, improved CT, matched text or all-purpose performance follows. See [results](RESULTS.md), [algorithm and limitations](METHOD.md), and [input provenance](DATA.md).

AI-developed and tested with OpenAI Codex. No manual accuracy adjudication or new imaging. The [MIT license](LICENSE) covers the original software. The [measurements and derived figures](DATA.md) carry separate noncommercial data terms. No meshes, scans, editor binaries or native converters are included. Keep raw geometry and local exports private.
