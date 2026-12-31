"""以本地日历日或完整项目导出同源报告。日期只筛活动和计数，原件始终按生成时刻复核。"""
from collections import Counter
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path
import re
import time

from . import RELEASE, comparison, context, memory, watch, workspace
from .store import atomic, digest, encode, relative, require, store

MODES = {"solo":"单席","engineering":"工程审查","research":"独立调查","blind":"盲审"}
EVENTS = {"created":"建立任务","local":"封存初判","attempt":"登记尝试","tools":"只读调查",
          "proposal":"提案待核","report":"独立报告","question":"质询","exchanged":"交换",
          "blocked":"预检未通过","unverified":"未采信","uncertain":"交付不明","stalled":"查询暂停",
          "closed":"裁定","held":"暂缓","resumed":"本地恢复","computed":"隔离计算","checkpoint":"保存检查点","recovery":"本地恢复","response":"质询答复"}


def period(day):
    if not day:
        return "项目全程",None
    if day == "today":
        day = date.today().isoformat()
    require(re.fullmatch(r"\d{4}-\d{2}-\d{2}",day), "日期用 YYYY-MM-DD 或 today")
    today = date.fromisoformat(day)
    # 取相邻的本地午夜，不强制把夏令时切换日当作 86400 秒。
    start = datetime.combine(today, datetime.min.time()).timestamp()
    end = datetime.combine(today+timedelta(days=1),datetime.min.time()).timestamp()
    require(start < end, "本地日期无有效时间段")
    return day,(start,end)


def activity(run, history, interval):
    within = lambda e: not interval or interval[0]*10**9 <= e["at"] < interval[1]*10**9
    events = [e for e in run.log.events if within(e)]
    checkpoints = [e for e in history.events if within(e)] if history else []
    counts = Counter()
    for event in events:
        kind = event["kind"]
        if kind == "report" and event["round"]:
            kind = "response"
        if event.get("recovery"):
            kind = "recovery"
        counts[kind] += 1
        counts["receipt"] += int("receipt" in event)
    if checkpoints:
        counts["checkpoint"] = len(checkpoints)
    stamps = [e["at"] for e in [*events,*checkpoints]]
    return dict(counts=dict(counts), events=len(stamps),
                first=workspace.clock(min(stamps)/1e9) if stamps else None,
                last=workspace.clock(max(stamps)/1e9) if stamps else None)


def record(db, run, interval, details):
    key = run.key
    node = db.nodes[key]
    history = db.history.get(key)
    last = history.body(history.events[-1]) if history else {}
    mode = run.plan["mode"]
    seat = "本地" if mode == "solo" else "回放" if run.plan["transport"] == "replay" else "外部通道"
    row = dict(id=key[:12],phase=run.phase,mode=MODES[mode],seat=seat,health=node["health"],
               changes=len(node["changed"]), conflicts=[k[:12] for k in node["conflicts"]],
               blocked=[k[:12] for k in node["blocked_by"]], parents=[k[:12] for k in node["parents"]],
               activity=activity(run,history,interval), failure_count=len(last.get("failures",[])),
               open_count=len(last.get("open",[])), unresolved=run.last.get("pending"),
               checkpoint_count=len(history.events) if history else 0, references=len(node["files"]))
    if details:
        decision = run.log.body(run.last) if run.phase == "closed" else {}
        note = workspace.latest(db.base,"notes",key)
        pins = run.sources() + [last.get("hashes",{})]
        for job, head in node["jobs"].items():
            entry = db.jobs.get(job)
            if entry and entry["head"] == head and entry["state"] == "recorded":
                pins.append(entry["pins"])
        evidence = {}
        for group in pins:
            for name,expected in group.items():
                if expected not in evidence.setdefault(name,[]):
                    evidence[name].append(expected)
        row.update(task=key,head=run.log.head,revision=run.plan["revision"],goal=run.plan["goal"],
                   finding=decision.get("finding"),unresolved_items=decision.get("unresolved",[]),
                   checkpoint=history.head if history else None, criteria=last.get("criteria"),
                   scope=last.get("scope"), invalidate=last.get("invalidate"), failures=last.get("failures",[]),
                   open=last.get("open",[]), running=last.get("running",[]), resume=last.get("resume"),
                   next=memory.review_action(node,db.actions[key]) or run.brief()["next"],
                   note=note.body(note.events[-1]) if note else None,
                   evidence=evidence, changed=node["changed"],job_heads=node["jobs"])
    return row


