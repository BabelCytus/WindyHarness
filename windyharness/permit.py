"""项目内有界许可。逐题预览，项目锁下先入账再调用，任何不确定交付均停止。"""
from pathlib import Path
import time

from . import bridge, broker, dashboard, duet, workspace
from .store import Journal, digest, encode, existing, load, locked, require, store

HOUR = 3600 * 10**9
DAY = 24 * HOUR
LABELS = {"local":"默认仅本机","enabled":"有可用许可","paused":"暂停新请求",
          "revoked":"许可已撤销","expired":"许可已到期","check":"需要复核","spent":"需重新核对"}


def parser(add):
    sub = add("plan", "spec", help="按 pstack 分工创建本地计划，不发请求")
    sub.add_argument("--route", choices=bridge.ROUTES, required=True)
    sub.add_argument("--external", action="store_true", help="仅标记意向，仍需核准材料")
    sub.add_argument("--limit", type=int, default=4)
    add("recover", "task", help="仅在本地复查已收到的受限只读查询")
    root = add("permit", help="查看或控制授权，只有 send 可发起一次请求")
    subs = root.add_subparsers(dest="action", required=True)
    for action in ("status","pause","resume","revoke","preview","grant","send"):
        p = subs.add_parser(action, allow_abbrev=False)
        if action in ("status","pause","resume","revoke"):
            p.add_argument("task", nargs="?")
        else:
            p.add_argument("task")
            p.add_argument("--archive", type=Path)
            p.add_argument("--origins", type=Path)
            if action == "send":
                p.add_argument("--pstack", type=Path, required=True, metavar="DISPATCH")
            else:
                p.add_argument("--limit", type=int, default=1, help="此次获准调用数，默认 1")
                p.add_argument("--day-limit", type=int, default=8)
                p.add_argument("--hours", type=int, default=1)
                if action == "grant":
                    p.add_argument("--approve", required=True)


def registries(book):
    grants = {}
    for e in book.events if book else ():
        if e["kind"] == "grant":
            grants[e["task"]] = dict(book.body(e), state="enabled", at=e["at"], ref=e["sha256"])
        elif e["kind"] in ("pause","resume","revoke"):
            for key in e["tasks"]:
                require(key in grants and grants[key]["state"] != "revoked", "无可用授权记录")
                grants[key]["state"] = {"pause":"paused","resume":"enabled","revoke":"revoked"}[e["kind"]]
    return grants


def paused(book):
    if book:
        for event in reversed(book.events):
            if event.get("project_wide"):
                return event["kind"] == "pause"
    return False


def topic(run):
    return digest(encode([run.plan["goal"], run.plan["inventory"]]))


def attempts(project, book, now, info):
    """旧账本也计入总额。双向比对新预留项和尝试，缺一侧立即拒绝。"""
    rows = {}
    unknown = False
    base = existing(project)
    for row in info["tasks"]:
        if row["transport"] != "agy":
            continue
        run = duet.Run(project, base / "runs" / row["task"])
        unknown |= bool(run.log.items("uncertain")) or run.phase == "delivery_unknown"
        for event in run.log.items("attempt"):
            key = event["request"]
            require(key not in rows and 0 < event["at"] <= now, "重复请求或时钟异常")
            rows[key] = dict(at=event["at"], body=event["prompt_sha256"], task=run.key,
                             topic=topic(run), ref=event.get("permit"), size=event["sent_bytes"])
    reserved = set()
    for e in book.items("reserve") if book else ():
        key = e["request"]
        require(key not in reserved and key in rows, "存在未完成预留，禁止再次发送")
        reserved.add(key)
        row = rows[key]
        raw = book.body(e)["prompt"].encode()
        require(e["at"] <= row["at"] and e["task"] == row["task"] and
                e["ref"] == row["ref"] and e["topic"] == row["topic"] and
                len(raw) == row["size"] and digest(raw) == row["body"], "预留和尝试不一致")
        row["day_limit"] = e["day_limit"]
    require(all(not r["ref"] or key in reserved for key,r in rows.items()), "缺少许可记录")
    return list(rows.values()), unknown


