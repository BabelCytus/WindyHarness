"""按整周配对比较 Codex 周额度。质量与隔离需人工签认，程序只核证据版本和可计算条件。"""
from fractions import Fraction
from pathlib import Path
import math
import os

from .store import atomic, digest, encode, load, nonempty, parse, read, relative, require
from .usage import number

WEEK = 7*24*3600
GATES = ("matched_work", "same_account_and_terms", "same_model_and_effort",
         "quality_passed_both", "no_safety_or_evidence_loss", "independent_checks_done",
         "depth_and_autonomy_preserved", "isolated_activity", "no_paid_extras", "unused_edges_idle")


def pinned(root, ref):
    raw = read(root/relative(ref["file"]),4_000_000)
    require(raw.strip() and digest(raw) == ref["sha256"], "凭据摘要不符或内容为空")
    return parse(raw)


def measure(root, side, seen):
    record = pinned(root,side)
    sources = record["observations"]
    codex = [r for r in sources if r["provider"] == "codex"]
    require(len(codex) == 1, "每周只能使用一个 Codex 观测组")
    model, = codex
    kind = model["kind"]
    require(kind in ("simulated","observed") and all(r["kind"] == kind for r in sources),
            "观测来源混用或仅为估算")
    require(model.get("sessions",1) == 1, "多会话未隔离")
    meter = model["account"]["weekly"]
    first, a, reset = meter["first"]
    last, b, end = meter["last"]
    require(all(number(x) for x in (first,last,reset,end,a,b,record["since"],record["until"])),
            "缺少有效周窗口")
    require(reset == end and 0 <= reset-WEEK <= first < last < reset and
            record["since"] == reset-WEEK and record["until"] == reset, "不足整周或跨越重置")
    require(all(abs(reset-old) >= WEEK for old in seen), "周窗口重复或重叠")
    seen.add(reset)
    require(type(meter["samples"]) is int and meter["samples"] >= 2 and
            0 <= a <= b < 100 and number(meter["delta_pp"]) and
            math.isclose(meter["delta_pp"],b-a,abs_tol=1e-9,rel_tol=0),
            "额度读数不完整、回退、封顶或增量不一致")
    error = side.get("endpoint_error_pp")
    require(number(error) and 0 <= error <= 100, "端点读数误差未核实")
    return kind, Fraction(str(b))-Fraction(str(a)), 2*Fraction(str(error))


def compare(root, plan):
    pairs = plan.get("pairs")
    require(isinstance(pairs,list) and pairs, "缺少同标准的 A、D 成对完整周")
    seen, tags, reviews, kinds = set(), set(), set(), set()
    sums = {side:Fraction(0) for side in ("A","D")}
    errors = sums.copy()
    units = []
    for pair in pairs:
        tag = pair["pair"]
        require(nonempty(tag) and tag not in tags, "配对编号为空或重复")
        tags.add(tag)
        review = pinned(root,pair["review"])
        require(review["pair"] == tag and pair["review"]["sha256"] not in reviews,
                "独立复核记录不匹配或已重复使用")
        reviews.add(pair["review"]["sha256"])
        for key in GATES:
            require(review.get(key) is True, "尚未核实 "+key)
        count = review.get("accepted_units")
        require(count is None or (type(count) is int and 0 < count <= 10**9), "共同验收单元数无效")
        units.append(count)
        for side in ("A","D"):
            require(encode(review[side]) == encode(pair[side]), "读数或误差与复核版本不符")
            kind, amount, error = measure(root,pair[side],seen)
            kinds.add(kind)
            sums[side] += amount
            errors[side] += error
    require(len(kinds) == 1, "实录与模拟不能混合比较")
    baseline, current = sums["A"], sums["D"]
    require(baseline > errors["A"], "对照消耗在误差内不可分辨")
    # 先合计百分点再取相对值。上下界取两周端点误差的反向极值，不代表置信区间。
    worst = (current+errors["D"])/(baseline-errors["A"])
    best = max(0,current-errors["D"])/(baseline+errors["A"])
    # 比较阈值用精确分数。输出按旧格式先求比值再求差，保留原有浮点舍入顺序。
    low, high = 1-worst, 1-best
    target = Fraction(3,10)
    relation = "at_least" if low >= target else "below" if high < target else "overlaps"
    estimate = 1-float(current/baseline)
    per_unit = None if None in units else {k:float(v/sum(units)) for k,v in sums.items()}
    simulated = kinds == {"simulated"}
    return dict(state="simulation_only" if simulated else "observed_pairs_only", pairs=len(pairs),
                used_pp={k:float(v) for k,v in sums.items()}, pp_per_accepted_unit=per_unit,
                drop_fraction=estimate, real_drop_fraction=None if simulated else estimate,
                reading_bounds=[1-float(worst),1-float(best)], relation_to_30_percent=relation,
                scope="declared_matched_weeks_only", extra_fees=None)


