"""Private evidence reconstruction, never an execution grant."""

from collections import Counter, defaultdict
from fractions import Fraction
import json
from sources import digest, check
from model import stamp
from engineering_sources import VIEWS, ingest
from engineering_graph import compose, YES, NO, UNK


def index(b):
    data = {
        k: digest([v["record"], v["current"], v.get("variants", [])])
        for k, v in b["observations"].items()
    }
    data.update(
        {
            k: digest(
                [
                    v,
                    b["routes"][k],
                    b["reliability"][k],
                    b["economics"].get(k),
                    b["business"].get(k),
                ]
            )
            for k, v in b["capabilities"].items()
        }
    )
    data["@scope"] = b["scope"]
    data["@coverage"] = digest(b["coverage"])
    return data, b["reverse"]


def impact(old, new, delta):
    keys = set(sum(delta.values(), []))
    todo = list(keys)
    while todo:
        k = todo.pop()
        for history in (old, new):
            for v in history.get("engineering_edges", {}).get(k, []):
                if v not in keys:
                    keys.add(v)
                    todo.append(v)
    return sorted(keys)


def ratio(a, n):
    return str(Fraction(a, n)) if n else None


def analyse(c, r, f, xs, b, gap):
    runs = defaultdict(dict)
    effects = defaultdict(list)
    restores = defaultdict(list)
    for i, x in xs.items():
        if x["kind"] == "run":
            runs[x["capability"]][i] = x
        if x["kind"] == "receipt":
            target = xs.get(x["run"], {})
            if target.get("kind") != "run" or stamp(x["at"]) < stamp(target["at"]):
                gap(i, "orphan or earlier receipt")
                continue
            effects[x["run"]].append(i)
        if x["kind"] == "recovery":
            restores[x["capability"]].append(i)
        if x["kind"] == "test":
            b["cases"][i] = dict(
                capability=x["capability"],
                passed=type(x["observed"]) == type(x["expected"])
                and x["observed"] == x["expected"],
            )
    allocated = set()
    for key, cap in f["capabilities"].items():
        events = runs[key]
        counts = Counter()
        dur = []
        for i, x in events.items():
            refs = effects[i]
            proof = [z for z in refs if xs[z]["state"] == "confirmed"]
            state = (
                "failed"
                if x["state"] == "failed"
                else "unconfirmed"
                if x["state"] == "finished"
                else "unknown"
            )
            if proof:
                state = (
                    "conflict"
                    if x["state"] == "failed"
                    or any(xs[z]["state"] == "rejected" for z in refs)
                    else "confirmed"
                )
            if len(proof) > 1:
                counts["duplicate_receipts"] += len(proof) - 1
            counts[state] += 1
            if "duration" in x:
                dur.append(x["duration"])
            b["outcomes"][i] = dict(state=state, receipts=refs)
            b["reverse"].setdefault(i, []).append(key)
            for z in refs:
                b["reverse"].setdefault(z, []).append(i)
        n = len(events)
        ok = counts["confirmed"]
        b["reliability"][key] = dict(
            attempts=n,
            confirmed=ok,
            failed=counts["failed"],
            unconfirmed=counts["unconfirmed"],
            unknown=counts["unknown"],
            conflict=counts["conflict"],
            duplicates=counts["duplicate_receipts"],
            effect_rate=ratio(ok, n),
            latency_ms_max=max(dur, default=None),
        )
        if n > ok:
            gap(key, "incomplete effect evidence")
        rc = [i for i in restores[key] if xs[i]["action"] == "restore"]
        rc.sort(key=lambda i: stamp(xs[i]["at"]))
        latest = {
            xs[i]["state"] for i in rc if stamp(xs[i]["at"]) == stamp(xs[rc[-1]]["at"])
        }
        resources = cap.get("resources", {})
        limits = []
        for i, rate in resources.items():
            check(type(rate) is int and rate > 0, "positive resource demand")
            b["reverse"].setdefault(i, []).append(key)
            if i in b["capacity"]:
                limits.append(
                    (
                        b["capacity"][i]["period"],
                        max(0, b["capacity"][i]["remaining"]) // rate,
                    )
                )
        vec = b["capabilities"][key]
        vec.update(
            execution=YES if n else UNK,
            effect=YES if ok == n and n else "partial" if ok else UNK,
            recovery=YES
            if latest == {"validated"}
            else NO
            if latest == {"failed"}
            else UNK,
            additional_units=min(v for p, v in limits)
            if len(limits) == len(resources) and len({p for p, v in limits}) == 1
            else None,
        )
        for i in rc:
            b["reverse"].setdefault(i, []).append(key)
        pool = cap.get("costs", [])
        money = r.get("finance", {})
        amounts = money.get("observations", {})
        if pool:
            check(
                len(pool) == len(set(pool)) and not allocated.intersection(pool),
                "duplicate cost references",
            )
            allocated.update(pool)
            if all(i in money.get("allocations", {}) for i in pool):
                totals = Counter()
                for i in pool:
                    x = amounts[i]["record"]
                    totals[x["currency"]] += x["minor"]
                b["economics"][key] = {
                    cc: dict(
                        minor=v,
                        per_attempt=ratio(v, n),
                        per_confirmed=ratio(v, ok),
                        basis=pool,
                    )
                    for cc, v in totals.items()
                }
            else:
                gap(key, "financial allocation unavailable")
        if "process" in cap:
            idx = defaultdict(set)
            for i, z in r.get("operations", {}).get("events", {}).items():
                e = z["event"]
                if e["process"] == cap["process"]:
                    idx[e["case"]].add((e["activity"], e["grade"]))
            observed = {i for i, v in idx.items() if (cap["effect"], "effect") in v}
            technical = {i for i in events if b["outcomes"][i]["state"] == "confirmed"}
            b["business"][key] = dict(
                operational_cases=len(idx),
                effect_cases=len(observed),
                unjoined=sorted(set(idx) ^ events.keys()),
                disagree=sorted(observed ^ technical),
            )
            if observed != technical or idx.keys() != events.keys():
                gap(key, "operation evidence differs")
        if "public" in cap:
            record = r.get("presence", {}).get("observations", {}).get(cap["public"])
            b["business"].setdefault(key, {})["public"] = dict(
                reference=cap["public"],
                current=bool(record and record.get("current")),
                technical_effect=vec["effect"],
            )
            if not record or not record.get("current") or vec["effect"] != YES:
                gap(key, "public assertion requires review")


