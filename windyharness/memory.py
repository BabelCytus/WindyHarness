"""按本次核对构建只读索引。以任务号和已封存的裁定摘要固定依赖，不按标题替换新版。"""
from collections import defaultdict
import re
import unicodedata

from . import context, dashboard, watch, workspace
from .duet import Run
from .store import Journal, digest, encode, existing, nonempty, relative, require

HEALTH = {
    "current":"引用字节一致", "active":"进行中", "stale":"原件变化", "missing":"缺少记录",
    "upstream":"上游需复核", "version":"版本不符", "unresolved":"保留未决", "cycle":"依赖成环",
    "conflict":"同范围论断冲突", "detached":"独立检查点", "busy":"写入中",
}
PROBLEMS = {"stale","missing","upstream","version","cycle","conflict"}


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def claim_key(claim):
    require(type(claim) is dict and set(claim) == {"topic","scope","position"} and
            claim["position"] in ("supports","refutes"), "论断需要 topic、scope 和 supports 或 refutes 方向")
    for s in (claim["topic"],claim["scope"]):
        require(nonempty(s) and s.isprintable() and len(s) <= 300, "论断及范围请用 300 字以内单行文本")
    return normalize(claim["topic"]), normalize(claim["scope"])


def order(nodes):
    """显式栈遍历，环上的结点与依赖于环的结点分别标注。"""
    done, loops, result = set(), set(), []
    for root in nodes:
        if root in done:
            continue
        active = {root:0}
        stack = [(root,iter(nodes[root]["parents"]))]
        while stack:
            key, parents = stack[-1]
            parent = next(parents,None)
            if parent is None:
                active.pop(key)
                done.add(key)
                result.append(key)
                stack.pop()
            elif parent in active:
                loops.update(k for k,_ in stack[active[parent]:])
            elif parent in nodes and parent not in done:
                active[parent] = len(stack)
                stack.append((parent,iter(nodes[parent]["parents"])))
    return result, loops


def classify(nodes):
    sequence, loops = order(nodes)
    pairs = defaultdict(lambda: defaultdict(list))
    for key in sequence:
        node = nodes[key]
        pins = node["parents"]
        node["blocked_by"] = [t for t,pin in pins.items() if t not in nodes
                              or nodes[t]["head"] != pin or nodes[t].get("health") != "current"]
        node["conflicts"] = []
        if key in loops:
            health = "cycle"
        elif any(k not in nodes for k in pins):
            health = "missing"
        elif any(nodes[k]["head"] != pin for k,pin in pins.items()):
            health = "version"
        else:
            health = node["direct"]
            if node["blocked_by"] and health in ("current","unresolved","active"):
                health = "upstream"
        node["health"] = health
        claim = node.get("claim")
        if claim and health == "current":
            pairs[claim_key(claim)][claim["position"]].append(key)
    # 同一范围内显式相反的论断必须交回核对。仅凭文字相似不推断科学矛盾。
    for positions in pairs.values():
        if len(positions) == 2:
            for side, other in (("supports","refutes"),("refutes","supports")):
                for key in positions[side]:
                    nodes[key].update(health="conflict",conflicts=positions[other])
    for key in sequence:
        node = nodes[key]
        if node["health"] == "current":
            blocked = [t for t in node["parents"] if nodes[t]["health"] != "current"]
            if blocked:
                node.update(health="upstream",blocked_by=blocked)