def collect(project, *, day=None, task=None, details=False, compare=None, samples=None, codex=None,
            receipts=False, project_usage=False):
    label, interval = period(day)
    db = memory.Index(project)
    focus = workspace.choose(db.info["tasks"],task) if task else None
    runs = [r for k,r in db.runs.items() if not focus or k == focus]
    sources, metrics = workspace.measurements(project,runs,focus,period=interval,samples=samples,
                                             codex=codex,receipts=receipts,project_usage=project_usage)
    rows = []
    totals = Counter(dict.fromkeys([*EVENTS,"events","receipt","replay_attempts","external_attempts"],0))
    for run in runs:
        row = record(db,run,interval,details)
        changes = row["activity"]
        if interval and not changes["events"] and not focus:
            continue
        rows.append(row)
        counts = changes["counts"]
        totals.update(counts)
        totals["events"] += changes["events"]
        totals["replay_attempts" if row["seat"] == "回放" else "external_attempts"] += counts.get("attempt",0)
    rows.sort(key=lambda r:(r["activity"]["last"] or "",r["id"]),reverse=True)
    checks = Counter(j["state"] for j in db.jobs.values())
    checks["stale"] = sum(bool(j["changed"]) for j in db.jobs.values())
    reads = context.stats(project)
    reads.update(reuse_ratio=reads["hits"]/reads["reads"] if reads["reads"] else None,
                 payload_difference=reads["omitted"]-reads["reference_bytes"])
    check = comparison.assess(compare) if compare else None
    issues = [*db.issues,*[r["id"] for r in rows if r["health"] in memory.PROBLEMS]]
    if check and check["state"] == "pending":
        issues.append("comparison")
    if checks["stale"]:
        issues.append("jobs")
    data = dict(schema="wh-report-1", release=RELEASE, day=label, generated=workspace.clock(time.time()),
                interval=list(map(workspace.clock,interval)) if interval else None,
                task=focus[:12] if focus else None, activities=dict(totals), tasks=rows,
                current_jobs=dict(checks), reads=reads, sources=sources, metrics=metrics, details=details,
                comparison=check, real_drop_fraction=check["real_drop_fraction"] if check else None,
                extra_fees=None, issues=issues)
    data["snapshot"] = digest(encode(data))
    return data


def num(value):
    return "未知" if value is None else f"{value:,}"


def ratio(value):
    return "未知" if value is None else f"{value:.2%}"


