"""Generated-only file exercise of the pinned Papyrus UV and residual APIs."""
import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import re
import shutil
import sys

import numpy as np
import tifffile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import residual as r


def surface(where, shape, mask=None, scale=(.25,.25)):
    where.mkdir()
    v,u = np.indices(shape)
    for axis,value in zip("xyz",(1200+4*u,2300+4*v,3500+0*u)):
        tifffile.imwrite(where/(axis+".tif"),value.astype("f4"),metadata=None)
    if mask is not None:
        tifffile.imwrite(where/"mask.tif",np.asarray(mask,"u1")*255,metadata=None)
    r.record(where/"meta.json",dict(type="seg",format="tifxyz",scale=scale,uuid="invented"))
    return where


def obj(p, mesh, coords=None, faces=None):
    io.write(p,mesh.points,mesh.vt if coords is None else coords,mesh.faces if faces is None else faces)
    return p


def index(mesh,u,v):
    return np.flatnonzero((mesh.points[:,:2]==(1200+4*u,2300+4*v)).all(1))


def move(mesh, shifts):
    edited = mesh.vt.copy()
    for p,du in shifts:
        ids = index(mesh,*p)
        assert len(ids)
        edited[ids,0] += du
    return edited


def call(*args):
    out = StringIO()
    with redirect_stdout(out):
        r.main(["--base",str(BASE),*map(str,args)])
    return json.loads(out.getvalue())


def prepare(root,src,step,change):
    prep = root/"old-prepare"
    _,rp = public.deliver(prep,src,step=step)
    mesh = io.read(prep/"surface.obj")
    old = obj(root/"old-edit.obj",mesh,change(mesh))
    kit = root/"kit"
    reply = call("prepare",src,kit,"--receipt",prep/"receipt.json","--receipt-sha256",rp,
                 "--old-edit",old,"--old-sha256",public.digest(old))
    assert reply["sha256"]==public.digest(kit/"lineage.json")
    assert not (kit/"INCOMPLETE").exists()
    return kit,reply["sha256"]


def apply(src,kit,pin,new,dst):
    reply = call("apply",src,kit,dst,"--kit-sha256",pin,"--edited",new,
                 "--edited-sha256",public.digest(new))
    assert reply["sha256"]==public.digest(dst/"summary.json")
    assert not (dst/"INCOMPLETE").exists()
    final = dst/"detail"/"surface.obj"
    assert public.digest(final)==public.digest(dst/"candidate.obj")==reply["report"]["candidate"]
    return io.read(final),reply["report"]


def ordinary(src,prep,edited,dst):
    doc,_ = public.deliver(dst,src,receipt=prep/"receipt.json",pin=public.digest(prep/"receipt.json"),
                           edited=edited,edited_sha256=public.digest(edited))
    assert doc["edited_sha256_checked"]
    return io.read(dst/"surface.obj"),doc


def equal(a,b):
    np.testing.assert_array_equal(r.bits(a),r.bits(b),strict=True)


def reject(name,reason,fn,out=None):
    try:
        fn()
    except (OSError,ValueError) as exc:
        assert re.search(reason,str(exc),re.I),(name,str(exc))
    else:
        raise AssertionError("unexpected acceptance: "+name)
    if out is not None:
        assert not out.exists(),name
    refused.append(name)


