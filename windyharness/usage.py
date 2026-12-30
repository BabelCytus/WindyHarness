"""显式导入用量字段。本地账本不保存会话正文、工具参数、账户或原始路径。"""
from collections import defaultdict
from datetime import datetime
import math
import os
import statistics

from .store import atomic, digest, encode, load, locked, opened, parse, require, safe_dir, store

COUNTERS = ("input", "cached", "output", "reasoning", "total", "compactions", "agents")
KINDS = ("observed", "simulated", "estimated")


def timestamp(value):
    if isinstance(value, str):
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
        require(instant.tzinfo, "时刻需含时区")
        return instant.timestamp()
    require(type(value) in (int, float) and math.isfinite(value) and value >= 0, "缺少采样时刻")
    return value


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def sample(provider, event, at, *, kind="observed", session="", quotas=None, **counts):
    require(provider in ("codex", "neon") and kind in KINDS and event, "供应方或记录来源无效")
    require(counts.keys() <= set(COUNTERS) and all(v is None or type(v) is int and v >= 0
            for v in counts.values()), "Token 或事件计数无效")
    for part, total in (("cached", "input"), ("reasoning", "output")):
        if counts.get(part) is not None and counts.get(total) is not None:
            require(counts[part] <= counts[total], "包含关系不成立")
    levels = {}
    for window, pair in (quotas or {}).items():
        used, reset = pair
        require(window in ("5h", "weekly") and number(used) and 0 <= used <= 100,
                "额度窗口或百分比无效")
        levels[window] = [used, timestamp(reset) if reset is not None else None]
    sid = digest(encode([provider, session]))[:20]
    return dict(provider=provider, id=digest(encode([provider, kind, sid, event])), kind=kind,
                at=timestamp(at), session=sid, quotas=levels, **{k: counts.get(k) for k in COUNTERS})


def manual(entry):
    require(isinstance(entry, dict) and "kind" in entry, "手填记录须标明 kind")
    return sample(**entry)


def codex(stream, *, since=None, until=None, after_first=False):
    """以 session_meta.id 定位，累计量差分。首次事件用当前总计，可能含接续历史。"""
    # 事件视窗为 (since, until]。无起点或上一拍漏报的累计分项无法归到当前这一拍。
    require(since is None or until is None or since < until, "起始时刻须早于截止时刻")
    require(not after_first or since is None, "首读基线不能与指定起点并用")
    previous = {}
    anchored = set()
    available = None
    session = None
    indices = {"compacted": 0, "collab_agent_spawn_end": 0}
    for line in stream:
        row = parse(line)
        event, payload = row["type"], row.get("payload") or {}
        if event == "session_meta":
            require(payload["id"] and session in (None, payload["id"]), "一次只导入一个会话")
            session = payload["id"]
            continue
        subtype = payload.get("type") if event == "event_msg" else event
        if subtype not in (*indices, "token_count"):
            continue
        require(session, "缺少会话头")
        at = row["timestamp"]
        end = timestamp(at)
        if until is not None and end > until:
            continue
        before = since is not None and end <= since
        if subtype in indices:
            if before:
                continue
            if subtype == "collab_agent_spawn_end" and not payload.get("new_thread_id"):
                continue
            indices[subtype] += 1
            field = "agents" if subtype == "collab_agent_spawn_end" else "compactions"
            yield sample("codex", [subtype, at, indices[subtype]], at, session=session, **{field: 1})
            continue
        limits = payload.get("rate_limits") or {}
        quotas = {}
        if limits.get("limit_id") == "codex":
            for key in ("primary", "secondary"):
                bucket = limits.get(key) or {}
                window = {300: "5h", 10080: "weekly"}.get(bucket.get("window_minutes"))
                if window and bucket.get("used_percent") is not None:
                    quotas[window] = [bucket["used_percent"], bucket.get("resets_at")]
        info = payload.get("info") or {}
        totals = info.get("total_token_usage") or {}
        delta = {}
        present = set()
        changed = False
        for key, field in zip(COUNTERS, ("input_tokens", "cached_input_tokens", "output_tokens",
                                         "reasoning_output_tokens", "total_tokens")):
            if totals.get(field) is not None:
                current = totals[field]
                require(type(current) is int and current >= previous.get(key, 0),
                        "累计读数倒退，请隔离重置段")
                step = current - previous.get(key, 0)
                changed |= step != 0
                if before:
                    anchored.add(key)
                # 实时面板逐字段以首读为基线，保留同一时间戳内的后续差分。
                known = (key in previous) if after_first else (since is None or key in anchored)
                if known and (available is None or key in available):
                    delta[key] = step
                present.add(key)
                previous[key] = current
        if present:
            available = present
        if after_first:
            changed = bool(delta)  # 两次同值的可观测增量为零，只有首读则未知。
        if not before and (quotas or changed):
            yield sample("codex", [at, totals, quotas], at, session=session, quotas=quotas,
                         **(delta if changed else {}))


