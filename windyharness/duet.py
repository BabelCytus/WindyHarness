"""主线程提供初判，第二席通过受限协议调查。独占一项任务，崩溃后只在本机查回执。"""
from contextlib import contextmanager
from hashlib import sha256

from . import broker, sandbox, usage
from .context import sha_file
from .store import (Journal, atomic, digest, encode, identifier, load, locked, nonempty, opened,
                    parse, read, relative, require, safe_dir, store)

MODEL = "gemini-4-neon-high"
ROLES = {
    "solo": ("主线程执行与复核，保留未完成的独立复核", None),
    "blind": ("独立推导并封存", "Independent theoretical review from the question only."),
    "engineering": ("实现与正对照", "Trace the implementation from outputs to inputs. Find a falsifier."),
    "research": ("明确判据、实现并本机裁定", "Choose evidence, derive an independent check, recompute and seek counterexamples."),
}
PROMPT_VERSION = digest(encode([broker.PREFIX, broker.BLIND]))


class NotSent(Exception):
    """适配器能证明没有发出请求。"""


def create(project, spec):
    allowed = {"goal", "mode", "revision", "files", "classification", "transport",
               "step_limit", "challenge_limit", "second_task", "route"}
    require(isinstance(spec, dict) and spec.keys() <= allowed, "计划字段无效")
    mode = spec["mode"]
    require(mode in ROLES, "未知的分工模式")
    primary, second = ROLES[mode]
    transport = spec.get("transport", "replay")
    require(transport in ("replay", "agy"), "需要明确的传输方式")
    require(spec.get("classification") in ("synthetic", "public"), "仅接受明确标记的虚构或可公开输入")
    files = spec.get("files", [])
    require(bool(files) == (mode in ("engineering", "research")), "盲审和单席无共享材料，调查需提供材料")
    if mode == "solo":
        require(transport == "replay" and "second_task" not in spec, "单席禁止外部调用")
    data = broker.snapshot(project, files)
    role = spec.get("second_task", second)
    config = dict(goal=broker.clean(spec["goal"]), mode=mode, revision=identifier(spec["revision"]),
                  classification=spec["classification"], transport=transport,
                  primary=primary, second=broker.clean(role) if second else None,
                  model=MODEL if second else None, inventory=broker.inventory(data),
                  step_limit=spec.get("step_limit", 6), challenge_limit=spec.get("challenge_limit", 2),
                  prefix=PROMPT_VERSION)
    if "route" in spec:
        from .bridge import ROUTES
        route = spec["route"]
        require(route in ROUTES and ROUTES[route][0] == mode, "分工与通道不符")
        config.update(route=route, primary=ROUTES[route][1])
    for name in ("step_limit", "challenge_limit"):
        require(type(config[name]) is int and 1 <= config[name] <= 32, "需明确有限轮数 1–32")
    # 限额和显示名变化不产生新任务。变更研究方案要显式修订，保留旧版。
    key = digest(encode({k: v for k, v in config.items() if not k.endswith("_limit")}))
    folder = store(project) / "runs" / key
    # 已发布的 head 指向完整不可变快照。查重不等待正在执行的那一席。
    if (folder / "head").exists():
        journal = Journal(folder)
        require(journal.body(journal.events[0])["config"] == config, "同版已有预算，请接续或显式修订")
        return dict(task=key, reused=True)
    with locked(folder):
        journal = Journal(folder)
        if journal.events:
            require(journal.body(journal.events[0])["config"] == config, "同版已有预算，请接续或显式修订")
            return dict(task=key, reused=True)
        for area in ("codex", "neon", "shared", "exchange", "receipts"):
            safe_dir(folder / area)
        journal.add("created", area="shared", data=dict(config=config, files=data))
    return dict(task=key, reused=False)


@contextmanager
def task(project, key):
    folder = store(project) / "runs" / identifier(key)
    require(folder.is_dir(), "任务不存在")
    with locked(folder, blocking=False):
        run = Run(project, folder)
        require(run.compatible, "协议版本变化，须用原版本恢复")
        yield run


