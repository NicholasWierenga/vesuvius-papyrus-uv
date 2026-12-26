"""Blender 4.5.18 UV Data Transfer control. Only two trusted prepared OBJ files.
Use isolated disposable bpy and the sibling editor/blender_edit.py helpers.
"""
import argparse
from pathlib import Path
import json, sys, time, hashlib

def require(test,msg):
    if not test:
        raise ValueError(msg)

def run(a,r):
    base=a.editor.resolve(strict=True)
    require(hashlib.sha256((base/"blender_edit.py").read_bytes()).hexdigest()=="e54aa7f7b6b33085fc5b54970b230df7d91952375614d9aba2f022f2aafc11e4","Unexpected editor")
    sys.path.insert(0,str(base))
    import blender_edit as e
    import bpy
    require(bpy.app.background and not bpy.data.filepath,"headless startup required")
    require(bpy.app.version==(4,5,18) and bpy.app.build_hash==b"4b433dc91dcc","wrong Blender")
    r.update(build=bpy.app.build_hash.decode(),version=bpy.app.version_string)
    require('FINISHED' in bpy.ops.wm.read_factory_settings(use_empty=True),"empty startup")
    p=bpy.context.preferences
    p.filepaths.use_scripts_auto_execute=False
    p.system.use_online_access=False
    require(not (p.filepaths.use_scripts_auto_execute or p.system.use_online_access or bpy.app.online_access),"offline only")
    scene=bpy.context.scene
    require(len(scene.objects)==0 and scene.unit_settings.scale_length==1.0,"unexpected scene")
    r['import']=dict(e.READER)
    r['export']=dict(e.WRITER,export_selected_objects=True)
    def read(path,label):
        r['phase']=label
        t=time.perf_counter()
        e.local_only(path)
        e.no_dependencies(path)
        before={ob.as_pointer() for ob in scene.objects}
        require('FINISHED' in bpy.ops.wm.obj_import(filepath=str(path),**e.READER),"OBJ import")
        bpy.context.view_layer.update()
        add=[ob for ob in scene.objects if ob.as_pointer() not in before]
        require(len(add)==1 and add[0].type=='MESH',"single mesh required")
        ob=add[0]
        require(len(ob.data.uv_layers)==1 and ob.data.uv_layers.active is not None,"need existing UVs")
        require(ob.matrix_world.is_identity and not ob.modifiers,"identity world transform required")
        stats,geom,uv=e.summarize(ob)
        r[label]={k:stats[k] for k in ('vertices','faces','corners','uv_layers','object_matrix')}
        r[label]['read_and_check_s']=time.perf_counter()-t
        return ob,geom,uv
    src,sg,suv=read(a.source,'source')
    dst,dg,duv=read(a.target,'target')
    require(src.data!=dst.data and dst.mode=='OBJECT' and len(scene.objects)==2,"expected two separate meshes")
    r['phase']='modifier'
    for ob in scene.objects:ob.select_set(ob==dst)
    bpy.context.view_layer.objects.active=dst
    require(list(bpy.context.selected_objects)==[dst],"select only full target")
    start=time.perf_counter()
    m=dst.modifiers.new("UV transfer",'DATA_TRANSFER')
    m.object=src
    m.use_object_transform=True
    m.use_loop_data=True
    m.data_types_loops={'UV'}
    m.loop_mapping='POLYINTERP_NEAREST'
    m.layers_uv_select_src=src.data.uv_layers.active.name
    m.layers_uv_select_dst=dst.data.uv_layers.active.name
    m.mix_mode='REPLACE'
    m.mix_factor=1.0
    m.use_max_distance=False
    m.islands_precision=0.0
    r["modifier"]={x:getattr(m,x) for x in ('use_object_transform','use_loop_data','loop_mapping','layers_uv_select_src','layers_uv_select_dst','mix_mode','mix_factor','use_max_distance','islands_precision','use_vert_data','use_edge_data','use_poly_data','vertex_group')}
    r["modifier"]["types"]=list(m.data_types_loops)
    r["modifier"]["poly_types"]=list(m.data_types_polys)
    r["modifier"]["mapping_label"]=m.bl_rna.properties['loop_mapping'].enum_items[m.loop_mapping].name
    bpy.context.view_layer.update()
    r['apply_defaults']=e.settings(bpy.ops.object.modifier_apply,{})
    r['phase']='apply'
    rc=bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.context.view_layer.update()
    r['transfer_apply_s']=time.perf_counter()-start
    r['apply']=list(rc)
    require('FINISHED' in rc and not dst.modifiers,"transfer failed")
    _,sg2,suv2=e.summarize(src)
    _,dg2,duv2=e.summarize(dst)
    r['source_same']=(sg,suv)==(sg2,suv2)
    r['geometry_same']=dg2==dg
    r['uv_changed']=duv!=duv2
    require(r['source_same'] and r['geometry_same'] and dst.matrix_world.is_identity,"unexpected geometry change")
    r['phase']='export'
    start=time.perf_counter()
    require('FINISHED' in bpy.ops.wm.obj_export(filepath=str(a.output),**r['export']),"export")
    r['export_s']=time.perf_counter()-start
    require(a.output.is_file() and a.output.stat().st_size,"missing output")
    r.update(phase='done',ok=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('source','target','editor','output','receipt'):p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args()
    require(not a.output.exists() and not a.receipt.exists(),"fresh paths")
    r={'ok':False,'phase':'initial'}
    try:
        run(a,r)
    except Exception as ex:
        r['error']=str(ex)
        raise
    finally:
        a.receipt.write_text(json.dumps(r,indent=2,allow_nan=False)+'\n',encoding='utf8')