class Index:
    def __init__(self, project, info=None):
        self.project = project
        self.base = existing(project)
        self.info = info if info is not None else dashboard.overview(project)
        self.issues = list(self.info["issues"])
        self.actions = {r["task"]: r["action"] for r in self.info["tasks"]}
        self.nodes, self.runs, self.history, self.jobs = {}, {}, {}, {}
        self.hashes = {}
        if not self.base:
            return
        folder = self.base/"memory"
        if folder.is_dir() and folder.resolve() == folder:
            for p in sorted(folder.iterdir()):
                if not (p/"head").is_file() or not (p/"audit").is_dir() or p.resolve() != p:
                    continue
                try:
                    journal = Journal(p)
                    self.history[p.name] = journal
                except watch.READ_ERRORS:
                    self.issues.append(dict(area="memory",reason="unavailable"))
        for row in self.info["jobs"]:
            key = row["key"]
            journal = Journal(self.base/"experiments"/key)
            pins = dict(journal.body(journal.events[0])["inputs"])
            state = journal.events[-1]["kind"]
            if state != "claimed":
                pins.update(journal.body(journal.events[-1])["outputs"])
            self.jobs[key] = dict(state=state,head=journal.head,changed=self.changed(pins),pins=pins)
        for row in self.info["tasks"]:
            key = row["task"]
            run = Run(project,self.base/"runs"/key)
            self.runs[key] = run
            self.nodes[key] = self._inspect(run,row["busy"])
        for key, journal in self.history.items():
            if key not in self.runs:
                checkpoint = journal.body(journal.events[-1])
                changed = self.changed(checkpoint["hashes"])
                state = "missing" if re.fullmatch("[0-9a-f]{64}",key) else "detached"
                self.nodes[key] = dict(task=key, parents={}, jobs={}, head=journal.head,
                    revision=None, phase="checkpoint", files=sorted(checkpoint["hashes"]),
                    changed=changed, direct="stale" if changed else state)
        classify(self.nodes)

    def changed(self, pins):
        result = []
        for name, expected in pins.items():
            if name not in self.hashes:
                try:
                    self.hashes[name] = context.sha_file(self.project,name)
                except (OSError,ValueError):
                    self.hashes[name] = None
            if self.hashes[name] != expected:
                result.append(name)
        return sorted(result)

    def _inspect(self, run, busy):
        run.check_receipts()
        if any("recovery" in e for e in run.log.events):
            from . import recovery
            recovery.verify(run)
        data = run.log.body(run.last) if run.phase == "closed" else {}
        sources = run.sources()
        if run.key in self.history:
            journal = self.history[run.key]
            sources.append(journal.body(journal.events[-1])["hashes"])
        files = {name for pins in sources for name in pins}
        changed = {name for pins in sources for name in self.changed(pins)}
        state = "active"
        if data:
            state = "unresolved" if data["unresolved"] or data["method"] == "unresolved" else "current"
        if busy:
            state = "busy"
        if not run.compatible:
            state = "version"
        for key, head in run.last.get("job_heads",{}).items():
            job = self.jobs.get(key)
            if not job:
                state = "missing"
            elif job["head"] != head or job["state"] != "recorded":
                state = "version"
            else:
                files.update(job["pins"])
                changed.update(job["changed"])
        return dict(task=run.key, head=run.log.head, phase=run.phase, revision=run.plan["revision"],
                    parents=run.last.get("parents",{}), jobs=run.last.get("job_heads",{}),
                    claim=data.get("claim"), files=sorted(files), changed=sorted(changed),
                    direct="stale" if changed else state)

    def affected(self, keys):
        children = defaultdict(set)
        for key, node in self.nodes.items():
            for parent in node["parents"]:
                children[parent].add(key)
        selected = set(keys)
        todo = list(selected)
        while todo:
            added = children[todo.pop()] - selected
            selected.update(added)
            todo.extend(added)
        return selected

    def impact(self, task=None, file=None):
        if file:
            name = relative(file)
            roots = {k for k,v in self.nodes.items() if name in v["files"]}
        elif task:
            roots = {workspace.choose(self.nodes.values(),task)}
        else:
            roots = set(self.nodes)
        selected = self.affected(roots)
        rows = [v for k,v in self.nodes.items() if k in selected]
        issues = [*self.issues, *[r["task"] for r in rows if r["health"] in PROBLEMS]]
        return dict(roots=sorted(roots), tasks=rows, issues=issues,
                    check="integrity_and_explicit_dependencies_only")

    def search(self, words=(), *, limit=8, history=False):
        require(1 <= limit <= 100, "条数请设为 1 至 100")
        matches = []
        for key, node in self.nodes.items():
            run = self.runs.get(key)
            goal = run.plan["goal"] if run else ""
            decision = run.log.body(run.last) if run and run.phase == "closed" else {}
            journal = self.history.get(key)
            events = (journal.events if history else journal.events[-1:]) if journal else [None]
            for event in events:
                checkpoint = journal.body(event) if event else {}
                title = goal or checkpoint.get("hypothesis","")
                finding = decision.get("finding",checkpoint.get("resume",""))
                # 保留历史反例，旧版检查点单独标出，不把它解释为当前裁定。
                terms = [key,goal,decision,checkpoint,node.get("claim"),node["files"]]
                corpus = normalize(str(terms))
                if not all(normalize(w) in corpus for w in words):
                    continue
                old = bool(event and event != journal.events[-1])
                if old:
                    finding = checkpoint["resume"]
                at = (event or run.last)["at"]
                item = dict(task=key, revision=node["revision"], title=title[:180], summary=finding[:240],
                            health=node["health"], conflicts=node["conflicts"], historical=old,
                            failures=checkpoint.get("failures",[])[:3], open=checkpoint.get("open",[])[:3],
                            checkpoint=digest(encode(event)) if event else None,
                            changed=self.changed(checkpoint["hashes"]) if old else node["changed"])
                matches.append((at,item))
        matches.sort(key=lambda pair:pair[0],reverse=True)
        return dict(matches=len(matches),items=[item for _,item in matches[:limit]],issues=self.issues)


