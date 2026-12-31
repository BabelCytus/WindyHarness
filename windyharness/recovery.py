"""只对已落盘、可归属的只读查询做一次本地复核。不增加回执、不重发、不执行程序。"""
from . import broker
from .store import digest, encode, load, parse, require


def rebuild(run, index):
    stream = run.log.events
    rejected = stream[index]
    prior = stream[:index]
    receipt = rejected.get("receipt", {})
    require(index > 0 and prior[-1]["kind"] == "attempt" and
            prior[-1]["request"] == rejected["request"] and rejected["round"] == 0 and
            run.plan["mode"] in ("research","engineering") and
            receipt.get("strict") is True and receipt["model"] == run.plan["model"] and
            receipt["transport"] == run.plan["transport"], "缺少可归属的调查回执")
    envelope = load(run.folder / "receipts" / (rejected["request"]+".json"))
    require(envelope["request"] == rejected["request"] and envelope["receipt"] == receipt,
            "回执来源不符")
    answer = parse(envelope["response"])
    require(type(answer) is dict and set(answer) == {"op","actions","memo"} and
            answer["op"] == "inspect" and len(broker.clean(answer["memo"])) <= 4000 and
            len(envelope["response"].encode()) <= broker.MAX_REPLY, "只允许受限只读复查")
    actions = answer["actions"]
    history = [run.log.body(e)["observations"] for e in prior if e["kind"] == "tools"]
    if rejected["kind"] == "unverified" and rejected.get("reason") == "protocol":
        require(isinstance(actions,list) and len(actions) == 6, "仅适用于刚好六个表格计算")
        seen = {digest(encode(r["action"])) for group in history for r in group}
        for a in actions:
            broker.validate_actions([a])
            key = digest(encode(a))
            require(a["op"] == "calc" and a["file"].endswith((".csv",".tsv")) and
                    a["file"] in run.data and key not in seen, "查询类型、来源或重复检查失败")
            seen.add(key)
        # 超额的最后一条始终不计算，不把拒绝项作为读数。
        observations = broker.investigate(run.data, actions[:5])
        kind = "first-five-calc-v1"
        result = dict(observations=observations, declined=dict(index=6, reason="Not executed: limit is five."))
    else:
        require(rejected["kind"] == "stalled" and rejected.get("reason") == "duplicate_probe",
                "仅能恢复同一批原样只读命中")
        broker.validate_actions(actions)
        require(all(a["op"] == "read" and a["file"] in run.data for a in actions), "仅允许读行")
        group = next((g for g in history if [row["action"] for row in g] == actions), None)
        require(group, "找不到完全相同的已核对行")
        kind = "cached-read-once-v1"
        result = dict(observations=group)
        if history[-1] != group:
            last = run.log.body(next(e for e in reversed(prior) if e["kind"] == "tools"))
            if all(row["action"]["op"] == "calc" for row in history[-1]):
                result["prior_calculations"] = history[-1]
                if "declined" in last:
                    result["declined"] = last["declined"]
    require(not any(e.get("recovery") == kind for e in prior), "同类恢复只允许一次")
    require(all("error" not in row["result"] for row in result["observations"]), "查询无法核实")
    result["memo"] = answer["memo"]
    require(len(encode(result)) <= broker.MAX_REPLY, "摘要超出范围")
    return kind, result


def verify(run):
    for i, e in enumerate(run.log.events):
        if "recovery" in e:
            require(i > 0 and e["kind"] == "tools" and "receipt" not in e and
                    e["previous_rejection"] == e["previous"], "恢复链不完整")
            kind, data = rebuild(run, i-1)
            require(kind == e["recovery"] and encode(data) == encode(run.log.body(e)), "复查与原回执不符")


def recover(run):
    require(run.phase in ("stalled","unverified") and run.steps < run.plan["step_limit"]
            and not run.audit()["changed"], "当前不可复查或证据有变")
    name, result = rebuild(run, len(run.log.events)-1)
    run.log.add("tools", area="neon", data=result, recovery=name, round=0,
                previous_rejection=run.log.head)
    return dict(task=run.key, phase=run.phase, recovery=name, sent=0,
                accepted=len(result["observations"]), declined=result.get("declined"))
