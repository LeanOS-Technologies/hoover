"""Least fixed point of alternative implementations with explicit trust, contracts and version checks."""

from collections import defaultdict
from sources import check
from model import stamp

YES = "supported"
NO = "contradicted"
UNK = "unknown"


def conjunction(values):
    return (
        NO if NO in values else YES if values and all(v == YES for v in values) else UNK
    )


def alternatives(values):
    return (
        YES if YES in values else NO if values and all(v == NO for v in values) else UNK
    )


def compose(f, xs, b, gap):
    parents = defaultdict(set)
    states = {}
    deploy = defaultdict(list)
    authority = defaultdict(set)

    def state(key):
        return states.get(key, UNK)

    def require(ref, target):
        parents[target].add(ref)
        if target not in xs:
            b["unresolved"].append(dict(source=ref, target=target))

    for i, x in xs.items():
        k = x["kind"]
        v = x["state"]
        states[i] = (
            YES
            if v
            in (
                "active",
                "enabled",
                "observed",
                "installed",
                "granted",
                "running",
                "built",
            )
            else NO
            if v in ("disabled", "denied", "failed", "retired", "revoked")
            else UNK
        )
        if k == "permission" and v != "granted" and states[i] != NO:
            states[i] = UNK
        if k == "right" and v != "active" and states[i] != NO:
            states[i] = UNK
        if k == "deployment" and v not in ("active", "running") and states[i] != NO:
            states[i] = UNK
        if k == "service" and v == "observed":
            states[i] = UNK
        for name in (
            "project",
            "component",
            "build",
            "source",
            "target",
            "dataset",
            "run",
        ):
            if name in x:
                require(i, x[name])
        if k == "deployment":
            deploy[(x["component"], x["slot"])].append(i)
        if k == "authority":
            authority[(x["property"], x["purpose"])].add(x["dataset"])
    for (p, purpose), ids in authority.items():
        if len(ids) > 1:
            gap(p, "conflicting masters for " + purpose)
    # Mandatory edges only. A declared package or informational data link cannot grant availability.
    required = defaultdict(set)
    for i in b["dependencies"]:
        e = xs[i]
        if e.get("relation") == "requires" and e["source"] in xs:
            required[e["source"]].add(e["target"])
            parents[i].add(e["source"])
    base = dict(states)
    for node in required:
        states[node] = UNK
    queue = list(required)
    queued = set(queue)
    dependents = defaultdict(set)
    for node, targets in required.items():
        for t in targets:
            dependents[t].add(node)
    while queue:
        node = queue.pop()
        queued.remove(node)
        status = conjunction([base[node]] + [state(t) for t in required[node]])
        if state(node) != status:
            states[node] = status
            for y in dependents[node] - queued:
                queue.append(y)
                queued.add(y)
    for i in b["builds"]:
        x = xs[i]
        a = xs.get(x["component"], {})
        states[i] = conjunction(
            [
                state(i),
                state(x["component"]),
                UNK
                if a.get("kind") != "component"
                or not a.get("revision")
                or not x.get("artifact")
                else YES
                if a["revision"] == x["revision"]
                else NO,
            ]
        )
    for (component, slot), ids in deploy.items():
        last = max(stamp(xs[i]["at"]) for i in ids)
        latest = [i for i in ids if stamp(xs[i]["at"]) == last]
        for i in ids:
            x = xs[i]
            build = xs.get(x["build"], {})
            v = state(i)
            match = (
                build.get("kind") == "build"
                and build.get("component") == component
                and build.get("revision") == x.get("revision")
            )
            states[i] = (
                NO
                if i not in latest
                else UNK
                if len(latest) > 1 or not build
                else conjunction([v, state(x["build"]), YES if match else NO])
            )
            if states[i] != YES:
                b["drift"].append(
                    dict(deployment=i, current=i in latest, status=states[i])
                )
    for i in b["integrations"]:
        x = xs[i]
        a = xs.get(x["source"], {})
        z = xs.get(x["target"], {})
        fields = ["schema", "meaning", "unit", "identity"]
        missing = [k for k in fields if k not in a or k not in z]
        wrong = [k for k in fields if k not in missing and a[k] != z[k]]
        states[i] = conjunction(
            [
                state(i),
                state(x["source"]),
                state(x["target"]),
                NO if wrong else UNK if missing else YES,
            ]
        )
        b["compatibility"][i] = dict(missing=missing, mismatch=wrong, state=states[i])
        if states[i] != YES:
            gap(i, "interface review")
    for key in b["dependencies"] + b["lineage"]:
        x = xs[key]
        require(x["source"], x["target"]) if x["kind"] == "dependency" else require(
            x["target"], x["source"]
        )
    for key in b["resources"]:
        x = xs[key]
        if not all(k in x for k in ("limit", "unit", "period", "demand")):
            gap(key, "missing capacity basis")
            continue
        left = x["limit"] - x["demand"]
        b["capacity"][key] = dict(remaining=left, period=x["period"], unit=x["unit"])
        if left < 0:
            b["constraints"].append(dict(resource=key, shortfall=-left))
    caps = f["capabilities"]
    check(
        len(caps) <= 500 and not set(caps) & b["observations"].keys(),
        "technical namespace",
    )
    for key, cap in caps.items():
        check(
            len({v["id"] for v in cap["routes"]}) == len(cap["routes"]),
            "duplicate route",
        )
        check(cap["routes"] and len(cap["routes"]) <= 50, "empty or oversized routes")
        for route in cap["routes"]:
            check(
                route["requires"] and type(route["requires"]) is list,
                "missing dependency list",
            )
            for item in route["requires"]:
                parents[item].add(key)
                if item not in caps and item not in xs:
                    gap(item, "missing prerequisite for " + key)
            for item in route.get("optional", []):
                parents[item].add(key)
    for _ in range(len(caps) + 1):
        changed = False
        for key, cap in sorted(caps.items()):
            rs = []
            for path in cap["routes"]:
                requirements = {i: state(i) for i in path["requires"]}
                result = conjunction(list(requirements.values()))
                rs.append(
                    dict(
                        id=path["id"],
                        status=result,
                        requirements=requirements,
                        optional={i: state(i) for i in path.get("optional", [])},
                    )
                )
            v = alternatives([r["status"] for r in rs])
            changed |= v != state(key)
            states[key] = v
            b["routes"][key] = rs
        if not changed:
            break
    for key, cap in caps.items():
        b["availability"][key] = state(key)
        if state(key) != YES:
            gap(key, "route " + state(key))
        for dim, refs in cap.get("evidence", {}).items():
            for item in refs:
                parents[item].add(key)
        b["capabilities"][key] = {
            dim: alternatives([state(i) for i in cap.get("evidence", {}).get(dim, [])])
            for dim in ("specification", "implementation", "deployment", "authority")
        }
        b["capabilities"][key]["route"] = state(key)
    for i in b["unresolved"]:
        gap(i["source"], "unresolved " + i["target"])
    b["candidates"] = {}
    for i, x in xs.items():
        if x["kind"] in (
            "interface",
            "workflow",
            "automation",
            "agent",
            "service",
            "component",
        ):
            b["candidates"][i] = dict(
                kind=x["kind"],
                evidence=state(i),
                review="bind input, output, intended effect and operating route",
            )
    b["reverse"] = {k: sorted(v) for k, v in parents.items()}
