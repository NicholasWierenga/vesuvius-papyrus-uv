"""Generated file/receipt fixtures, no TIFXYZ input, native tools or network."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import stat

import payload

HERE = Path(__file__).resolve().parent
OBJ = b"v 0 0 1\nv 1 0 1\nv 0 1 1\nv 1 1 1\nvt 0 0\nvt 1 0\nvt 0 1\nvt 1 1\nf 1/1 2/2 4/4\nf 1/1 4/4 3/3\n"


class CheckPayload(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def prepare(self, step, suffix="", pad=0):
        folder = self.root / f"prep{step}{suffix}"
        folder.mkdir()
        obj = OBJ + b"#" * pad
        (folder/"surface.obj").write_bytes(obj)
        proof = dict(format="papyrus-uv-edit/1", source={k:"a"*64 for k in sorted(payload.PLANES)},
                     shape=[2,2],scale=[.05,.05],step=step,vertices=4,faces=2,complete=1,
                     obj_sha256=hashlib.sha256(obj).hexdigest())
        (folder/"receipt.json").write_bytes(json.dumps(proof,sort_keys=True).encode())
        return folder

    def rewrite(self, folder, **fields):
        f = folder/"receipt.json"
        f.write_text(json.dumps({**json.loads(f.read_bytes()),**fields}),encoding="utf8")

    def command(self,*args):
        return subprocess.run([sys.executable,"-B",str(HERE/"payload.py"),*map(str,args)],
                              capture_output=True,text=True)

    def test_all_files_and_minimum(self):
        d = self.prepare(4)
        core = sum(p.stat().st_size for p in d.iterdir())
        (d/"a.mtl").write_bytes(b"123")
        (d/"nested").mkdir()
        (d/"nested"/".optional").write_bytes(b"12345")
        (d/".hidden").write_bytes(b"")
        before = {p:p.read_bytes() for p in d.rglob("*") if p.is_file()}
        row = payload.compare([d],core)["candidates"][0]
        self.assertEqual(row["minimum_bytes"],core)
        self.assertEqual(row["extra_files"],3)
        self.assertEqual(row["extra_bytes"],8)
        self.assertEqual(row["staged_bytes"],core+8)
        self.assertTrue(row["minimum_fits"])
        self.assertFalse(row["staged_fits"])
        records = {r["name"]:r for r in row["files"]}
        self.assertEqual(records["nested/.optional"]["sha256"],hashlib.sha256(b"12345").hexdigest())
        self.assertEqual(before,{p:p.read_bytes() for p in d.rglob("*") if p.is_file()})

    def test_unordered_and_nonmonotone(self):
        dirs = [self.prepare(8,pad=64),self.prepare(2,pad=12),self.prepare(4)]
        result = self.command(*dirs,"--budget-bytes",0,"--json")
        self.assertEqual(result.returncode,0,result.stderr)
        rows = json.loads(result.stdout)["candidates"]
        self.assertEqual([r["step"] for r in rows],[2,4,8])
        self.assertEqual([r["argument"] for r in rows],[2,3,1])
        self.assertEqual([r["obj_bytes"] for r in rows],[len(OBJ)+12,len(OBJ),len(OBJ)+64])
        self.assertTrue(all(not r["minimum_fits"] for r in rows))
        self.assertNotIn(str(self.root),result.stdout)

    def test_cli_budget_boundary(self):
        p = self.prepare(2)
        size=sum(f.stat().st_size for f in p.iterdir())
        row=payload.compare([p],size)["candidates"][0]
        self.assertTrue(row["minimum_fits"] and row["staged_fits"])
        self.assertNotIn("minimum_fits",payload.compare([p])["candidates"][0])
        self.assertEqual(self.command(p,"--budget-bytes",-1).returncode,2)
        self.assertIn("minimum",self.command(p).stdout)

    def test_tamper_and_restore(self):
        d = self.prepare(8)
        (d/"surface.obj").write_bytes(OBJ+b"#")
        result=self.command(d,"--json")
        self.assertEqual((result.returncode,result.stdout),(2,""))
        restored=self.prepare(2)
        self.rewrite(restored,edited_sha256="a"*64)
        with self.assertRaises(ValueError):payload.compare([restored])

    def test_disagreeing_sources(self):
        a=self.prepare(2)
        source={k:"a"*64 for k in payload.PLANES}
        for i,change in enumerate((dict(source={**source,"mask.tif":"b"*64}),
                dict(source={**source,"x.tif":"c"*64}),dict(shape=[2,3]),dict(scale=[1,1]),
                dict(complete=2),dict(step=True),dict(step=65),dict(vertices=0))):
            b=self.prepare(4,suffix=str(i))
            self.rewrite(b,**change)
            with self.assertRaises(ValueError):payload.compare([a,b])

    def test_disjoint_only(self):
        a=self.prepare(2)
        b=self.prepare(8)
        with self.assertRaises(ValueError):payload.compare([a,a])
        (a/"nested").mkdir()
        with self.assertRaises(ValueError):payload.compare([a,a/"nested"])
        (b/"surface.obj").unlink()
        with self.assertRaises(ValueError):payload.compare([b])
        with self.assertRaises(ValueError):payload.compare(["https://invalid.invalid/prep"])

    def test_linked_sidecar(self):
        a=self.prepare(2)
        # Windows often requires elevated rights to create a symlink.
        for mode,flags in ((stat.S_IFLNK,0),(stat.S_IFDIR,0x400)):
            st=SimpleNamespace(st_mode=mode,st_file_attributes=flags)
            with patch.object(Path,"lstat",return_value=st):
                with self.assertRaises(ValueError):payload.kind(a/"extra")


if __name__=="__main__":unittest.main()
