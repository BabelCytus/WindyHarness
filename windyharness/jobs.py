"""跨任务复用登记。只有输入、方法、版本与独立复核职责均相同才复用。"""
from .context import sha_file
from .store import Journal, digest, encode, identifier, locked, nonempty, require, store


def fingerprint(project, names):
    require(isinstance(names, list) and names and len(names) == len(set(names)), "需唯一的非空文件清单")
    return {n: sha_file(project, n) for n in sorted(names)}


def claim(project, owner, spec):
    require(set(spec) == {"goal", "method", "revision", "role", "inputs"}
            and nonempty(spec["goal"]) and nonempty(spec["method"]), "实验需目标、方法、版本、角色与输入")
    identity = dict(spec, inputs=fingerprint(project, spec["inputs"]),
                    revision=identifier(spec["revision"]), role=identifier(spec["role"]))
    key = digest(encode(identity))
    folder = store(project) / "experiments" / key
    with locked(folder):
        log = Journal(folder)
        if not log.events:
            log.add("claimed", area="local", data=identity, owner=identifier(owner))
            return dict(key=key, state="claimed", owner=owner)
        state = inspect(project, log)
        return dict(key=key, **state)


def inspect(project, log):
    first = log.events[0]
    result = dict(owner=first["owner"], state="already_claimed")
    if len(log.events) > 1:
        event = log.events[-1]
        outputs = log.body(event)["outputs"]
        result.update(state=event["kind"], outputs=outputs)
        try:
            if fingerprint(project, list(outputs)) != outputs:
                result["state"] = "stale"
        except (OSError, ValueError):
            result["state"] = "stale"
    return result


def finish(project, key, owner, paths, failed=False):
    folder = store(project) / "experiments" / identifier(key)
    require(folder.is_dir(), "无对应实验")
    with locked(folder):
        log = Journal(folder)
        require(len(log.events) == 1 and log.events[0]["owner"] == owner, "非原负责人或已经登记")
        inputs = log.body(log.events[0])["inputs"]
        require(fingerprint(project, list(inputs)) == inputs, "实验输入变化，须另建版本")
        outputs = fingerprint(project, paths)
        require(not outputs.keys() & inputs.keys(), "输入不能代替输出")
        log.add("failed" if failed else "recorded", area="local", data=dict(outputs=outputs))
        return inspect(project, log)