def inspect(project, book, *, info=None, strict=False):
    now = time.time_ns()
    info = info if info is not None else dashboard.overview(project)
    rows, unknown = attempts(project,book,now,info)
    grants = registries(book)
    require(all(0 < e["at"] <= now for e in book.events) if book else True, "时钟早于授权事件")
    recent = [r for r in rows if r["at"] > now-DAY]
    caps = [r.get("day_limit",8) for r in recent]
    bound = bridge.identity(project) if grants else None
    tasks = {r["task"]:r for r in info["tasks"]}
    hold = paused(book)
    for key, g in grants.items():
        spent = sum(r["ref"] == g["ref"] for r in rows)
        g["remaining"] = g["limit"] - spent
        g["expires"] = g["at"] + g["hours"]*HOUR
        if g["state"] == "revoked":
            continue
        if g["binding"] != bound or key not in tasks:
            g["state"] = "check"
        elif g["expires"] <= now:
            g["state"] = "expired"
        elif spent >= g["limit"] or tasks[key]["phase"] != "preview" or tasks[key]["round"] != g["round"]:
            g["state"] = "spent"
        if g["state"] in ("enabled","paused"):
            caps.append(g["day_limit"])
            if hold:
                g["state"] = "paused"
    cap = min([8,*caps])
    unsafe = bool(unknown or info["issues"])
    if strict:
        require(not hold, "项目已暂停")
        require(not unsafe, "既有交付、账本或回执待核对，禁止新请求")
        require(len(recent) < cap, "项目近 24 小时预算已满")
    return grants, rows, len(recent), cap, unsafe


def status(project, key=None, *, info=None):
    base = existing(project)
    book = None
    if base and (base/"permissions").exists():
        folder = base/"permissions"
        require((folder/"audit").is_dir(), "许可目录待检查")
        book = Journal(folder)
    grants, _, used, cap, unsafe = inspect(project,book,info=info)
    entries = [dict(task=k[:12], state=g["state"], remaining=g["remaining"],
                    expires=workspace.clock(g["expires"]/1e9)) for k,g in grants.items() if key in (None,k)]
    priority = ("check","enabled","paused","spent","expired","revoked")
    state = next((s for s in priority if any(v["state"] == s for v in entries)), "local")
    if paused(book):
        state = "paused"
    if unsafe:
        state = "check"
    return dict(state=state, label=LABELS[state], used=used, day_limit=cap,
                remaining_day=max(0,cap-used), grants=entries, sent=0)


def change(project, action, key):
    folder = store(project)/"permissions"
    with locked(folder):
        book = Journal(folder)
        allowed = {"pause":{"enabled"},"resume":{"paused"},"revoke":{"enabled","paused"}}
        selected = [k for k,g in registries(book).items() if key in (None,k) and g["state"] in allowed[action]]
        if key is None and action in ("pause","resume"):
            require(action == "pause" or paused(book), "没有暂停中的项目，已撤销许可不可恢复")
            # 保留单题的暂停状态。项目恢复不能让单题许可复活。
            selected = []
        else:
            require(selected or (not key and paused(book)), "没有匹配的许可，已撤销许可不可恢复")
        book.add(action,tasks=selected,project_wide=key is None)
    return status(project,key)


def material(run, archive, origins):
    require(run.plan["transport"] == "agy" and run.plan["model"] == duet.MODEL and
            run.plan["mode"] != "solo" and run.phase == "preview", "没有可核准的真实通道预览")
    require(not any(e["kind"] in ("computed","blocked","uncertain") for e in run.log.events),
            "预检异常、未知交付或程序结果不能进入只读调查")
    require(not run.audit()["changed"], "原件有变，请复核")
    require(run.round <= 1 and (not run.round or run.last["kind"] == "question"), "质询只能单独核准一次")
    if run.last["kind"] == "tools" and "recovery" not in run.last:
        records = run.log.body(run.last)["observations"]
        require(encode(records) == encode(broker.investigate(run.data,[r["action"] for r in records])), "调查数据有变")
    view = run.preview(full=True)
    source = bridge.verify_sources(run, archive, origins)
    return view, source


def budget(run, rows, view, limit):
    subject = topic(run)
    fingerprint = digest(view["prompt"].encode())
    require(not any(r["topic"] == subject and r["task"] != run.key for r in rows),
            "同题已交付过，不允许换编号重发")
    require(not any(r["body"] == fingerprint for r in rows), "同一正文已尝试，不重发")
    require(run.steps + limit <= min(4,run.plan["step_limit"]), "本题预算不足")
    require((not run.round and run.plan["mode"] != "blind") or limit == 1, "盲审与质询逐次批准")


