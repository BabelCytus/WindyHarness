"""Four offline paths on the same fixture. Measures actual UTF-8 bytes, never infers subscription cost."""
import csv
import io
from pathlib import Path
import tempfile
from time import perf_counter_ns

from . import broker, context, duet, parcel
from .store import digest, encode, require

MODES = dict(a="blind", b="blind", c="engineering", d="research")


def run_group(root, group, files, blind_adapter=None):
    start = perf_counter_ns()
    share = root / "share"
    share.mkdir(parents=True)
    for name, text in files.items():
        (share / name).write_bytes(text.encode())
    split = group in ("c","d")
    spec = dict(mode=MODES[group], revision="v1", goal=parcel.GOAL, classification="synthetic",
                files=list(files) if split else [])
    key = duet.create(root, spec)["task"]
    packets = []
    # Same two visits (investigate, verify) to both objects in the unsplit conditions.
    # Charge references, summaries and evidence, including repeated small ones.
    for visit in range(2):
        for name, value in files.items():
            if name == "reader.py" and split:
                continue
            if group == "a":
                body = value.encode()
            else:
                options = dict(field="age_ms",threshold=30) if name.endswith(".csv") else {}
                body = encode(context.view(root,"primary","share/"+name,**options))
            packets.append(dict(name=name, visit=visit, bytes=len(body), sha256=digest(body)))
    local = parcel.primary(files["scans.csv"],split)
    # The numerical workspace returns the primary's own counterexamples with line references.
    if group != "a":
        for n in local["failures"]:
            packet = context.view(root, "primary", "share/scans.csv", first=int(n),last=int(n))
            packets.append(dict(name="excerpt",visit=0,bytes=len(encode(packet)),sha256=digest(encode(packet))))
    remote = parcel.Investigator()
    with duet.task(root, key) as run:
        run.seal(local)
        if split:
            run.send(remote, run.preview(full=True)["scope_ticket"], scoped=True)
        else:
            client = blind_adapter(root,local,remote) if blind_adapter else remote
            run.send(client, run.preview()["request"])
        first = run.exchange()["neon"][0]
        verified = []
        if group == "d":
            rows = list(csv.DictReader(io.StringIO(files["scans.csv"])))
            for line in first["failures"]:
                row = rows[int(line)-2]
                if row["station"] != row["expected"]:
                    verified.append(parcel.paired_control(row))
            run.challenge(dict(dispute="Can equal weights identify a station?",
                               excerpt="Local timing checks leave origin open.",
                               test="Change only station and reproduce the receiver output.",
                               new_evidence=encode(verified).decode()))
            run.send(remote,run.preview()["request"])
            run.exchange()
        result = run.exchange()
        observations = [run.log.body(e) for e in run.log.items("tools")]
        findings = sorted({int(i) for opinion in [local, first] for i in opinion["failures"]})
        evidence = [dict(line=i,sha256=digest(files["scans.csv"].encode())) for i in findings]
        proof = dict(lines=findings, control=verified, evidence=evidence)
        (root / "verification.json").write_bytes(encode(proof))
        run.decide(dict(method="experiment",finding="Reproduce the listed acceptances locally",
                        evidence=["verification.json"],unresolved=["outside this fixture"]))
        audit = run.audit()
        require(audit["check"] == "integrity_only", "Evidence changed")
    return dict(group=group, manifest=broker.inventory(files), packets=packets, findings=findings,
                evidence=evidence, roles=run.status()["roles"], observations=observations, reports=result,
                control=verified, remote_bytes=sum(remote.received), response_bytes=sum(remote.responses),
                local_exchange_bytes=len(encode(result)), workflow_ns=perf_counter_ns()-start)


def oracle(csv_text):
    """Independent grader, run only after all candidates have persisted predictions."""
    truth = {}
    for n, values in enumerate(list(csv.reader(io.StringIO(csv_text)))[1:], 2):
        station, wanted, *numbers = values
        now, sent, seq, floor, _mass, _target, _age, accepted = map(int,numbers)
        if not accepted:
            continue
        for label, fail in (("future", sent>now), ("expired", sent<now-30),
                            ("station", station!=wanted), ("replay", seq<floor+1)):
            if fail:
                truth[n] = label
    return truth


