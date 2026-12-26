# Reproduce the local comparison

## Software and controls

The original runs used Python 3.12.16 on Windows x86-64 with pinned [dependencies](requirements.txt). The study controls also used SciPy 1.18.1. Use an already provisioned environment. Set numerical libraries to one thread.

```powershell
$env:OMP_NUM_THREADS = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
$env:CUDA_VISIBLE_DEVICES = '-1'
python -B -m unittest discover -q
python -B reproduce.py new-synthetic
python -B reproduce.py new-native --bin $bin
```

The integrated tests use only generated surfaces. The native run requires the official [Villa revision 54e1f07](https://github.com/ScrollPrize/villa/commit/54e1f07ad8097953035351f4b1db834ee1d59c99) converters and their runtime libraries. The reference executable SHA-256 values from the official Windows package are

* `vc_tifxyz2obj.exe` — `830db4ff46988394e79ee3a198b16a9f852d13d578ecab601cf832d9fc5447a3`
* `vc_obj2tifxyz.exe` — `8ca9e709e2b3eafe0f4c99d8e61c35399b29c168d2eef6683325223ab4b0bb76`

The moving latest release is insufficient to identify a binary. Historical stable f7756c7 predates both the corrected stride scaling and component restriction. Its coarse UV extent can differ by a factor of eight. Use the current metric exporter and modern importer for the reported numbers.

The original software depends on NumPy, tifffile and a TIFF codec package. The [Blender checks](editor/USAGE.md) have separate optional dependencies. Their test runner starts in the repository root with `python -B -m unittest discover -s editor -p "test_*.py"`. Running the generated fixture alone does not install or invoke Blender. For an independently specified curved edit, follow the [nonlinear example](nonlinear/README.md#reproduce-the-edit).

## Registered example

To repeat the core comparison on an authorized local mesh replace the generated input. For example, use the 841 development surface from [sources.json](sources.json).

```powershell
python -B reproduce.py new-841 --source $mesh841 --bin $bin
```

Choose a fresh destination outside the source. The harness copies the specified grid locally and retains private geometry, logs and `checks.json`. The worked comparison requires scale 0.05, a modest in-memory grid and supported full-reference and proxy outputs. The user-facing prepare and restore commands are independent of this example reader. Check the return dimensions first. Some full native returns exceed two million samples even though their source grids are small.

During integration the example reader stopped on the 9B native return because it used the two-million input limit. This has been corrected. The source limit stays at two million. The comparison can read up to four million output samples when the actual shape matches the registered UV extent. All seven inputs completed the updated example. Tests cover distinct source and return limits and mismatched plane dimensions.

Read `checks.json` for exact source area, editable bytes, native command hashes, output bounds, point and complete-quad differences, shared-location XYZ errors, the postmasked control, and detailed output. Executable failure, mismatched dimensions or an unexpected detailed return fail the example. There are no remote operations. All geometric payloads must remain local.

### Registered coordinates and edit

For each original source-grid vertex (u,v) with column first, initial metric texture coordinates are (20u,20v). Define t as the remainder of v divided by 128. The scripted edit is

```text
U = 20u + 4 min(t, 128−t)
V = 20v
```

This synthetic nonuniform shear preserves orientation and changes direction every 64 rows. The creases align with stride-8 tiles and favor rectangular grids. Apply this function independently to every original vertex of each proxy or control, without using the fine mesh to infer the user's edit. Here it happens to be exact between the candidate's triangle corners. General UV edits need not share that property. The example rereads the released stock OBJ and serializes the edited version with the comparison writer to ensure identical formatting rules. The native reference is the same edit on the full export.

```text
vc_tifxyz2obj INPUT.tifxyz FULL.obj --keep=100
vc_tifxyz2obj INPUT.tifxyz STOCK.obj --keep=1.5
vc_obj2tifxyz EDITED.obj FRESH.tifxyz --uv-metric --uv-downsample=4
```

The third command runs separately on each edited OBJ, including the detailed restoration. No alignment, cleaning, inpainting, store, normalized UVs, source-scale flag or extra caps. The native reader places the grid across **face-referenced** texture bounds. Divide the minimum used U and V by four to obtain the global slot offset in this particular comparison. Both minima and maxima must divide exactly and the return shape must match. Reject unsupported nonintegral alignment for these benchmarks. The global coordinates are specific to these controls. Do not apply this shortcut to arbitrary UV transforms.

At scale 0.05, a complete unedited source cell covers 25 native sample sites, with the first row and last column of a filled rectangle excluded. On the original grid the filled range for one cell is [5u,5u+5) in X and (5v,5v+5] in Y. The fine reference checked this convention directly. Native returned surfaces were compared after embedding both into the union of their true frames. Count added and lost valid positions separately. Recompute a complete quad from four neighboring valid positions before comparing quads. Compare XYZ only on common valid sites. Include losses outside the proxy's cropped bounds. A best-case postmask keeps the intersection of observed and true valid points, then rebuilds quads. An aligned mask by itself has no means to restore omitted samples. The theoretical one-bit-per-slot size in the table excludes registration and the full reference needed to derive it.

## Additional study controls

The packaged example runs the central stock, full, proxy and restoration path. The numeric comparison table also records the following research controls. Third-party implementations and binaries are not distributed. Reproducing every control requires those separate tools or an independent implementation and the pinned inputs.

* `stock1/2/4/8` use keep percentages 100, 25, 6.25 and 1.5. `conservative` retains a stock stride-8 triangle only if its intersection with every unsupported original cell has zero area. `fallback8` retains full tiles but expands each mixed tile to individual complete unit cells, stitching neighbors.
* `dt8` and `dt4` use SciPy Delaunay triangulation in the integer source plane on every unit boundary endpoint plus regular interior vertices. Keep triangles inside the source support and verify recovered boundaries. Cocircular ties depend on Qhull. The default diagonal may differ from the native one.
* `jhr8` uses [jhrch7, commit 36a9ea8](https://github.com/jhrch7/vesuvius-tifxyz-adaptive-export/tree/36a9ea869eaaccba8361061d3f257cc58c3ba8f0) with `export_surface.py INPUT.tifxyz NEW.obj --max-span 8 --fidelity 16`. Count both auxiliary files. For half-grid vertices audit on a doubled grid and convert area back to original units. Some mesh-quality diagnostics require original integer vertices and are left blank for this comparator.
* `lock8` uses meshoptimizer 1.3.0 simplify with LockBorder, original vertex positions and native full-resolution indices, relative target error 1.0 and target index count three times the actual proxy face count. `lockIndices` is an additional explicit boundary-lock run. The accepted count may differ from the budget. Always keep invalid geometry in the comparison. Native import alone is not a proof of valid topology.
* Give compatible competitors the same full-source transfer. For `stock8`, continue the closest complete coarse square's affine texture map up to two strides away using the native diagonal. For isolated surviving coarse half-triangles use the distance to that triangle, extending only its own affine map. This is an analytical regular-grid control. It is not the native SLIM optimization. Validate the detailed result before acceptance. Failed geometry is marked rejected. Empty fields in the numeric table indicate an inapplicable or unrun control.
* `comparison.csv` records exact projected union vs the supported source, directional seam diagnostics, shape, common-point distances, edited global point and complete-quad counts and lifted outcomes. Orientation diagnostics compare proxy normals with local bilinear derivatives and do not establish material inversion. Rough regions use the highest tenth of nonempty 32×32 node tiles ranked by source central second-difference RMS. Small boundary tiles can dominate this diagnostic. The aligned native control, including all omitted samples, is decisive.
* The sizes for unedited methods count their own writers. The full uniform-writer control uses the same ordering and precision as the candidate. `costs.csv` separates preparation and restore timings, the temporary detailed OBJ and final native bytes. It excludes external UV editing and separate reference-building costs. The full-detail result may require more disk and elapsed time than importing the proxy alone.
