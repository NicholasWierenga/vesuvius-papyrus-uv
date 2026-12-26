# A compact mesh in a flattening solver

**The primary trial stopped at its resource screen on both development surfaces.** A later diagnostic reduced typical position error relative to direct import on both surfaces. Only PHerc. 841 met the required no-loss criterion in that diagnostic.

## Task

The [fiber-sheet process](https://github.com/jeff-j-chen/fiber-sheet/blob/0c53705da20143cc174fcbb093bb84d723d8b04e/README.md#L331-L341) motivated the comparison. We used a separate Python adapter to [libigl](https://libigl.github.io/libigl/) 2.6.3 and [SLIM](https://doi.org/10.1145/2983621). We neither ran nor supply the authors’ scripts. This note reports an experiment. It does not establish adoption or reproduce another operator’s environment.

On two previously used development surfaces, we optimized the full Villa mesh and a step-8 proxy separately. Both started at grid UVs, ran 50 symmetric Dirichlet updates with zero boundary penalty and the longest boundary loop, and subtracted each UV minimum separately. The compact edit fed a direct import and a full-geometry restoration. The four solves and two restorations completed.

The predeclared check rejected all six native imports because potential fallback dimensions exceeded 16 million sites. The requested dimensions fit under 49,000. A later diagnostic verified the source sizing branch on a small probe before importing the same six files with Villa 54e1f07 and `--tifxyz-source` under process limits. No fallback occurred. This branch differs from the metric grid used by the [return checker](finalcheck/README.md). The original refusals stand.

## Diagnostic readback

We evaluated the compact UV layout at original vertices and at the centroids of the two triangles per full cell. Bilinear sampling required every contributing tap. RMS errors use only points supported in both returns, in input XYZ units. The full input also provided the original geometry for restoration.

| Tracing and query | Both / planned | Direct only | Restored only | RMS direct | RMS restored |
|---|---:|---:|---:|---:|---:|
| 841 vertices | 35,794 / 36,807 | 0 | 0 | 15.298 | 1.599 |
| 841 interiors | 71,580 / 72,676 | 0 | 0 | 14.856 | 0.911 |
| 343 vertices | 25,784 / 26,875 | 0 | 0 | 14.347 | 1.350 |
| 343 interiors | 51,533 / 52,708 | 2 | 0 | 13.910 | 0.612 |

On 343, snapping to the native grid left two interior queries without a required tap in the restored return. The two native grids themselves differed at two sample sites. On both cases the restored layout had higher 95th-percentile anisotropy than the independent full solve. Restoring geometry improves the readback of this particular compact edit while retaining its layout errors. No claim of better flattening, faster human work or improved reading follows.

See the [data authors, scope and terms](DATA.md). These are aggregate observations from AI-assisted analysis. No solver scripts, geometry or binaries accompany this note.
