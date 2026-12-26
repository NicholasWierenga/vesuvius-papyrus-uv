"""Generate and check the published four-island counterexample without Villa."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from . import fixtures, check_return
else:
    import fixtures, check_return


def demonstration(workspace):
    for case in ("none", "gap6", "gap2"):
        src, restored, analytic = fixtures.make(workspace, case)
        pin = hashlib.sha256((restored / "receipt.json").read_bytes()).hexdigest()
        result = check_return.assess(src, restored, analytic, pin)
        t = result["topology"]
        if not t:
            raise ValueError("fixture was not verified")
        expected = ("WARN", 333, 9, 542) if case == "gap2" else ("PASS", 324, 0, 4)
        observed = (
            result["status"],
            result["complete_quads"]["actual"],
            t["mixed_component_quads"],
            t["maximum_jumps_voxels"]["max_adjacent_jump"],
        )
        if observed != expected or result["points"]["actual"] != 400 or t["gap_quads"] != expected[2]:
            raise ValueError("unexpected synthetic outcome")
        yield dict(
            case=case,
            synthetic=True,
            grid="analytic",
            restore_sha256=pin,
            status=result["status"],
            valid=result["points"]["actual"],
            complete=observed[1],
            mixed=observed[2],
            gap_quads=t["gap_quads"],
            max_jump=observed[3],
        )


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--out", type=Path, help="optional fresh directory for the generated inputs")
    args = p.parse_args()
    if args.out is None:
        with TemporaryDirectory() as tmp:
            records = list(demonstration(Path(tmp)))
    else:
        args.out.mkdir()
        records = list(demonstration(args.out))
    print(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