def assess(path):
    try:
        clean = Path(os.path.abspath(path))
        require(clean == Path(path).resolve(), "需无链接的清单路径")
        return compare(clean.parent,load(clean))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError,RuntimeError) as exc:
        reason = str(exc) if type(exc) is ValueError else "缺少材料或格式无效"
        return dict(state="pending",reason=reason,drop_fraction=None,real_drop_fraction=None)


def example(folder):
    require(len(Path(relative(folder)).parts) == 1, "请选择一个新文件夹名")
    root = Path.cwd().resolve()/folder
    require(not root.exists(), "演练文件夹已存在")
    root.mkdir(mode=0o700)

    def save(name, data):
        raw = encode(data)+b"\n"
        atomic(root/name,raw,new=True)
        return dict(file=name,sha256=digest(raw))

    pair = dict(pair="garden-simulation")
    for side, end, amount in (("A", WEEK,50),("D", 2*WEEK,30)):
        start = end-WEEK
        meter = dict(first=[start+10,0,end],last=[end-20,amount,end],samples=2,delta_pp=amount)
        model = dict(provider="codex",kind="simulated",account=dict(weekly=meter))
        ref = save(side+".json",dict(since=start,until=end,observations=[model]))
        pair[side] = dict(ref,endpoint_error_pp=0.5)
    review = dict(pair,**dict.fromkeys(GATES,True),accepted_units=5)
    pair["review"] = save("review.json",review)
    save("pairs.json",dict(pairs=[pair]))
    return root/"pairs.json"


def parser(add):
    cmd = add("compare",help="离线核对成对完整周，无可比数据时保留未知")
    group = cmd.add_mutually_exclusive_group(required=True)
    group.add_argument("file",nargs="?",type=Path)
    group.add_argument("--demo",metavar="NEW_FOLDER",help="生成虚构清单并核算")
    cmd.add_argument("--json",action="store_true")


def describe(data):
    if data["state"] == "pending":
        return "真实降幅未知 · "+data["reason"]
    prefix = "仅演练，真实降幅未知" if data["state"] == "simulation_only" else "仅限已声明的可比观测周"
    lo,hi = data["reading_bounds"]
    return (f"{prefix} · {data['pairs']} 对 · 相对降幅 {data['drop_fraction']:.2%}"
            f" · 端点误差范围 {lo:.2%} 至 {hi:.2%}")


def run(args):
    path = example(args.demo) if args.demo else args.file
    result = assess(path)
    if args.json:
        return result
    if args.demo:
        print("模拟清单",path)
    print(describe(result))
    if result["state"] == "pending":
        return 3
    print("周额度耗用（百分点）", result["used_pp"])
    if result["pp_per_accepted_unit"]:
        print("每共同验收单元（百分点）", result["pp_per_accepted_unit"])
    print("声明须另核。此范围仅反映读数误差，不能推断其他项目或换算费用。")
    return 0