def sections(data):
    """所有版式共享字段、顺序和数值，出错和未决始终保留。"""
    totals = Counter(data["activities"])
    jobs = Counter(data["current_jobs"])
    reads = data["reads"]
    items = [("覆盖",data["task"] or "全部任务"),("生成时间",data["generated"]),
             ("活动记录",str(totals["events"])+" 条"),
             ("新建 / 裁定 / 保存检查点",f"{totals['created']} / {totals['closed']} / {totals['checkpoint']}"),
             ("外部尝试 / 回放步骤",f"{totals['external_attempts']} / {totals['replay_attempts']}"),
             ("回执 / 初次报告 / 质询答复",f"{totals['receipt']} / {totals['report']} / {totals['response']}"),
             ("预检受阻 / 交付不明事件",f"{totals['blocked']} / {totals['uncertain']}")]
    if data["interval"]:
        items.insert(1,("本地时间"," 至 ".join(data["interval"])+"，包含起点，不含终点"))
    if data["issues"]:
        items.append(("需复核",f"{len(data['issues'])} 项，含无法读取的记录、变化、分歧或对照不足。"))
    yield "窗口内发生的事",items
    if not data["tasks"]:
        yield "任务记录",[("范围","所选范围没有可读取的活动。")]
    for row in data["tasks"]:
        act = row["activity"]
        counts = Counter(act["counts"])
        description = [f"{EVENTS.get(k,k)} {v}" for k,v in counts.items() if v and k!="receipt"]
        entries = [("窗口内"," · ".join(description) or "无活动")]
        if act["last"]:
            entries.append(("最近事件",act["last"]))
        entries.extend([("当前阶段",watch.PHASES.get(row["phase"],"待核对")+" · "+memory.HEALTH[row["health"]]),
                        ("引用 / 变化 / 检查点",f"{row['references']} / {row['changes']} / {row['checkpoint_count']}"),
                        ("最近失败例 / 待答 / 裁定未决",
                         f"{row['failure_count']} / {row['open_count']} / {num(row['unresolved'])}")])
        for field,label in (("parents","直接依赖"),("blocked","受阻上游"),("conflicts","分歧任务")):
            if row[field]:
                entries.append((label," · ".join(row[field])))
        if data["details"]:
            for field,label in (("goal","目标"),("criteria","判据"),("scope","范围"),("finding","本地裁定"),
                                ("failures","失败例"),("open","待答"),("unresolved_items","未决"),
                                ("running","在办"),("invalidate","失效条件"),("resume","检查点建议"),("next","协议下一步")):
                value = row[field]
                if value:
                    entries.extend((label,v) for v in (value if isinstance(value,list) else [value]))
            if row["note"]:
                note = row["note"]
                entries.extend([("本地手记",note["title"]),("手记观察",note["finding"]),("手记建议",note["next"])])
                entries.extend(("手记分项",k+" · "+v) for k,v in note["milestones"].items())
            entries.extend([("版本",row["revision"]),("任务号",row["task"]),("任务链头",row["head"])])
            if row["checkpoint"]:
                entries.append(("检查点摘要",row["checkpoint"]))
            for key,head in row["job_heads"].items():
                entries.append(("计算登记",key+" · "+head))
            for name, pins in row["evidence"].items():
                entries.append(("原件有变" if name in row["changed"] else "已核对原件",name))
                entries.extend(("SHA-256",pin) for pin in pins)
        yield row["id"]+" · "+row["mode"]+" · "+row["seat"], entries
    if not data["metrics"]:
        yield "用量与额度",[("选择的来源"," / ".join(data["sources"]) or "无"),
                         ("结果","未知。仅统计明确选择的计量来源。")]
    for metric in data["metrics"]:
        title = watch.PROVIDERS[metric["provider"]]+" · "+watch.KINDS[metric["kind"]]+" · "+metric["source"]
        values = [("范围",metric["scope"] or "当前来源合计，未按任务拆分")]
        for name, label in (("total","总 Token"),("input","输入"),("cached","缓存输入，已计入输入"),
                            ("output","输出"),("reasoning","推理，已计入输出")):
            n = metric["coverage"][name]
            total = metric["token_samples"]
            suffix = f" · 已知 {n}/{total} 条" if 0 < n < total else ""
            values.append((label,num(metric[name])+suffix))
        values.extend([("缓存占比 / 配对未缓存",ratio(metric["cache_ratio"])+" / "+num(metric["paired_fresh"])),
                       ("输入与缓存可配对",f"{metric['paired_steps']}/{metric['token_samples']}"),
                       ("5 小时额度已用",watch._quota(metric,"5h")),("周额度已用",watch._quota(metric,"weekly"))])
        yield title,values
    yield "项目累计 · 生成时核对",[
        ("计算已记录 / 在办 / 失败 / 变化",f"{jobs['recorded']} / {jobs['claimed']} / {jobs['failed']} / {jobs['stale']}"),
        ("视图读取 / 复用",f"{reads['reads']} / {reads['hits']} · {ratio(reads['reuse_ratio'])}"),
        ("省略内容 / 引用",f"{num(reads['omitted'])} / {num(reads['reference_bytes'])} 字节"),
        ("两者之差",num(reads["payload_difference"])+" 字节，仅比较本地文本长度。")]
    check = data["comparison"]
    entries = [("真实周额度相对降幅",ratio(data["real_drop_fraction"])),("额外费用","未知")]
    if check:
        entries.append(("整周对照",comparison.describe(check)))
        for k,label in (("used_pp","周用量"),("pp_per_accepted_unit","每共同验收单元")):
            if check.get(k):
                entries.append((label,f"A {check[k]['A']:.3f} · D {check[k]['D']:.3f} 个百分点"))
    entries.extend([("计量边界","额度属于账户。会话窗口可含其他活动。缓存占比与字节差不能证明费用节省。"),
                    ("证据边界","阶段、结论和原件状态按生成时刻核对。字节一致只表示与封存内容匹配。"),
                    ("报告内容摘要",data["snapshot"])])
    yield "效率结论与边界",entries