def scope(run, book, *, limit=1, day_limit=8, hours=1, archive=None, origins=None):
    require(all(type(x) is int and 1 <= x <= cap for x,cap in
                [(limit,4),(day_limit,8),(hours,24)]), "许可仅限每题 1–4 次、24 小时 1–8 次、有效期 1–24 小时")
    view, source = material(run,archive,origins)
    grants, rows, used, cap, _ = inspect(run.project, book, strict=True)
    require(grants.get(run.key,{}).get("state") != "paused", "请先核对本题暂停状态")
    budget(run,rows,view,limit)
    require(used + limit <= min(cap,day_limit), "项目可用预算不足")
    policy = dict(task=run.key, request=view["request"], manifest=view["manifest"], round=run.round,
                  source=source, binding=bridge.identity(run.project), model=duet.MODEL, start=run.steps,
                  limit=limit, day_limit=day_limit, hours=hours, previous=book.head if book else None,
                  scope="read-only-v1")
    # request 已覆盖题面、任务链头和工具上下文，manifest 覆盖文件的确切字节。
    return dict(approval=digest(encode(policy)), policy=policy, prompt=view["prompt"],
                files=run.data, classification=run.plan["classification"], sent=0,
                terms="仅本题所列材料、只读查询结果和对方摘要。报告或异常即停。程序与质询不随附获准。")


def authorize(run, approval=None, **options):
    folder = existing(run.project)/"permissions"
    if approval is None:
        return scope(run, Journal(folder) if folder.exists() else None, **options)
    with locked(folder):
        book = Journal(folder)
        entry = scope(run,book,**options)
        require(approval == entry["approval"], "许可票与当前完整预览或预算不符")
        book.add("grant", task=run.key, area="local", data=entry["policy"])
    return status(run.project,run.key)


def send(run, pstack, *, archive=None, origins=None):
    """调用前持项目锁保护预算。网络期间允许其他进程暂停后续请求。"""
    folder = existing(run.project)/"permissions"
    require((folder/"head").is_file(), "默认仅本机。请先检查预览并获取明确许可")
    with locked(folder):
        book = Journal(folder)
        grants, rows, _, _, _ = inspect(run.project, book, strict=True)
        g = grants.get(run.key)
        require(g and g["state"] == "enabled" and g["remaining"] > 0, "许可不存在、暂停、失效或已用完")
        view, source = material(run,archive,origins)
        budget(run,rows,view,1)
        require(g["source"] == source and g["manifest"] == view["manifest"] and
                g["model"] == view["model"] and g["round"] == run.round and
                run.steps == g["start"] + g["limit"] - g["remaining"], "许可记录或材料不匹配")
        if run.steps == g["start"]:
            require(view["request"] == g["request"], "重新核准当前完整预览")
        else:
            require(run.last["kind"] == "tools" and "recovery" not in run.last,
                    "仅允许正常只读结果接续，恢复后需重新取得许可")
        client = bridge.client(run.project,pstack)
        require(time.time_ns() < g["expires"], "授权到期")
        book.add("reserve", area="outbox", data={"prompt":view["prompt"]},
                 task=run.key, topic=topic(run), ref=g["ref"], request=view["request"], day_limit=g["day_limit"])
    return run.send(client,view["request"],permit=g["ref"])


def execute(project,args):
    if args.cmd == "plan":
        spec = load(Path(args.spec).absolute())
        result = bridge.plan(spec,args.route,external=args.external,limit=args.limit)
        return dict(result, **duet.create(project,result["plan"]))
    key = workspace.resolve(project,args.task) if args.task else None
    if args.action == "status":
        return status(project,key)
    if args.action in ("pause","resume","revoke"):
        return change(project,args.action,key)
    origins = load(args.origins.absolute()) if args.origins else None
    with duet.task(project,key) as run:
        if args.action == "send":
            return send(run,args.pstack,archive=args.archive,origins=origins)
        return authorize(run,getattr(args,"approve",None),limit=args.limit,day_limit=args.day_limit,
                         hours=args.hours,archive=args.archive,origins=origins)


def check_reservation(run, preview, ref):
    """直接使用协议 API 也必须有与确切正文一致的预留。暂停不撤回已预留的请求。"""
    book = Journal(existing(run.project)/"permissions")
    rows = [e for e in book.items("reserve") if e["request"] == preview["request"]]
    require(len(rows) == 1 and rows[0]["task"] == run.key and rows[0]["ref"] == ref and
            book.body(rows[0])["prompt"] == preview["prompt"], "没有与当前请求匹配的唯一预留")
