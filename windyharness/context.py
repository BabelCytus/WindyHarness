"""L2 显示出处，L3 精读，L4 流式统计。索引只保留指纹、读数和用户主动登记的记录。"""
from collections import Counter
import csv
from hashlib import sha256
import heapq
import math
import os

from .store import (Journal, atomic, digest, encode, existing, identifier, load, locked, nonempty,
                    opened, regular, relative, require, safe_dir, signature, store)


# Windows 的 st_ctime 可能只有创建时间。即使签名相同也要重读原件，重建偏移。
RECHECK_CONTENT = os.name == "nt"


def sha_file(root, name):
    with opened(root, name) as stream:
        h = sha256()
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
        return h.hexdigest()


# 稀疏行号索引只在同一读者的同一版本内使用。每块记录起始字节和摘要，不缓存正文。
def _lines(stream, h, index):
    position = 0
    block = sha256()
    for n, raw in enumerate(stream, 1):
        h.update(raw)
        if index is not None:
            if (n-1) % index["stride"] == 0:
                index["offsets"].append(position)
                if n > 1:
                    index["blocks"].append(block.hexdigest())
                    block = sha256()
            block.update(raw)
            position += len(raw)
            index["rows"] = n
        yield raw.decode("utf-8")
    if index is not None and position:
        index["blocks"].append(block.hexdigest())


def _saved_offsets(path, info):
    if not os.path.lexists(path):
        return None
    regular(path)
    try:
        item = load(path)
        if isinstance(item,dict) and item.get("signature")==info:
            seal = item.pop("seal",None)
            if digest(encode(item))==seal:
                return item
    except (ValueError,RecursionError):
        pass
    # 损坏的可再生索引丢弃后全文重建。链接或权限错误交上层拒绝。
    return None


def _window(stream, index, first=1, last=32):
    require(1 <= first <= last and last - first < 500, "每次读取 1 至 500 行")
    require(first <= index["rows"],"行号越界或文件为空")
    stride = index["stride"]
    start, stop = (first-1)//stride, (min(index["rows"],last)-1)//stride
    stream.seek(index["offsets"][start])
    selected = []
    for i in range(start,stop+1):
        h = sha256()
        for n in range(i*stride+1,min((i+1)*stride,index["rows"])+1):
            raw = stream.readline()
            h.update(raw)
            if first <= n <= last:
                selected.append(raw.decode("utf-8"))
        require(h.hexdigest()==index["blocks"][i],"精读块与版本不符，请用 --force 复核原件")
    return excerpt(selected,1,len(selected))


