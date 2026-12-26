"""Independent source lattice checks, using the released exact projected-area audit."""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
import tifffile
from bench import HERE, load, save, check, digest

p=argparse.ArgumentParser(description=__doc__)
for key in ("release","source","run","output"):
    p.add_argument("--"+key, type=Path, required=True)
a=p.parse_args()
for f,h in load(HERE/"software.json").items():
    check(digest(a.release/f)==h,"release changed")
sys.path.insert(0,str(a.release.resolve()))
import patchobj as io
import oracle
import papyrus_uv as app

xyz,valid,scale,pins=io.load_surface(a.source)
check(pins==load(HERE/"source.json")["sha256"],"source changed")
complete=io.complete(valid)
rows={}
for name,rel in {"full":"full/input.obj","raw":"before/stock.obj","adaptive":"adaptive/proxy/surface.obj",
                 "stock4":"stock4/input.obj","stock8":"stock8/input.obj"}.items():
    mesh=io.pruned(io.read(a.run/rel))
    points=mesh.vt/20
    check(np.array_equal(points,np.rint(points)),"unexpected off-lattice input")
    uv=points.astype(np.int64)
    check(np.all(uv>=0) and np.all(uv<valid.shape[::-1]),"outside grid")
    d=mesh.points.astype(float)-io.sample(xyz,uv)
    row=oracle.audit(complete,uv[mesh.faces])
    row.update(vertices=len(uv),distinct_uv=len(np.unique(uv,axis=0)),
               changed_xyz=int(np.any(d!=0,axis=1).sum()),max_difference=float(np.linalg.norm(d,axis=1).max()))
    ids=uv[:,1]*valid.shape[1]+uv[:,0]
    keys=app.canonical(ids[mesh.faces])
    if name=="full":
        ref_ids,ref_keys=np.sort(ids),keys
    row.update(vertex_set_equal=bool(np.array_equal(np.sort(ids),ref_ids)),
               oriented_faces_equal=bool(np.array_equal(keys,ref_keys)))
    rows[name]=row
    print(name,{k:row[k] for k in ("retained_area","added_area","removed_area","removed_cells","added_cells",
                                  "empty_valid_cells","overlap_area","changed_xyz","max_difference",
                                  "vertex_set_equal","oriented_faces_equal")})
out={"projected":rows}
# Independent word and validity comparison without the scoring module.
def decode(path):
    data=np.stack([tifffile.imread(path/(axis+".tif"),maxworkers=1) for axis in "xyz"],axis=-1)
    support=np.all(np.isfinite(data)&(data>=0),axis=-1)&(data[...,2]>0)
    if (path/"mask.tif").exists():support &= tifffile.imread(path/"mask.tif")!=0
    cells=sum(support[i:i+support.shape[0]-1,j:j+support.shape[1]-1].astype(int) for i in (0,1) for j in (0,1))==4
    return data,support,cells
ref,s,c=decode(a.run/"full/native.tifxyz")
for name,rel in (("adaptive","adaptive/native.tifxyz"),("formula","formula/native.tifxyz"),("direct","adaptive/direct.tifxyz")):
    data,v,q=decode(a.run/rel)
    err=np.linalg.norm(data[v&s].astype(float)-ref[v&s],axis=1)
    row=dict(raw_words_changed=int((data.view(np.uint32)!=ref.view(np.uint32)).sum()),changed_valid=int((v!=s).sum()),
             changed_cells=int((q!=c).sum()),p95=float(np.percentile(err,95)),above=int((err>.01).sum()))
    print(name,row)
    out[name]=row
out["detail_equals_formula_obj"]=digest(a.run/"adaptive/detail/surface.obj")==digest(a.run/"formula/edited.obj")
print("same OBJ by bytes",out["detail_equals_formula_obj"])
save(a.output,out)