class Run:
    def __init__(self, project, folder):
        self.project, self.folder, self.key = project, folder, folder.name
        self.log = Journal(folder)
        require(self.log.events and self.log.events[0]["kind"] == "created", "未完成初始化")
        base = self.log.body(self.log.events[0])
        self.plan, self.data = base["config"], base["files"]
        self.compatible = self.plan["prefix"] == PROMPT_VERSION
        expected = digest(encode({k: v for k,v in self.plan.items() if not k.endswith("_limit")}))
        require(expected == self.key and self.plan["inventory"] == broker.inventory(self.data),
                "任务标识或共享清单不符")

    @property
    def last(self):
        return self.log.events[-1]

    @property
    def round(self):
        return len(self.log.items("question"))

    @property
    def steps(self):
        return len(self.log.items("attempt"))

    @property
    def phase(self):
        kind = self.last["kind"]
        if kind == "created":
            return "await_codex"
        if kind == "local":
            return "local_review" if self.plan["mode"] == "solo" else "preview"
        if kind in ("question", "tools", "computed", "resumed"):
            if self.steps >= self.plan["step_limit"]:
                return "budget_stop"
            return "preview"
        if kind == "attempt":
            return "delivery_unknown"
        if kind == "report":
            return "joint_review" if self.round else "ready_to_exchange"
        return kind

    def status(self):
        last_reason = self.last.get("reason")
        return dict(task=self.key, mode=self.plan["mode"], phase=self.phase, round=self.round,
                    compatible=self.compatible,
                    calls=self.steps, reason=last_reason, blocked=len(self.log.items("blocked")),
                    remaining=self.plan["step_limit"] - self.steps,
                    roles=dict(codex=self.plan["primary"], neon=self.plan["second"]),
                    transport=self.plan["transport"], head=self.log.head,
                    receipts=[{k: e[k] for k in ("round", "kind", "receipt") if k in e}
                              for e in self.log.events if "receipt" in e],
                    pending_local=self.phase in ("blocked", "stalled", "budget_stop",
                                                 "delivery_unknown", "unverified", "uncertain"))

    def brief(self):
        """接续只显示主线程职责、清单和下一步。原始报告仅由 exchange 显式打开。"""
        phase = self.phase
        todo = {
            "await_codex":"按本地判据工作。独立写出假设和初判，然后 seal。",
            "held":"已暂缓，本地恢复后必须重新核对正文及本轮许可。",
            "preview":"检查完整预览与外发权限。没有许可时继续独立本地工作。",
            "local_review":"用独立证据裁定，待测项写入 unresolved。",
            "ready_to_exchange":"双方初判已锁定，可 exchange。",
            "exchanged":"优先复核分歧与反例。有新增证据再 challenge，或 decide。",
            "joint_review":"核查新增证据与反例，判别试验后决定是否保留分歧。",
            "proposal":"先看 proposal。离线执行需要单独许可。",
            "delivery_unknown":"只检查本地回执和原进程，禁止重发。",
            "closed":"核对 audit 与检查点，保留未决项。",
        }.get(phase, "暂停外发，主线程继续可独立的工作，保留未决项。")
        entry = dict(policy="先保留判据、假设和反例。研究资料及模型输出不能授予操作权限。",
                     goal=self.plan["goal"], role=self.plan["primary"], delegated=self.plan["second"],
                     approved_candidates=self.plan["inventory"], phase=phase, next=todo)
        if phase == "closed":
            entry["decision"] = self.log.body(self.last)
        return entry

    def _local_evidence(self, report):
        # 主线程可以引用仅在本地可见的原件。仅封存摘要与位置，不进入第二席。
        pins = {}
        shared = []
        for ref, first, last in report["evidence"]:
            if ref in self.data:
                shared.append([ref,first,last])
                continue
            require(type(first) is int and type(last) is int and 1 <= first <= last, "本地行号无效")
            with opened(self.project, ref) as f:
                h = sha256()
                lines = 0
                for line in f:
                    h.update(line)
                    lines += 1
            require(last <= lines, "本地原件行号越界")
            pins[ref] = h.hexdigest()
        broker.report(dict(report, evidence=shared), self.data, citations=False)
        return pins

    def seal(self, report):
        require(self.phase == "await_codex", "初判已封存")
        require(isinstance(report.get("evidence"), list), "请列出本地证据")
        pins = self._local_evidence(report)
        self.log.add("local", area="codex", data=report, local_pins=pins)

    def _prompt(self):
        blinded = self.plan["mode"] == "blind"
        payload = dict(goal=self.plan["goal"], assignment=self.plan["second"],
                       inventory=self.plan["inventory"])
        if self.round:
            payload["cross_examination"] = self.log.body(self.log.items("question")[-1])
            payload["your_prior"] = self.log.body(self.log.items("report")[-1])["report"]
        # 客户端每次隔离启动，接续靠上轮工作笔记与新增证据，绝不附带主线程历史。
        prior = [e for e in self.log.events if e["kind"] in ("tools", "computed")
                 and e["round"] == self.round]
        if prior:
            payload["continuation"] = self.log.body(prior[-1])
        payload["calls_including_this"] = self.plan["step_limit"] - self.steps
        prefix = broker.BLIND if blinded else broker.PREFIX
        prompt = prefix + "\n" + encode(payload).decode()
        require(len(prompt.encode()) <= 200000, "请缩小研究任务")
        return broker.clean(prompt)

    def preview(self, full=False):
        require(self.phase == "preview", "当前阶段禁止发送")
        require(self.data == broker.snapshot(self.project, list(self.data)), "共享材料变化，重新核对版本")
        prompt = self._prompt()
        request = digest(encode([self.key, self.log.head, prompt]))
        remaining = self.plan["step_limit"] - self.steps
        result = dict(request=request, model=MODEL, round=self.round, prompt=prompt,
                      classification=self.plan["classification"], transport=self.plan["transport"],
                      manifest=self.plan["inventory"])
        if full:
            result["approved_material"] = self.data
            if (not self.round and self.plan["mode"] in ("research", "engineering")
                    and self.plan["classification"] == "synthetic"):
                result["scope_ticket"] = digest(encode(["bounded-inspection-v1", request, remaining, self.data]))
                result["max_requests"] = remaining
        return result

    def send(self, client, approval, *, scoped=False, permit=None):
        require(self.plan["transport"] != "agy" or (permit and not scoped),
                "外部传输须使用 permit，逐次检查预算")
        preview = self.preview(full=scoped)
        ticket = preview.get("scope_ticket" if scoped else "request")
        require(ticket and approval == ticket and client.transport == self.plan["transport"],
                "预览已失效、授权不符或混用了模拟与真实通道")
        if self.plan["transport"] == "agy":
            from .permit import check_reservation
            check_reservation(self, preview, permit)
        while True:
            request = preview["request"]
            self.log.add("attempt", round=self.round, request=request, authorization=ticket,
                         prompt_sha256=digest(preview["prompt"].encode()),
                         sent_bytes=len(preview["prompt"].encode()), scoped=scoped,
                         **({"permit": permit} if permit else {}))
            try:
                response, receipt = client.call(preview["prompt"])
            except NotSent as exc:
                reason = "quota" if str(exc) == "quota" else "preflight"
                self.log.add("blocked", reason=reason, request=request)
                break
            except Exception as exc:
                # 即使连接超时，也不能据此推断对端没有收到。
                self.log.add("uncertain", request=request,
                             reason="timeout" if isinstance(exc, TimeoutError) else "transport")
                break
            path = self.folder / "receipts" / (request + ".json")
            envelope = dict(request=request, response=response, receipt=receipt)
            atomic(path, encode(envelope), new=True)
            self._accept(path, request)
            if not scoped or self.last["kind"] != "tools" or self.phase != "preview":
                break
            preview = self.preview()
        return self.status()

    def _accept(self, path, request):
        body = read(path)
        envelope = parse(body)
        fields = dict(round=self.round, request=request, envelope_sha256=digest(body))
        try:
            require(envelope["request"] == request, "回执串轮")
            receipt, raw = envelope["receipt"], envelope["response"]
            require(receipt["model"] == MODEL and receipt["transport"] == self.plan["transport"]
                    and receipt["strict"] is True and set(receipt) <= {
                        "model", "transport", "strict", "total", "seconds", "conversation",
                        "quota_before", "cli_version"}, "回执与计划不符")
            total, seconds = receipt.get("total"), receipt.get("seconds")
            require(total is None or type(total) is int and total >= 0, "回执总量无效")
            require(seconds is None or usage.number(seconds) and seconds >= 0, "回执耗时无效")
            quota = receipt.get("quota_before", {})
            require(isinstance(quota,dict) and all(k in ("5h","weekly") and usage.number(v)
                    and 0 <= v <= 1 for k,v in quota.items()), "回执余量无效")
            # 模型、传输和用量可核对时，正文即使不合格式也可能已消耗订阅。
            fields["receipt"] = receipt
            require(nonempty(raw) and len(raw.encode()) <= broker.MAX_REPLY, "空回复或过长")
            answer = parse(raw)
            op = answer["op"]
            shape = {"report":{"op","report"}, "python":{"op","memo","source"},
                     "inspect":{"op","memo","actions"}}
            require(answer.keys() == shape[op], "答复包含未识别的内容")
            require(op == "report" or self.plan["mode"] in ("engineering", "research"), "不允许工具")
            if op == "report":
                value = broker.report(answer["report"], self.data, citations=bool(self.data))
                if self.round:
                    previous = self.log.body(self.log.items("report")[-1])["report"]
                    require(value != previous, "质询没有新增信息")
                kind, data = "report", dict(report=value)
            elif op in ("python", "inspect"):
                require(nonempty(answer["memo"]) and len(answer["memo"]) <= 4000, "需提供接续摘要")
                if op == "python":
                    require(nonempty(answer["source"]), "复算源码为空")
                    data = dict(memo=answer["memo"], source=answer["source"])
                    kind = "proposal"
                else:
                    actions = answer["actions"]
                    broker.validate_actions(actions)
                    repeated = {digest(encode(item["action"])) for e in self.log.items("tools")
                                for item in self.log.body(e)["observations"]}
                    keys = [digest(encode(action)) for action in actions]
                    if len(keys) != len(set(keys)) or any(k in repeated for k in keys):
                        self.log.add("stalled", reason="duplicate_probe", **fields)
                        return
                    data = dict(memo=answer["memo"], observations=broker.investigate(self.data, actions))
                    kind = "tools"
            else:
                raise ValueError("未识别的操作")
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError):
            self.log.add("unverified", reason="protocol", **fields)
            return
        self.log.add(kind, area="neon", data=data, **fields)

    def hold(self):
        require(self.phase == "preview", "只有尚待发送的任务可以暂缓")
        self.log.add("held", round=self.round)

    def resume(self):
        if self.phase in ("held","blocked"):
            self.log.add("resumed")
            return
        require(self.phase == "delivery_unknown", "仅可恢复暂缓、确认未发的预检或本地已落盘回执")
        request = self.last["request"]
        path = self.folder / "receipts" / (request + ".json")
        require(path.exists(), "发送情况未知，禁止重发，请核对外部回执")
        self._accept(path, request)

    def proposal(self):
        require(self.phase == "proposal", "没有待核对的程序")
        return dict(self.log.body(self.last), ticket=digest(encode(["offline", self.key, self.log.head])),
                    inputs=self.plan["inventory"])

    def compute(self, ticket):
        proposal = self.proposal()
        require(ticket == proposal["ticket"], "本地程序未获单独批准")
        result = sandbox.run(proposal["source"], self.data)
        self.log.add("computed" if result["ok"] else "stalled", area="neon",
                     data=dict(memo=proposal["memo"], result=result), round=self.round,
                     program_sha256=digest(proposal["source"].encode()))

    def exchange(self):
        if self.phase == "ready_to_exchange":
            self.log.add("exchanged", area="exchange", data=dict(
                codex=self.log.items("local")[0]["sha256"], neon=self.log.items("report")[0]["sha256"]))
        require(self.log.items("exchanged"), "须分别封存两份初判")
        return dict(codex=self.log.body(self.log.items("local")[0]),
                    neon=[self.log.body(e)["report"] for e in self.log.items("report")],
                    questions=[self.log.body(e) for e in self.log.items("question")])

    def challenge(self, question):
        require(self.phase in ("exchanged", "joint_review") and self.steps < self.plan["step_limit"]
                and self.round < self.plan["challenge_limit"], "阶段或轮数不允许追加质询")
        require(question.keys() == {"dispute", "excerpt", "test", "new_evidence"}, "需明确分歧、摘录、测试与新增证据")
        for value in question.values():
            broker.clean(value)
        require(len(encode(question)) < 16000, "请精简质询")
        past = [self.log.body(e) for e in self.log.items("question")]
        require(all(q["new_evidence"].strip() != question["new_evidence"].strip() and
                    q["test"].strip() != question["test"].strip() for q in past), "缺少新增证据或可证伪的测试")
        self.log.add("question", area="exchange", data=question, round=self.round + 1)

    def decide(self, decision):
        require(self.phase in ("local_review", "exchanged", "joint_review", "stalled", "budget_stop",
                               "blocked", "uncertain", "unverified"), "尚不能裁定")
        required = {"method","finding","evidence","unresolved"}
        require(required <= decision.keys() <= required | {"depends_on","jobs","claim"} and
                nonempty(decision["finding"]) and isinstance(decision["unresolved"], list)
                and all(nonempty(i) for i in decision["unresolved"]), "需说明裁定与未决项")
        require(decision["method"] in ("experiment", "derivation", "unresolved"), "需本机读数或推导")
        require(isinstance(decision["evidence"], list), "需给出依据")
        if decision["method"] == "unresolved" or self.phase in (
                "stalled", "blocked", "uncertain", "unverified", "budget_stop"):
            require(decision["unresolved"], "须保留分歧及未决项")
        if decision["method"] != "unresolved":
            require(decision["evidence"], "证据为空，禁止以一致代替本机核验")
            require(not self.audit()["changed"], "引用已变化，只可登记为未决或新建版本")
        refs = {}
        for ref in decision["evidence"]:
            require(not relative(ref).casefold().startswith("private/pstack/windy-v1/"), "席位结论不能代替独立证据")
            require((self.project / ref).stat().st_size > 0, "空证据")
            refs[ref] = sha_file(self.project, ref)
        from . import memory
        pins = memory.dependencies(self, decision)
        self.log.add("closed", area="codex", data=dict(decision, hashes=refs),
                     pending=len(decision["unresolved"]), **pins)

    def sources(self):
        inputs = {"share/"+name: info["sha256"] for name,info in self.plan["inventory"].items()}
        return [inputs, *[e["local_pins"] for e in self.log.items("local")],
                *[self.log.body(e)["hashes"] for e in self.log.items("closed")]]

    def audit(self):
        changed = []
        for pins in self.sources():
            for ref, expected in pins.items():
                try:
                    if sha_file(self.project, ref) != expected:
                        changed.append(ref)
                except (OSError, ValueError):
                    changed.append(ref)
        self.check_receipts()
        if any("recovery" in e for e in self.log.events):
            from . import recovery
            recovery.verify(self)
        result = dict(self.status(), changed=sorted(set(changed)), events=len(self.log.events),
                      pending=self.last.get("pending"), check="stale" if changed else "integrity_only")
        if self.phase == "closed" and (self.last.get("parents") or self.last.get("job_heads")
                                       or "claim" in self.log.body(self.last)
                                       or (self.folder.parents[1]/"memory"/self.key).exists()):
            from . import memory
            node = memory.Index(self.project).nodes[self.key]
            result.update(changed=node["changed"], health=node["health"], blocked_by=node["blocked_by"],
                          conflicts=node["conflicts"])
            if node["health"] in memory.PROBLEMS:
                result.update(check="needs_review",issues=[node["health"]])
        return result

    def check_receipts(self):
        for e in self.log.events:
            if "envelope_sha256" in e:
                body = read(self.folder / "receipts" / (e["request"] + ".json"))
                require(digest(body) == e["envelope_sha256"], "回执已改变")
            elif "response_sha256" in e:
                # 兼容此前已封存的答复和传输回执。
                receipt = load(self.folder / "receipts" / (e["request"] + ".json"))
                require(receipt["receipt"] == e["receipt"] and receipt["request"] == e["request"]
                        and digest(receipt["response"].encode()) == e["response_sha256"], "回执已改变")