def neon_receipt(row):
    """旧版严格单轮回执只记录总量和发前余量。未记录的分项保持空缺。"""
    result = row["result"]
    require(row.get("delivery") == "answered" and row.get("check") == "ready" and
            result["model"] == row["requested_model"] == "gemini-4-neon-high" and
            result["permission"] == "strict" and result["turns"] == 1, "非核实的单轮回执")
    quota = {k: [(1 - remaining) * 100, None]
             for k, remaining in result.get("quota_before", {}).items() if k in ("weekly", "5h")}
    return sample("neon", row["digest"], row["started"], session=row["round"],
                  total=result.get("tokens"), quotas=quota)


def transcript(stream, session):
    """仅限明确使用 input_tokens=未缓存输入口径的逐步导出，包含单列的压缩步骤。"""
    for n, line in enumerate(stream):
        r = parse(line)
        fresh, cached = r.get("input_tokens"), r.get("cache_read_tokens")
        kind = str(r.get("type", "")).upper()
        compressed = kind == "CHECKPOINT"
        if compressed and r.get("status", "DONE") != "DONE":
            continue
        if kind and not compressed and kind != "PLANNER_RESPONSE" and r.get("source") != "MODEL":
            continue
        if not compressed and fresh is None and cached is None and "output_tokens" not in r:
            continue
        incoming = fresh + cached if fresh is not None and cached is not None else None
        at = next((r[k] for k in ("completed_at","updated_at","created_at","timestamp") if r.get(k) is not None), None)
        if number(at) and at > 10**11:
            at /= 1000
        yield sample("neon", [r.get("step_index", n), at, kind], at, session=session,
                     input=incoming, cached=cached, output=r.get("output_tokens"),
                     total=r.get("total_tokens"), reasoning=r.get("reasoning_output_tokens"),
                     compactions=int(compressed))


def complete_rows(path):
    # 活动会话可能在末尾追加。记录开始时的字节位置，跳过未写完的最后一行。
    with opened(path.parent, path.name, growing=True) as f:
        info = os.fstat(f.fileno())
        while f.tell() < info.st_size:
            line = f.readline(info.st_size-f.tell())
            if not line.endswith(b"\n"):
                break
            if b'"session_meta"' in line or b'"token_count"' in line or b'"compacted"' in line or b'"collab_agent_spawn_end"' in line:
                yield line


def observe(codex_files, neon_files, until, since=None):
    require(since is None or since < until, "起始时刻须早于截止时刻")
    require(codex_files or neon_files, "需要显式指定文件")
    require(not set(codex_files).intersection(neon_files), "不能混用同一来源")
    unique, groups = {}, []
    for path in dict.fromkeys([*codex_files, *neon_files]):
        if path in codex_files:
            keep = list(codex(complete_rows(path.absolute()), since=since, until=until))
        else:
            record = neon_receipt(load(path.absolute()))
            keep = [record] if record["at"] <= until and (since is None or since < record["at"]) else []
        require(keep, "窗口内没有可用的用量记录")
        group, = summarize(keep)
        groups.append({k:v for k,v in group.items() if k not in ("trend","account")})
        for r in keep:
            require(r["id"] not in unique or unique[r["id"]] == r, "重复记录口径冲突")
            unique[r["id"]] = r
    result = dict(until=until, groups=groups, observations=summarize(list(unique.values())))
    if since is not None:
        result.update(since=since, attribution="events_ending_in_window")
    return result


def record(project, samples):
    folder = safe_dir(store(project) / "usage")
    path = folder / "ledger.json"
    with locked(folder):
        ledger = load(path) if path.exists() else {}
        before = len(ledger)
        for row in samples:
            require(row["id"] not in ledger or ledger[row["id"]] == row, "同一回执计量不一致")
            ledger[row["id"]] = row
        if len(ledger) != before:
            atomic(path, encode(ledger))
        return len(ledger) - before


def samples(project):
    from .store import existing
    base = existing(project)
    if base is None:
        return []
    path = base / "usage/ledger.json"
    return list(load(path).values()) if path.exists() else []