def regrid(field):
    # Independent clipped rectangular interpolation on the two-unit anti-diagonal grid.
    h,w=field.shape[:2]
    result=np.empty_like(field)
    for y,x in np.ndindex(h,w):
        u,v=2*(x//2),2*(y//2)
        right,bot=min(u+2,w-1),min(v+2,h-1)
        a=(x-u)/max(1,right-u)
        b=(y-v)/max(1,bot-v)
        if a+b<=1:
            result[y,x]=(1-a-b)*field[v,u]+a*field[v,right]+b*field[bot,u]
        else:
            result[y,x]=(a+b-1)*field[bot,right]+(1-b)*field[v,right]+(1-a)*field[bot,u]
    return result


def main_case(root):
    src=surface(root/"input.tifxyz",(14,14))
    kit,kp=prepare(root,src,3,lambda m:move(m,[((3,3),3),((13,3),1.5)]))
    seed=io.read(kit/"seed.obj")
    base=io.read(kit/"baseline"/"surface.obj")
    fine=root/"manual-step1"
    public.deliver(fine,src,step=1)
    y,x=np.indices((14,14))
    def hat(s,u,v):
        return np.maximum(0,s-np.maximum.reduce((abs(u),abs(v),abs(u+v))))
    before=4*x+hat(3,x-3,y-3)+(x==13)*.5*np.maximum(0,3-abs(y-3))
    field=np.stack([before,4*y],axis=-1)
    equal(base.vt,field.reshape(-1,2))
    assert len(seed.vt)==64 and len(base.vt)==196
    results={}
    for name,amount in (("noop",0),("nudge",2)):
        delta=hat(2,x-10,y-10)*(amount/2)
        target=field.copy()
        target[...,0]+=delta
        edit=kit/"seed.obj" if amount==0 else obj(root/"edited.obj",seed,move(seed,[((10,10),amount)]))
        direct,direct_doc=ordinary(src,kit/"proxy",edit,root/("absolute-"+name))
        equal(direct.vt,regrid(target).reshape(-1,2))
        out=root/("residual-"+name)
        actual,proof=apply(src,kit,kp,edit,out)
        equal(actual.vt,target.reshape(-1,2))
        equal(actual.vt[:,1],base.vt[:,1])
        outside=~delta.ravel().astype(bool)
        equal(actual.vt[outside],base.vt[outside])
        np.testing.assert_array_equal(actual.faces,base.faces)
        np.testing.assert_array_equal(actual.points,base.points)
        manual=obj(root/("hand-"+name+".obj"),base,target.reshape(-1,2))
        known,hand_doc=ordinary(src,fine,manual,root/("manual-"+name))
        equal(actual.vt,known.vt)
        assert proof["candidate"]==hand_doc["obj_sha256"]
        if not amount:assert proof["candidate"]==public.digest(kit/"baseline"/"surface.obj")
        err=np.linalg.norm(direct.vt-actual.vt,axis=1)
        changed=(direct.vt!=base.vt).any(axis=1)
        assert err[3*14+3]==1 and err[3*14+13]==.5 and err.max()==1
        assert (err!=0).sum()==14 and (err**2).sum()==4.25
        assert proof["support_vertices"]==proof["changed_vertices"]==(7 if amount else 0)
        assert not proof["outside_support_changes"]
        results[name]=dict(ordinary_changed=int(changed.sum()),
            ordinary_off_target=int((changed&outside).sum()),
            ordinary_error_max=float(err.max()),ordinary_squared_error=float((err**2).sum()),
            ordinary_different_faces=int(np.any(err[base.faces]!=0,axis=1).sum()),
            crossing_count=direct_doc["warp"]["crossing_points"],
            keep_old_squared_error=float((delta**2).sum()),
            residual_changed=proof["changed_vertices"],residual_off_target=proof["outside_support_changes"],
            residual_changed_faces=int((delta.ravel()[base.faces]!=0).any(axis=1).sum()),
            manual_step1_same_bytes=True)
        assert results[name]["crossing_count"]>0
    # Exact difference at a clipped 1x2 rectangle edge crossing (u=12.5,v=3).
    f=field[...,0]
    gap=(f[3,12]+f[3,13]-f[4,12]-f[2,13])/2
    assert gap==.25
    results.update(seed_vertices=len(seed.vt),full_vertices=len(base.vt),
                   seed_bytes=(kit/"seed.obj").stat().st_size,
                   detailed_bytes=(kit/"baseline"/"surface.obj").stat().st_size,
                   baseline_crossing_difference=float(gap),
                   retained_kit_bytes=sum(p.stat().st_size for p in kit.rglob("*") if p.is_file()))
    return results,src,kit,kp


def adverse(root,src,kit,kp):
    rejected=root/"no-output"
    seed=io.read(kit/"seed.obj")
    def run(edit=kit/"seed.obj",k=kit,pin=kp,source=src,edited_pin=None,**kwargs):
        return r.deliver(BASE,source,rejected,kit=k,kit_sha256=pin,edited=edit,
                         edited_sha256=edited_pin or public.digest(edit),**kwargs)
    def bad(name,reason,*args,**kwargs):
        reject(name,reason,lambda:run(*args,**kwargs),rejected)
    bad("wrong-kit-pin","sha-256",pin="0"*64)
    bad("wrong-edit-pin","sha-256",edited_pin="f"*64)
    bad("unseeded","pristine",kit/"proxy"/"surface.obj")
    bad("mixed-modes","complete argument",old_edit=kit/"seed.obj")
    bad("proxy-fold","determinant|overlap",obj(root/"flip.obj",seed,move(seed,[((10,10),9)])))
    fine_fold=obj(root/"fine-fold.obj",seed,move(seed,[((4,4),-6.5)]))
    _,control=ordinary(src,kit/"proxy",fine_fold,root/"valid-absolute")
    assert control["fine"]["min_determinant"]>0
    bad("fine-only-fold","nonpositive UV determinant",fine_fold)
    bad("winding","winding",obj(root/"winding.obj",seed,faces=seed.faces[:,::-1]))
    moved=io.read(kit/"seed.obj")
    moved.points[3,0]+=1
    bad("wrong-position","XYZ",obj(root/"xyz.obj",moved))
    txt=(kit/"seed.obj").read_text("ascii")
    badtxt=root/"bad.obj"
    r.put(badtxt,txt.replace("vt 40 40\n","vt nan 40\n").encode())
    bad("nonfinite","nonfinite",badtxt)
    precision=root/"precision.obj"
    lines=txt.splitlines()
    for i,s in enumerate(lines):
        if s.startswith("vt "):
            _,u,v=s.split()
            lines[i]=f"vt {float(u)+32768.0014:.9f} {v}"
    r.put(precision,("\n".join(lines)+"\n").encode())
    bad("text-precision","rounding",precision)
    alias=root/"rounded.obj"
    r.put(alias,txt.replace("vt 40 40\n","vt 40.00000001 40\n").encode())
    doc,_=run(alias)
    assert doc["raw_only_components"]==1 and doc["candidate"]==doc["baseline"]
    rejected.rename(root/"sub-ulp-report")
    new_src=surface(root/"changed-source",(14,14),np.ones((14,14),bool))
    bad("added-mask","reproduce|source",source=new_src)
    fake=root/"fake-kit"
    shutil.copytree(kit,fake)
    (fake/"INCOMPLETE").touch()
    bad("partial-kit","incomplete",k=fake)
    bad("partial-parent","incomplete",fake/"baseline"/"surface.obj")
    (fake/"INCOMPLETE").unlink()
    fake_seed=fake/"seed.obj"
    fake_seed.write_bytes((root/"edited.obj").read_bytes())
    bad("seed-tamper","reconstruction",k=fake)
    forged=json.loads((fake/"lineage.json").read_bytes())
    forged["seed"]=public.digest(fake_seed)
    (fake/"lineage.json").write_bytes(json.dumps(forged,sort_keys=True,indent=2).encode()+b"\n")
    bad("repinned-forgery","reconstruction",k=fake,pin=public.digest(fake/"lineage.json"))
    def wrong(p,sha):
        return r.deliver(BASE,src,rejected,receipt=p,receipt_sha256=sha,
                         old_edit=kit/"parent.obj",old_sha256=public.digest(kit/"parent.obj"))
    p=kit/"proxy"/"receipt.json"
    reject("other-step-receipt","count|topology",lambda:wrong(p,public.digest(p)),rejected)
    reject("parent-pin","sha-256",lambda:wrong(kit/"parent.json","a"*64),rejected)
    old=json.loads((kit/"parent.json").read_bytes())
    old["policy"]="unauthorized change"
    p=root/"mutated.json"
    pin=r.record(p,old)
    reject("mutated-receipt","reproduce",lambda:wrong(p,pin),rejected)
    def no_flush(*args):
        assert (rejected/"INCOMPLETE").is_file()
        raise OSError("simulated flush")
    reject("publication","simulated flush",lambda:run(on_ready=no_flush))
    assert (rejected/"INCOMPLETE").exists()
    reject("overwrite-incomplete","fresh",run)
    assert not list(root.glob(".residual-*"))


def contacts(root):
    root.mkdir()
    mask=np.array([[int(t) for t in s] for s in ("00111","00111","11111","11100","11100")],bool)
    src=surface(root/"fan.tifxyz",mask.shape,mask)
    kit,kp=prepare(root,src,1,lambda m:m.vt)
    seed=io.read(kit/"seed.obj")
    ids=index(seed,2,2)
    assert len(ids)==2 and len(seed.points)==8
    shifted=move(seed,[((2,2),.5)])
    edit=obj(root/"both.obj",seed,shifted,seed.faces[::-1][:,[1,2,0]])
    new,_=apply(src,kit,kp,edit,root/"accepted")
    both=index(new,2,2)
    assert len(new.vt)==18 and len(both)==2 and (new.vt[both,0]==8.5).all()
    faces=seed.faces.copy()
    a,b=[tuple(np.argwhere(faces==id_)[0]) for id_ in ids]
    faces[a],faces[b]=faces[b],faces[a]
    assert np.array_equal(seed.points[faces],seed.points[seed.faces])
    def fail(path):
        return r.deliver(BASE,src,root/"invalid",kit=kit,kit_sha256=kp,edited=path,
                         edited_sha256=public.digest(path))
    mixed=obj(root/"mixed.obj",seed,faces=faces)
    reject("wrong-fan","topology",lambda:fail(mixed),root/"invalid")
    shifted[ids[1],0]-=.5
    split=obj(root/"different.obj",seed,shifted)
    reject("ambiguous-fan","overlap|inconsistent|ambiguous",lambda:fail(split),root/"invalid")
    return dict(proxy=len(seed.points),returned=len(new.points),separate_contact_ids=len(both))


def irregular(root):
    """Independent rational evaluator on a clipped chart with holes and a notch."""
    from fractions import Fraction as Q

    root.mkdir()
    live=np.ones((12,14),bool)
    live[4,4]=live[7,10]=False
    live[:3,9]=False
    src=surface(root/"masked.tifxyz",live.shape,live,(.2,.3))
    kit,kp=prepare(root,src,5,lambda m:move(m,[((0,0),.125)]))
    old=io.read(kit/"baseline"/"surface.obj")
    seed=io.read(kit/"seed.obj")
    new=move(seed,[((6,6),.25),((13,6),.375)])
    iy=index(seed,8,6)
    assert len(iy)==1
    new[iy,1]-=.75
    edit=obj(root/"new.obj",seed,new)
    adjusted=io.read(edit)
    out,proof=apply(src,kit,kp,edit,root/"result")
    def lattice(m):
        return ((m.points[:,:2]-[1200,2300])/4).astype('i8')
    def area(a,b,c):
        return int((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))
    uv=lattice(seed)
    knots={tuple(map(int,xy)):i for i,xy in enumerate(lattice(old))}
    required=set()
    for v,u in np.ndindex(11,13):
        if live[v:v+2,u:u+2].all():
            required.update(((u,v),(u+1,v),(u,v+1),(u+1,v+1)))
    assert required==set(knots) and len(knots)==len(old.vt)
    equal(seed.vt,old.vt[[knots[tuple(q)] for q in uv]])
    target=old.vt.copy()
    hit=set()
    for q,j in knots.items():
        values=set()
        for face in seed.faces:
            a,b,c=uv[face]
            weights=(area(q,b,c),area(a,q,c),area(a,b,q))
            if min(weights)<0:
                continue
            den=area(a,b,c)
            assert sum(weights)==den and den>0
            delta=tuple(sum(Q(w,den)*(Q(float(adjusted.vt[k,d]))-Q(float(seed.vt[k,d])))
                            for w,k in zip(weights,face)) for d in (0,1))
            values.add(delta)
        assert len(values)==1
        for axis,d in enumerate(values.pop()):
            if d:
                hit.add(j)
                target[j,axis]=float(Q(float(target[j,axis]))+d)
    equal(out.vt,target)
    assert proof["support_vertices"]==len(hit) and not proof["outside_support_changes"]
    return dict(incident=len(required),controls=len(seed.vt),influenced=len(hit),rational_match=True)


def numbers(root):
    root.mkdir()
    src=surface(root/"small.tifxyz",(3,3))
    kit,kp=prepare(root,src,1,lambda m:m.vt+[1,0])
    m=io.read(kit/"seed.obj")
    new=m.vt.copy()
    new[new[:,0]==1,0]=2.**-60
    edit=obj(root/"tiny.obj",m,new)
    mesh,_=apply(src,kit,kp,edit,root/"tiny")
    assert np.all(mesh.vt[::3,0]==2.**-60)
    edits=move(m,[((0,0),1),((0,2),-1)])
    mesh,proof=apply(src,kit,kp,obj(root/"opposites.obj",m,edits),root/"cancel")
    assert mesh.vt[3,0]==1 and proof["support_vertices"]>proof["changed_vertices"]
    return dict(tiny_midpoint_exact=True,cancelled_midpoint_unchanged=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("--base",required=True,type=Path)
    parser.add_argument("--scratch",required=True,type=Path)
    opts=parser.parse_args()
    r.need(__debug__,"enable assertions")
    BASE=r.bind(opts.base)
    public,io=r.app,r.io
    refused=[]
    root=opts.scratch.absolute()
    assert root.parent.resolve(strict=True)==root.parent and not root.is_relative_to(BASE)
    root.mkdir()
    report,src,kit,kp=main_case(root)
    adverse(root,src,kit,kp)
    report.update(contacts=contacts(root/"fans"),numbers=numbers(root/"numeric"),
                  irregular=irregular(root/"irregular"),refusals=refused)
    r.record(root/"test-report.json",report)
    print(json.dumps(report,sort_keys=True))