def clean(value):
    return " ".join("".join(c if c.isprintable() else " " for c in str(value)).split())


def markdown(data):
    def escaped(text):
        # 用户文字作为段内文本，不让 Markdown 解析为图片、链接或 HTML。
        specials = "\\[]()!*_#|~<>&"+chr(96)
        return "".join(f"&#{ord(c)};" if c in specials else c for c in clean(text))
    lines = ["# WindyHarness · "+data["day"],"",
             "本机研究报告 · "+data["release"]+" · 请勿直接转发",""]
    for title,rows in sections(data):
        lines.extend(("## "+escaped(title),""))
        lines.extend("- **"+escaped(k)+"**　"+escaped(v) for k,v in rows)
        lines.append("")
    return "\n".join(lines)


STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#f2f6f5;color:#16363b;font:15px/1.65 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:920px;margin:0 auto;padding:34px 24px 54px}
header{background:#12363c;color:#fff;padding:30px 34px;border-radius:21px;position:relative;overflow:hidden}
header svg{position:absolute;top:0;right:0;height:100%;opacity:.35;pointer-events:none}
header>div{position:relative}
header span{color:#a9e8ce;font-weight:650;letter-spacing:.08em}
h1{font-size:32px;line-height:1.3;margin:16px 0 2px;letter-spacing:.02em}
header p{font-size:14px;margin:12px 0 0;color:#ceebe7}
aside{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));margin:16px 0;gap:12px}
article,section{border:1px solid #d9e6e3;background:white;border-radius:16px;padding:20px 25px}
article{padding:15px 20px;color:#557077;font-size:14px}
article b{display:block;color:#126b60;font-size:26px;font-weight:650;font-variant-numeric:tabular-nums}
section{margin-top:15px}
h2{font-size:18px;margin:0;padding:0 0 12px;color:#113b40;overflow-wrap:anywhere}
h2 i{font:600 13px/1.2 ui-monospace,monospace;color:#07806b;margin-right:15px}
dl{margin:0}
dl div{display:grid;grid-template-columns:minmax(165px,30%) minmax(0,1fr);border-top:1px solid #e8efed;padding:9px 0;gap:6px}
dt{color:#536f75;font-size:14px}
dd{margin:0;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
dd.hash{font:12px/1.7 ui-monospace,monospace}
footer{font-size:13px;color:#657c80;margin:20px 0}
@media(max-width:640px){main{padding:16px 12px} header,section{padding:20px} h1{font-size:24px}
aside{grid-template-columns:1fr 1fr;gap:8px} article{padding:12px} dl div{display:block} dt{font-size:13px}}
@page{size:A4;margin:17mm 16mm}
@media print{
 body{background:white;color:#112f33;font-size:10pt} main{padding:0}
 header,section,article{background:white;color:#112f33;border:none;border-radius:0;padding:0}
 header svg,footer{display:none} header span,header p,h2{color:#135c56;margin:6pt 0}
 h1{font-size:20pt}h2{font-size:13pt;break-after:avoid;padding:6pt 0}
 aside{border-top:1pt solid #648478;border-bottom:1pt solid #648478;padding:8pt 0;grid-template-columns:repeat(4,1fr)}
 article,dt{font-size:9pt}article b{font-size:14pt}dl div{display:grid;break-inside:avoid;padding:4pt 0}
 dd.hash{font-size:8.5pt}}
"""


def highlights(data):
    c = Counter(data["activities"])
    return [("活动事件",c["events"]),("已裁定",c["closed"]),("保存检查点",c["checkpoint"]),
            ("需复核",len(data["issues"]))]


def html(data):
    def text(value):
        return escape(clean(value))
    lines = ['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             '<title>WindyHarness · 研究报告</title><style>'+STYLE+'</style></head><body><main>',
             '<header><svg viewBox="0 0 420 220" aria-hidden="true" stroke="#96e5c5" fill="none">']
    for i in range(15):
        lines.append(f'<path d="M5 {230+i*5} Q130 {50+i*4} 260 {130-i*6} T440 {4+i*6}"/>')
    lines.extend(['</svg><div><span>WindyHarness　/　'+text(data["release"])+'</span>',
                  '<h1>研究报告 · '+text(data["day"])+'</h1>',
                  '<p>仅本机 · 请勿直接转发　 /　 '+text(data["generated"])+'</p></div></header><aside>'])
    lines.extend(f'<article>{text(k)}<b>{v}</b></article>' for k,v in highlights(data))
    lines.append('</aside>')
    for n,(title,rows) in enumerate(sections(data),1):
        lines.append(f'<section><h2><i>{n:02}</i>{text(title)}</h2><dl>')
        for label,value in rows:
            style = ' class="hash"' if re.fullmatch(r"[0-9a-f]{64}",str(value)) else ''
            lines.append(f'<div><dt>{text(label)}</dt><dd{style}>{text(value)}</dd></div>')
        lines.append('</dl></section>')
    lines.append('<footer>使用浏览器打印菜单或 Ctrl+P / ⌘P 保存为 PDF。转发前请逐项检查内容。</footer></main></body></html>')
    return "".join(lines)


def parser(add):
    sub = add("report",help="导出本机项目报告或日报")
    workspace.sources(sub)
    sub.add_argument("--day",metavar="YYYY-MM-DD",help="本地日期或 today")
    sub.add_argument("--compare",type=Path,metavar="PAIRS.json")
    output = sub.add_mutually_exclusive_group()
    output.add_argument("--format",choices=("md","html","json","pdf"),default="md")
    sub.add_argument("--font",type=Path,help="PDF 可选的受信中文 TrueType 字体")
    sub.add_argument("--out",metavar="NAME",help="私有报告目录内的新文件名")
    output.add_argument("--json",action="store_true",help="仅将结构化结果写到标准输出")


def run(project,args):
    require(not args.font or args.format == "pdf", "字体仅用于 PDF")
    require(not args.json or not (args.out or args.font), "标准输出与导出文件不能混用")
    opts = workspace.options(args)
    opts.pop("deep")  # 报告一律深查
    data = collect(project,day=args.day,compare=args.compare,**opts)
    if args.json:
        return data
    fmt = args.format
    name = relative(args.out or f"report-{time.time_ns()}.{fmt}")
    require("/" not in name and name.endswith("."+fmt), "请给出与格式对应的新文件名")
    if fmt == "pdf":
        from . import printout
        raw = printout.render(data,args.font)
    elif fmt == "json":
        raw = encode(data)+b"\n"
    else:
        raw = (markdown(data) if fmt == "md" else html(data)).encode()
    path = store(project)/"reports"/name
    atomic(path,raw,new=True)
    return dict(saved=str(path),sha256=digest(raw),issues=data["issues"],snapshot=data["snapshot"])