def project(c, r, f, xs, b, gap):
    roots = {x["id"]: x for x in c["roots"]}
    for op, rule in f.get("outputs", {}).items():
        owner = rule["recipient"]
        prop = rule["property"]
        ids = rule["ids"]
        check(
            owner
            == {
                "A6.search-proof": "application-developer",
                "H2.search-health": "marketing-engineer",
            }[op]
            and len(ids) == len(set(ids)),
            "route",
        )
        if not ids or not all(i in xs for i in ids):
            gap(op, "input unavailable")
            continue
        proof = [w for i in ids for w in b["observations"][i]["proof"]]
        if any(
            owner not in roots[w["source"].split("/")[0]]["for"]
            or "observation"
            not in roots[w["source"].split("/")[0]]["allow"].get(prop, [])
            for w in proof
        ):
            gap(op, "withheld by audience")
            continue
        data = dict(subject=c["venture"] + "/" + f["subject"])
        if op.startswith("A6"):
            check(
                all(
                    xs[i]["kind"] == "test"
                    and type(xs[i]["expected"]) == type(xs[i]["observed"])
                    for i in ids
                ),
                "test binding",
            )
            data.update(
                claim=rule["claim"],
                cases=[
                    dict(
                        id=i,
                        input=xs[i]["capability"],
                        observed=xs[i]["observed"],
                        expected=xs[i]["expected"],
                        source=i,
                        conditions=f["environment"],
                    )
                    for i in ids
                ],
            )
        else:
            (key,) = ids
            x = xs[key]
            check(
                x["kind"] == "page" and rule["approved_response"] == digest(x),
                "response approval",
            )
            data.update(
                url=x["url"],
                status=x["status"],
                html=x["html"],
                robots_allowed=x.get("robots"),
                sitemap_present=x.get("sitemap"),
            )
        rec = dict(
            venture=c["venture"],
            subject=f["subject"],
            property=prop,
            value=json.dumps(data, sort_keys=True, separators=(",", ":")),
            kind="observation",
            unit=None,
            authority=None,
            valid_from=None,
            valid_until=None,
            active=True,
            occurrence=digest([c["venture"], op, prop]),
            audience=[owner],
        )
        k = digest(rec)
        r["claims"][k] = dict(**rec, evidence=proof)
        b["products"][op] = dict(ref=k, recipient=owner, property=prop)


def contribute(c, r, units):
    f = c["engineering"]
    b = {v: [] for v in VIEWS.values()}
    b.update(
        {
            v: {}
            for v in "coverage observations capacity compatibility routes availability capabilities outcomes cases reliability economics business products".split()
        }
    )
    b.update(
        sources=f["sources"],
        scope=digest(f),
        constraints=[],
        drift=[],
        gaps=[],
        unresolved=[],
    )

    def gap(key, reason):
        b["gaps"].append(dict(source=key, reason=reason, owner="technical-owner"))

    xs = ingest(c, r, units, b, gap)
    compose(f, xs, b, gap)
    analyse(c, r, f, xs, b, gap)
    project(c, r, f, xs, b, gap)
    r["engineering"] = b
    for g in b["gaps"]:
        r["gaps"].append([g["source"], g["reason"]])