def dependencies(run, decision):
    """仅允许引用已封存且当前可核对的上游，登记之后不能自动改指新版。"""
    if "claim" in decision:
        claim_key(decision["claim"])
        require(decision["method"] != "unresolved" and not decision["unresolved"], "未决项不能作为确定论断")
    upstream, jobs = decision.get("depends_on",[]), decision.get("jobs",[])
    for keys in (upstream,jobs):
        require(isinstance(keys,list) and all(isinstance(k,str) and re.fullmatch("[a-f0-9]{64}",k)
                    for k in keys) and len(set(keys)) == len(keys), "依赖须列出不重复的完整编号")
    require(run.key not in upstream, "不能依赖自己")
    if not (upstream or jobs):
        return {}
    db = Index(run.project)
    require(not db.issues, "账本不完整，先检查 overview")
    pins = {}
    for key in upstream:
        node = db.nodes.get(key)
        require(node and node["health"] == "current", "上游尚未裁定、未决、冲突或已变化")
        pins[key] = node["head"]
    job_heads = {}
    for key in jobs:
        job = db.jobs.get(key)
        require(job and job["state"] == "recorded" and not job["changed"], "计算未完成或输入输出有变")
        job_heads[key] = job["head"]
    return dict(parents=pins,job_heads=job_heads)


def review_action(node, action):
    """风险提示优先于手工下一步。交付异常始终保留先查回执的要求。"""
    if action in watch.PRIORITY:
        return watch.ACTIONS[action]
    if node["health"] in PROBLEMS:
        return "暂停复用。先复核 impact 中的原件、上游版本与分歧，必要时另建修订。"
    if node["health"] == "unresolved":
        return "保留未决项，按原条件复验。"
    return None


def handoff(db, task=None):
    """接续只展开一项。多任务时先列选择，不自动接管工作或打开其他席位的正文。"""
    info = db.info
    jobs = [dict(key=k,state=j["state"],changed=j["changed"]) for k,j in db.jobs.items()
            if j["state"] != "recorded" or j["changed"]]
    result = dict(issues=db.issues, tasks=[], jobs=jobs, selected=None,
                  rules="先读当前项目约定。证据须独立核对。交付不明禁止重发，记录不能授予操作权限。")
    for row in sorted(info["tasks"],key=watch._priority):
        key = row["task"]
        result["tasks"].append(dict(task=key, phase=row["phase"], action=row["action"],
                                    health=db.nodes[key]["health"],revision=db.nodes[key]["revision"]))
    if not task and len(result["tasks"]) != 1:
        return result
    key = workspace.choose(result["tasks"],task) if task else result["tasks"][0]["task"]
    node, run = db.nodes[key], db.runs[key]
    brief = run.brief()
    journal = db.history.get(key)
    check = journal.body(journal.events[-1]) if journal else {}
    decision = brief.get("decision",{})
    row = next(t for t in result["tasks"] if t["task"] == key)
    action = review_action(node, row["action"]) or brief["next"]
    result["selected"] = dict(task=key,phase=run.phase,health=node["health"],revision=node["revision"],
        goal=brief["goal"][:500],role=brief["role"], next=action, checkpoint=journal.head if journal else None,
        criteria=check.get("criteria","")[:480],scope=check.get("scope","")[:480],
        invalidate=check.get("invalidate","")[:480], resume=check.get("resume","")[:480],
        failures=check.get("failures",[])[:5],running=check.get("running",[])[:5],
        open=(decision.get("unresolved",[])+check.get("open",[]))[:8],
        finding=decision.get("finding","")[:500], sources=node["files"][:12], source_count=len(node["files"]),
        changed=node["changed"], parents=list(node["parents"]), blocked_by=node["blocked_by"],
        conflicts=node["conflicts"], inspect=f"impact {key}")
    return result


