"""python3 -IB examples/demo.py NEW_DIRECTORY. Creates a fully offline synthetic project."""
from pathlib import Path
import sys

EXAMPLES = Path(__file__).resolve().parent
sys.path.insert(0,str(EXAMPLES.parent))
from windyharness import context, dashboard, duet, parcel
from windyharness.store import encode, load, read


def demo(target):
    target.mkdir(mode=0o700)
    (target/"share").mkdir()
    spec = load(EXAMPLES/"plan.json")
    for name in spec["files"]:
        (target/"share"/name).write_bytes(read(EXAMPLES/"share"/name))
    key = duet.create(target,spec)["task"]
    for _ in range(2):
        context.view(target,"primary","share/scans.csv",field="age_ms",threshold=30)
    with duet.task(target,key) as run:
        run.seal(load(EXAMPLES/"initial.json"))
        client = parcel.Investigator()
        run.send(client,run.preview(full=True)["scope_ticket"],scoped=True)
        result = run.exchange()
        (target/"exchange.json").write_bytes(encode(result))
        # Independently check the counterexample against the source row.
        import csv
        with (target/"share/scans.csv").open() as f:
            bad = [i for i,row in enumerate(csv.DictReader(f),2)
                   if int(row["sent"]) > int(row["now"]) and row["accepted"]=="1"]
        if not bad:
            raise ValueError("No counterexample")
        (target/"check.json").write_bytes(encode({"future_rows":bad}))
        run.decide(dict(method="experiment",finding="Future record accepted.",evidence=["check.json"],
                        unresolved=["Other stations not exercised."]))
        audit = run.audit()
    context.checkpoint(target,"meter",load(EXAMPLES/"checkpoint.json"))
    (target/"panel.json").write_bytes(encode(dashboard.snapshot(target)))
    return audit


if __name__ == "__main__":
    sys.stdout.buffer.write(encode(demo(Path(sys.argv[1]).absolute())) + b"\n")