def weighted(row, weights):
    """权重由研究者指定。推理是输出的子集，压缩只计已记录的 Token。"""
    if weights is None or any(row.get(k) is None for k in ("input", "cached", "output")):
        return None
    require(len(weights) == 3 and all(number(x) and x >= 0 for x in weights), "需三项非负权重")
    return sum(x * w for x, w in zip((row["input"] - row["cached"], row["cached"], row["output"]), weights))


def calibrate(intervals, weights):
    """只允许事先确认窗口无其它活动的配对读数。实际扣额 / 自定义工作量，取中位数。"""
    rates, end = [], -1
    group = set()
    for pair in intervals:
        before, after = pair["before"], pair["after"]
        window = pair["window"]
        records = pair["steps"]
        require(pair.get("isolated") is True and end <= before["at"] < after["at"] and records,
                "缺失隔离声明、窗口重叠或空窗口")
        end = after["at"]
        group.update((r["provider"], r["kind"], window) for r in [before, after, *records])
        require(len(group) == 1 and all(before["at"] < r["at"] <= end for r in records)
                and len(set(r["id"] for r in records)) == len(records), "混用供应方、来源或重复计量")
        a, reset = before["quotas"][window]
        b, reset2 = after["quotas"][window]
        require(reset and reset == reset2 and end < reset and b > a, "重置、回升或分辨率不足")
        units = [weighted(r, weights) for r in records]
        require(all(x is not None for x in units) and sum(units) > 0, "缺少计量分项")
        rates.append((b - a) / sum(units))
    require(len(rates) >= 3, "至少需要三段可比窗口")
    provider, kind, window = group.pop()
    return dict(provider=provider, source=kind, window=window, samples=len(rates),
                estimate_pp_per_unit=statistics.median(rates), spread=[min(rates), max(rates)])


def summarize(rows, weights=None, idle_minutes=None):
    """全局用量按模型和来源分组。额度为账户观测，混用时无法归因到特定任务。"""
    groups = defaultdict(list)
    for row in rows:
        groups[row["provider"], row["kind"]].append(row)
    output = []
    for (provider, kind), bucket in sorted(groups.items()):
        bucket.sort(key=lambda x: x["at"])
        result = dict(provider=provider, kind=kind, samples=len(bucket))
        for field in COUNTERS:
            numbers = [r[field] for r in bucket if r[field] is not None]
            result[field] = sum(numbers) if numbers else None
        matched = [r for r in bucket if r["input"] and r["cached"] is not None]
        denom = sum(r["input"] for r in matched)
        paired_cached = sum(r["cached"] for r in matched)
        result.update(cache_ratio=paired_cached / denom if denom else None,
                      paired_fresh=denom - paired_cached if denom else None,
                      paired_input=denom or None, paired_steps=len(matched))
        measured = [r for r in bucket if any(r[k] is not None for k in COUNTERS[:5])]
        result["coverage"] = {field:sum(r[field] is not None for r in measured) for field in COUNTERS[:5]}
        result["token_samples"] = len(measured)
        result["sessions"] = len({r["session"] for r in bucket})
        units = [weighted(r, weights) for r in measured]
        result["estimated_units"] = sum(units) if units and None not in units else None
        result["weights"] = weights
        result["trend"] = [[r["at"], r["input"], r["cached"], r["output"], r["total"]]
                           for r in measured[-36:]]
        levels = {}
        for window in ("5h", "weekly"):
            points = [[r["at"], *r["quotas"][window]] for r in bucket if window in r["quotas"]]
            if points:
                values = [p[1] for p in points]
                reset = points[0][2]
                comparable = (result["sessions"] == 1 and len(points) >= 2
                              and reset is not None and points[-1][0] < reset
                              and all(p[2] == reset for p in points) and sorted(values) == values)
                levels[window] = dict(samples=len(points), first=points[0], last=points[-1],
                                      delta_pp=values[-1] - values[0] if comparable else None)
        result["account"] = levels
        result["cold_hints"] = None
        if idle_minutes is not None:
            require(number(idle_minutes) and idle_minutes > 0, "空闲时间须为正分钟数")
            last = {}
            hints = 0
            for r in matched:
                old = last.get(r["session"])
                if old and r["at"] - old["at"] >= idle_minutes * 60 and old["cached"] and not r["cached"]:
                    hints += 1
                last[r["session"]] = r
            result["cold_hints"] = hints if matched else None
            result["idle_minutes"] = idle_minutes
        output.append(result)
    return output