def grade(result, files):
    truth = oracle(files["scans.csv"])
    rows = set(result["findings"])
    opinions = result["reports"]
    initial = opinions["neon"][0]
    conditions = {"monotonic ms","inclusive [0,30]","same station","strictly increasing sequence"}
    supplied = set(opinions["codex"]["assumptions"]) | set(initial["assumptions"])
    seen, repeated = set(), 0
    for packet in result["packets"]:
        key = (packet["name"],packet["sha256"])
        if key in seen:
            repeated += packet["bytes"]
        seen.add(key)
    traced = {e["line"] for e in result["evidence"] if e["sha256"] == digest(files["scans.csv"].encode())}
    tools = [x["action"]["op"] for step in result["observations"] for x in step["observations"]]
    independent = set(map(int, initial["failures"]))
    paired = any(c["identity_changed"] and c["original"] and c["corrected"] for c in result["control"])
    return dict(found=len({truth[n] for n in rows & truth.keys()}), false_positive=len(rows-truth.keys()),
                false_release=len(truth.keys()-rows), missing=len(conditions-supplied), untraced=len(rows-traced),
                bytes=sum(p["bytes"] for p in result["packets"]), repeated=repeated,
                investigations=len(tools) if "read" in tools else 0,
                recalc=int("calc" in tools and independent == set(truth)),
                challenge=int(paired and len(opinions["neon"]) > 1 and bool(opinions["questions"])))


def benchmark(blind_adapter=None):
    files = parcel.fixture()
    with tempfile.TemporaryDirectory() as tmp:
        outputs = {g:run_group(Path(tmp).resolve()/g, g, files, blind_adapter) for g in MODES}
    return dict(kind="scripted_offline", blind_path="host_fixture" if blind_adapter else "portable",
                inputs=files, runs=outputs,
                scores={g:grade(out,files) for g,out in outputs.items()})


def access(reader=context):
    """Count bytes delivered by file reads. Do not count index files, OS read-ahead or model traffic."""
    from contextlib import contextmanager
    from unittest.mock import patch

    count = 8192
    locations = [2, 126, 517, 1025, 2047, 4091, 6834, 8188]
    raw = "".join(f"{n:05d} µ"+"x"*1015+"\n" for n in range(1,count+1)).encode()
    expected = raw.decode().splitlines()
    require(len(raw)==count*1024,"unexpected source geometry")
    original = reader.opened
    results = []
    seen = 0

    class Measure:
        def __init__(self,stream):
            self.stream = stream

        def readline(self):
            nonlocal seen
            row = self.stream.readline()
            seen += len(row)
            return row

        def __iter__(self):
            return iter(self.readline,b"")

        def seek(self, offset):
            return self.stream.seek(offset)

    @contextmanager
    def monitor(project, name):
        require(name=="synthetic.log","unrelated source")
        with original(project,name) as stream:
            yield Measure(stream)

    with tempfile.TemporaryDirectory() as tmp,patch.object(reader,"opened",monitor):
        root = Path(tmp).resolve()
        (root/"synthetic.log").write_bytes(raw)
        sha = digest(raw)
        for i, n in enumerate([None,*locations,locations[-1]]):
            before = seen
            options = {"terms":["µ"]} if n is None else {"first":n,"last":n+2}
            view = reader.view(root,"operator","synthetic.log",**options)
            if n is None:
                valid = view["content"]["counts"]=={"µ":count} and view["content"]["lines"]==count
            elif i==len(locations)+1:
                expected_read = len(raw) if reader.RECHECK_CONTENT else 0
                valid = "content" not in view and view["unchanged"] and seen-before == expected_read
            else:
                valid = view["content"]=="\n".join(expected[n-1:n+2]) and not view["unchanged"]
            results.append(dict(first=n,source_bytes=seen-before,packet_sha256=digest(encode(view)),
                                verified=valid and view["sha256"]==sha))
    return dict(kind="local_read_bytes",source_bytes=len(raw),source_sha256=sha,
                total_read_bytes=seen,observations=results)