def _read_view(project, name, folder, info, options, force):
    # 小文件直接重读。大文件至少每 128 行定位一次，限制极大文件的索引项数量。
    size = info[2]
    path = folder/"offsets"/(digest(name.encode())+".json")
    targeted = "field" not in options and "terms" not in options
    index = None
    if size >= 65536:
        if targeted and not force:
            old = _saved_offsets(path,info)
            if old:
                with opened(project,name) as stream:
                    return _window(stream,old,**options), old["sha256"]
        index = dict(signature=info, stride=max(128,(size+65535)//65536), offsets=[],blocks=[],rows=0)
    h = sha256()
    with opened(project,name) as f:
        lines = _lines(f,h,index)
        if "field" in options:
            result = summarize(lines,sep="\t" if name.endswith(".tsv") else ",",**options)
        elif "terms" in options:
            result = scan_log(lines,**options)
        else:
            result = excerpt(lines,**options)
    current = h.hexdigest()
    if index is not None:
        index.update(sha256=current)
        index["seal"] = digest(encode(index))
        atomic(path,encode(index))
    return result,current


def reading(text):
    """宽整数逐值比较。历史小读数保持浮点序列化，避免无意义的报文变化。"""
    token = text.strip()
    if 15 <= len(token) <= 308 and token.isascii() and token.lstrip("+-").isdigit():
        return int(token)
    return float(token)


def summarize(lines, field, *, sep=",", threshold=None, limit=5):
    """逐行统计，返回高侧极值与异常的原件行号。缺测、非数和格式错误单列。"""
    require(1 <= limit <= 100 and (threshold is None or math.isfinite(threshold)), "统计参数无效")
    reader = csv.reader(lines, delimiter=sep, strict=True)
    header = next(reader, [])
    require(field in header and len(set(header)) == len(header), "列不存在或表头重复")
    index = header.index(field)
    counts = Counter()
    examples, highest = [], []
    low = high = None
    mean = m2 = 0.0
    origin = 0
    for row in reader:
        counts["rows"] += 1
        n = reader.line_num
        if len(row) != len(header):
            error = "width"
        else:
            raw = row[index]
            try:
                x = reading(raw)
            except ValueError:
                x = math.nan
            error = None if math.isfinite(x) else ("invalid" if raw.strip() else "missing")
        if error:
            counts[error] += 1
            if len(examples) < limit:
                examples.append([n, error])
            continue
        counts["finite"] += 1
        if threshold is not None:
            counts["above" if x > threshold else "at" if x == threshold else "below"] += 1
        low = x if low is None else min(x, low)
        high = x if high is None else max(x, high)
        # 纳秒时间戳可超过双精度浮点能逐一表示的整数范围。先以同量纲整数平移。
        if counts["finite"] == 1 and isinstance(x, int):
            origin = x
        centered = x - origin
        delta = centered - mean
        mean += delta / counts["finite"]
        m2 += delta * (centered - mean)
        if len(highest) < limit:
            heapq.heappush(highest, (x, -n))
        elif x > highest[0][0]:
            heapq.heapreplace(highest, (x, -n))
    require(math.isfinite(m2) and math.isfinite(mean), "统计量溢出")
    average = origin + int(mean) if origin and mean.is_integer() else origin + mean
    return dict(field=field, threshold=threshold, counts=dict(counts), min=low, max=high,
                **(dict(mean_origin=origin, mean_offset=mean) if origin else {}),
                mean=average if low is not None else None,
                std=math.sqrt(max(0, m2 / counts["finite"])) if low is not None else None,
                highest=[[-n, x] for x, n in sorted(highest, reverse=True)], errors=examples)


def scan_log(lines, terms, limit=5):
    require(1 <= limit <= 100 and terms and all(nonempty(t) for t in terms), "需要异常关键词")
    counts = dict.fromkeys(terms, 0)
    samples, n = [], 0
    for n, line in enumerate(lines, 1):
        match = [term for term in terms if term.casefold() in line.casefold()]
        for term in match:
            counts[term] += 1
        if match and len(samples) < limit:
            samples.append([n, match, line.rstrip()[:180]])
    return dict(lines=n, counts=counts, examples=samples)


def excerpt(lines, first=1, last=32):
    require(1 <= first <= last and last - first < 500, "每次读取 1 至 500 行")
    selected = []
    for i, line in enumerate(lines, 1):
        if first <= i <= last:
            selected.append(line.rstrip("\r\n"))
    require(selected, "行号越界或文件为空")
    value = "\n".join(selected)
    require(len(value.encode()) <= 96000, "请缩小行段或先统计")
    return value


def view(project, scope, name, *, force=False, **options):
    """scope 对应一次接续的席位。仅省略该席位已读的同一视图。核验和外发另做全量哈希。"""
    project = project.resolve()
    path = project / relative(name)
    folder = safe_dir(store(project) / "views" / identifier(scope))
    # 新统计口径重新提供表格摘要，避免沿用早期精度不足的输出。
    key = digest(encode([name, options, "integer-time-v2"] if "field" in options else [name,options]))
    target = folder / (key + ".json")
    with locked(folder):
        info = signature(regular(path))
        old = load(target) if os.path.lexists(target) else {}
        same = info == old.get("signature")
        rec = dict(path=name, view=options)
        if not same or force or RECHECK_CONTENT:
            result, current = _read_view(project,name,folder,info,options,force or RECHECK_CONTENT)
            require(info == signature(regular(path)), "索引生成期间文件已变")
            same = current == old.get("sha256")
            old["signature"] = info
            if not same or force:
                previous = old.get("sha256")
                rec.update(content=result, previous=previous)
                old.update(sha256=current, bytes=len(encode(result)), path=name)
        hit = same and not force
        rec.update(sha256=old["sha256"], unchanged=hit)
        old["reads"] = old.get("reads", 0) + 1
        old["hits"] = old.get("hits", 0) + int(hit)
        old["omitted"] = old.get("omitted", 0) + (old["bytes"] if hit else 0)
        old["reference_bytes"] = old.get("reference_bytes", 0) + (len(encode(rec)) if hit else 0)
        atomic(target, encode(old))
        return rec


def stats(project):
    totals = Counter(dict(reads=0, hits=0, omitted=0, reference_bytes=0))
    base = existing(project)
    if base is None:
        return dict(totals)
    for path in (base / "views").glob("*/*.json"):
        item = load(path)
        totals.update({k: item[k] for k in totals})
    return dict(totals)


FIELDS = {"hypothesis", "criteria", "evidence", "failures", "open", "resume", "scope",
          "invalidate", "running"}


def checkpoint(project, task, record):
    """假设、判据、范围和原件绑定到历史链。无反例或无运行任务需显式给空列表。"""
    require(record.keys() == FIELDS, "检查点字段须齐全")
    for key in FIELDS - {"evidence", "failures", "open", "running"}:
        require(nonempty(record[key]), key)
    for key in ("evidence", "failures", "open", "running"):
        require(isinstance(record[key], list) and all(nonempty(s) for s in record[key]), key)
    require(record["evidence"], "缺少原件")
    sources = {name: sha_file(project, name) for name in record["evidence"]}
    folder = store(project) / "memory" / identifier(task)
    with locked(folder):
        journal = Journal(folder)
        data = dict(record, hashes=sources)
        if not journal.events or journal.events[-1]["sha256"] != digest(encode(data)):
            journal.add("checkpoint", area="local", data=data)
        return journal.head


def recall(project, words=(), task=None, *, history=False, limit=5):
    memory = store(project) / "memory"
    dirs = [memory / identifier(task)] if task else sorted(memory.glob("*"))
    matches = []
    for folder in dirs:
        if not folder.is_dir():
            continue
        journal = Journal(folder)
        for event in (journal.events if history else journal.events[-1:]):
            record = journal.body(event)
            if all(w.casefold() in str(record).casefold() for w in words):
                matches.append((event["at"], folder.name, digest(encode(event)), record))
    rows = []
    for _, name, head, record in sorted(matches, reverse=True)[:limit]:
        stale = []
        for ref, expected in record["hashes"].items():
            try:
                if sha_file(project, ref) != expected:
                    stale.append(ref)
            except (OSError, ValueError):
                stale.append(ref)
        rows.append(dict(task=name, checkpoint=head, stale=stale, record=record,
                         status="stale" if stale else "verify_scope_and_invalidation"))
    return dict(matches=len(matches), items=rows)
