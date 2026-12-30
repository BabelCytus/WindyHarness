"""Synthetic parcel receiver and scripted researchers. They never receive the grader's labels."""
import csv
import inspect
import io
import json

from . import duet
from .store import encode

GOAL = ("Audit the receiver on one monotonic millisecond clock. Demand a matching station, "
        "age in [0,30] ms and a sequence above the last accepted one. Find unsafe acceptances.")
CLOCK = "monotonic ms"
BOUND = "inclusive [0,30]"
STATION = "same station"
SEQUENCE = "strictly increasing sequence"


def receive(station, expected, now, sent, seq, previous, grams, target):
    return grams == target


def fixture(count=384):
    """Only direct observations, no defect labels, previous answers or score tables."""
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(("station","expected","now","sent","seq","previous","grams","target","age_ms","accepted"))
    for i in range(count):
        stamp, seq, prior = 1000 + i * 41, 200 + i, 199 + i
        age, station, weight = i % 31, "east", 400 + i % 7
        if i == 17:
            age = -1
        if i == 104:
            age = 31
        if i == 230:
            station = "west"
        if i == 307:
            seq = prior
        args = station, "east", stamp, stamp-age, seq, prior, weight, weight
        writer.writerow((*args, age, int(receive(*args))))
    return {"reader.py":inspect.getsource(receive), "scans.csv":stream.getvalue()}


def primary(csv_text, shared):
    """The baseline inspects every guard. The split version checks timing and positive controls."""
    flagged, boundaries = [], set()
    for line, row in enumerate(csv.DictReader(io.StringIO(csv_text)), 2):
        age = int(row["now"]) - int(row["sent"])
        if row["accepted"] != "1":
            continue
        if age in (0,30):
            boundaries.add(age)
        if age not in range(31):
            flagged.append(line)
        elif not shared and (row["station"] != row["expected"] or int(row["seq"]) <= int(row["previous"])):
            flagged.append(line)
    return dict(hypothesis="Review timing and test whether equal weights prove origin",
                assumptions=[CLOCK,BOUND] + ([] if shared else [STATION,SEQUENCE]),
                evidence=[["scans.csv", n, n] for n in flagged] if shared else [],
                finding=f"Accepted boundary ages {sorted(boundaries)}",
                failures=[str(n) for n in flagged], open=["same value implies same station?"],
                experiments=["change station only"])


class Investigator:
    """Deterministic mock of the wire protocol. Its only input is the current prompt."""
    transport = "replay"

    def __init__(self):
        self.received = []
        self.responses = []

    def call(self, prompt):
        self.received.append(len(prompt.encode()))
        split = prompt.rsplit("\n", 1)
        data = json.loads(split[-1])
        result = self.respond(data)
        raw = encode(result)
        self.responses.append(len(raw))
        return raw.decode(), dict(model=duet.MODEL, strict=True, transport=self.transport)

    def respond(self, data):
        goal = data["goal"]
        if not data["inventory"]:
            return opinion([], [], "A number alone cannot prove provenance.", [CLOCK])
        if "cross_examination" in data:
            last = data["your_prior"]
            question = data["cross_examination"]
            return opinion(last["failures"], last["evidence"],
                           "Station must be read separately. New control: " + question["new_evidence"],
                           last["assumptions"])
        if "continuation" not in data:
            return dict(op="inspect", memo="Find the decision function and columns.",
                        actions=[dict(op="search", text="def receive"), dict(op="read", file="scans.csv", first=1,last=1)])
        obs = data["continuation"]["observations"]
        if obs[0]["action"]["op"] == "search":
            src = obs[0]["result"]["hits"][0][0]
            return dict(op="inspect",memo="Trace the decision, not the displayed weight.",
                        actions=[dict(op="read",file=src,first=1,last=20)])
        if obs[0]["action"]["op"] == "read":
            body = obs[0]["result"].split("return")[-1]
            source = obs[0]["action"]["file"]
            checks = []
            if "station" in goal and "station" not in body:
                checks.append('station != expected')
            if "sequence" in goal and "seq" not in body:
                checks.append('seq <= previous')
            if "independent" in data["assignment"] and "sent" not in body:
                checks += ["sent > now", "sent + 30 < now"]
            return dict(op="inspect", memo="Compute omitted guards in " + source,
                        actions=[dict(op="calc", file="scans.csv", select="accepted == 1 and "+test,
                                      value="now-sent") for test in checks])
        refs = [[data["continuation"]["memo"].split()[-1], 1, 2]]
        flagged = []
        assumptions = [CLOCK]
        for item in obs:
            expr = item["action"]["select"]
            condition = STATION if "station" in expr else SEQUENCE if "seq" in expr else BOUND
            if condition not in assumptions:
                assumptions.append(condition)
            for line in item["result"]["first_lines"]:
                refs.append(["scans.csv",line,line])
                flagged.append(str(line))
        return opinion(flagged, refs, "The receiver accepts invalid records at the listed lines.", assumptions)


def opinion(failures, evidence, finding, assumptions):
    return dict(op="report", report=dict(hypothesis="Weight equality is insufficient", finding=finding,
                assumptions=assumptions, evidence=evidence, failures=failures,
                open=["confirm on the receiver"], experiments=["matched control"]))


def paired_control(row):
    """Local discriminating experiment; vary only station identity."""
    args = [row["station"], row["expected"], *[int(row[k]) for k in
            ("now","sent","seq","previous","grams","target")]]
    before = receive(*args)
    args[0] = row["expected"]
    after = receive(*args)
    return dict(original=before, corrected=after, identity_changed=row["station"] != row["expected"])