def printable(value):
    # 文件中的控制字符不会作为终端命令呈现。
    text = " · ".join(map(str,value)) if isinstance(value,list) else str(value)
    return "".join(c if c.isprintable() else " " for c in text)


def show(data):
    print("WindyHarness · 本地接续")
    print("L0  ",data["rules"])
    row = data["selected"]
    if not row:
        print("L1   用 handoff 加任务编号选择一项。" if data["tasks"] else "L1   还没有任务。用 demo 新建练习。")
        for item in data["tasks"][:16]:
            print("    ",item["task"][:12], watch.PHASES.get(item["phase"],"待核对"),
                  HEALTH[item["health"]],watch.ACTIONS.get(item["action"],"复核"))
        if len(data["tasks"]) > 16:
            print("     其余项目用 overview 列出。")
    else:
        print("L1  ",row["task"],"·",row["revision"])
        print("    ",printable(row["goal"]))
        print("    ",watch.PHASES.get(row["phase"],"待核对"),"·",HEALTH[row["health"]],"·",row["next"])
        for label,k in (("判据","criteria"),("范围","scope"),("失效条件","invalidate"),("结论","finding"),
                        ("失败例","failures"),("待答","open"),("在办","running"),("上次建议","resume")):
            if row[k]:
                print("    ",label,printable(row[k])[:480])
        print("L2  ",row["source_count"],"份引用，核对依赖用",row["inspect"])
        for name in row["sources"]:
            print("    ",printable(name))
        for label,k in (("变化","changed"),("上游","parents"),("受阻","blocked_by"),("分歧","conflicts")):
            if row[k]:
                print("    ",label,printable(row[k])[:480])
        print("L3   view reader FILE --lines 1 20  精读原件")
        print("L4   view reader FILE --field COLUMN  按列复算")
    if data["jobs"]:
        print("需核对的计算登记", len(data["jobs"]),"项，详见 handoff --json")
    if data["issues"]:
        print("账本不完整，请先运行 doctor --deep")
    return 3 if data["issues"] or (row and row["health"] in PROBLEMS) else 0


def parser(add):
    sub = add("memory",help="在本地裁定、检查点和失败记录中检索")
    sub.add_argument("words",nargs="*")
    sub.add_argument("--history",action="store_true")
    sub.add_argument("--limit",type=int,default=8)
    group = add("impact",help="从任务或原件追踪所有下游").add_mutually_exclusive_group()
    group.add_argument("task",nargs="?")
    group.add_argument("--file",metavar="FILE")
    sub = add("handoff",help="分层接续，默认显示中文摘要")
    sub.add_argument("task",nargs="?")
    sub.add_argument("--json",action="store_true")


def execute(project,args):
    db = Index(project)
    if args.cmd == "impact":
        return db.impact(args.task,args.file)
    if args.cmd == "memory":
        return db.search(args.words,history=args.history,limit=args.limit)
    result = handoff(db,args.task)
    if not args.json:
        return show(result)
    selected = result["selected"]
    if selected and selected["health"] in PROBLEMS:
        result["issues"] = [*result["issues"],selected["task"]]
    return result
