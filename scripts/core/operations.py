"""Deterministic operational reconstruction on Hoover's admitted evidence."""

import json
from collections import Counter, defaultdict
from datetime import timezone
from graphlib import CycleError, TopologicalSorter
from statistics import median

from model import stamp
from op_sources import ROUTES, rows
from sources import check, digest

LEVELS = {
    "plan",
    "report",
    "attempt",
    "transition",
    "effect",
    "configuration",
    "snapshot",
    "failure",
    "reversal",
}


def time(v):
    t = stamp(v)
    return t.astimezone(timezone.utc).isoformat(timespec="microseconds")


def token(v):
    check(
        isinstance(v, (str, int))
        and not isinstance(v, bool)
        and str(v).strip()
        and len(str(v)) <= 500,
        "missing identifier",
    )
    return str(v)


def resolve(alias, k):
    path = set()
    while k in alias:
        check(k not in path and len(alias[k]) == 1, "ambiguous object")
        path.add(k)
        k = token(alias[k][0])
    return k


def norm(x, rule, c, asof):
    mapping = rule.get("columns", {})

    def field(k):
        return x.get(mapping.get(k, k))

    src = token(field("id"))
    flow = rule["process"]
    case = resolve(c.get("identities", {}), token(field("case")))
    code = token(field("activity"))
    if rule.get("by_state"):
        code += ":" + token(field("after"))
    name, grade = rule["codes"][code]
    check(grade in LEVELS and grade in rule["grades"], "unsupported evidence grade")
    if rule.get("coverage") == "snapshot":
        check(
            grade in ("snapshot", "plan", "report", "configuration"),
            "snapshot cannot establish execution",
        )
    if rule.get("provider") in ("gcal", "outlook"):
        check(grade == "plan", "calendar is a plan")
    if rule.get("provider") in ("n8n", "make", "zapier"):
        check(grade != "effect", "execution status cannot prove delivery")
    at = time(field("at"))
    obs = time(field("observed_at") or rule.get("observed_at") or c["as_of"])
    check(at <= asof and obs <= asof and at <= obs, "future or inconsistent clock")
    objects = [dict(role="case", id=case)]
    for role, col in rule.get("objects", {}).items():
        if x.get(col) not in ("", None):
            objects.append(
                dict(role=role, id=resolve(c.get("identities", {}), token(x[col])))
            )
    detail = {
        k: token(field(k))
        for k in [
            "actor",
            "before",
            "after",
            "run",
            "result",
            "owner",
            "category",
            "decision",
            "predecessor",
            "mode",
        ]
        if field(k) not in ("", None)
    }
    for k in ["due", "expires"]:
        if field(k):
            detail[k] = time(field(k))
    return dict(
        source_id=src,
        process=flow,
        case=case,
        activity=name,
        grade=grade,
        at=at,
        observed_at=obs,
        objects=objects,
        **detail,
    )


def extract(c, cov, units, claims):
    cfg = c["operations"]
    asof = time(c["as_of"])
    roots = {x["id"]: x for x in c["roots"]}
    bank = {}
    blocked = set()
    gaps = []
    inventory = []
    duplicates = 0
    joins = {}
    # Each crosswalk is nominated by the host. Never join across accounts on raw display names.
    for j in cfg.get("joins", []):
        idx = defaultdict(dict)
        loc = j["source"]
        root = roots[loc.split("/")[0]]
        check(
            not root.get("reader") and root.get("operational") and j["id"] not in joins,
            "crosswalk authority",
        )
        for anchor, row in units.get(loc, {}).items():
            if row.get(j["key"]) in ("", None) or row.get(j["case"]) in ("", None):
                continue
            alias = token(row[j["key"]])
            canonical = token(row[j["case"]])
            idx[alias][canonical] = dict(
                source=loc, at=anchor, digest=cov[loc]["digest"], mapping=digest(j)
            )
        joins[j["id"]] = idx

    def gap(reason, source, at=None):
        gaps.append(dict(reason=reason, source=source, at=at))

    def add(e, w, key):
        nonlocal duplicates
        if key in blocked:
            return
        if key in bank:
            old = bank[key]
            if old["event"] != e:
                blocked.add(key)
                gap("identity collision", key)
                bank.pop(key)
                return
            duplicates += 1
            old["proof"].append(w)
        else:
            bank[key] = dict(event=e, proof=[w])

    for spec in cfg["sources"]:
        loc = spec["source"]
        root = roots[loc.split("/")[0]]
        check(
            not root.get("reader") and spec["process"] in cfg["processes"],
            "use reviewed reader mapping",
        )
        check(
            spec["route"] in ROUTES
            and spec["coverage"]
            in (
                "snapshot",
                "partial",
                "history",
                "execution",
                "effect",
                "configuration",
                "continuous",
            ),
            "source binding",
        )
        check(
            set(spec["grades"]) <= set(root.get("operational", [])),
            "ungranted evidence grade",
        )
        account = token(spec["scope"])
        provider = spec.get("provider", "table")
        evidence = units.get(loc, {})
        record = dict(
            source=loc,
            provider=provider,
            scope=account,
            route=spec["route"],
            coverage=spec["coverage"],
            rows=len(evidence),
            accepted=0,
            excluded=0,
        )
        inventory.append(record)
        if not evidence:
            gap("unavailable or empty source", loc)
        if spec["coverage"] in ("partial", "snapshot"):
            gap("limited historical coverage", loc)
        for anchor, x in evidence.items():
            try:
                if spec.get("envelope"):
                    check(
                        x["binding"] == [provider, account, spec["route"]],
                        "foreign binding",
                    )
                    if x.get("complete") is not True:
                        gap("partial page", loc, anchor)
                    x = x["page"]
                values = rows(provider, x, spec) if provider != "table" else [("", x)]
                for sub, row in values:
                    try:
                        if any(
                            row.get(k) != v for k, v in spec.get("where", {}).items()
                        ):
                            continue
                        join = None
                        material = row
                        if "join" in spec:
                            link = spec["join"]
                            field = spec.get("columns", {}).get("case", "case")
                            if row.get(link["field"]) not in ("", None):
                                candidates = joins[link["id"]].get(
                                    token(row[link["field"]]), {}
                                )
                                if len(candidates) != 1:
                                    gap(
                                        "unmatched or ambiguous crosswalk",
                                        loc,
                                        [anchor, sub],
                                    )
                                    record["excluded"] += 1
                                    continue
                                target, join = next(iter(candidates.items()))
                                if (
                                    row.get(field) not in (None, "")
                                    and token(row[field]) != target
                                ):
                                    gap(
                                        "crosswalk contradicts case", loc, [anchor, sub]
                                    )
                                    record["excluded"] += 1
                                    continue
                                material = dict(row)
                                material[field] = target
                        e = norm(material, spec, c, asof)
                        key = digest(
                            [
                                c["venture"],
                                provider,
                                account,
                                spec.get("stream", spec["process"]),
                                e["source_id"],
                            ]
                        )
                        w = dict(
                            source=loc,
                            at=anchor,
                            sub=sub,
                            digest=cov[loc]["digest"],
                            mapping=digest(spec),
                            row=digest(row),
                        )
                        if join:
                            w["join"] = join
                        add(e, w, key)
                        record["accepted"] += 1
                    except (
                        TypeError,
                        ValueError,
                        KeyError,
                        AttributeError,
                        OverflowError,
                    ):
                        record["excluded"] += 1
                        gap("unmapped activity, clock or identity", loc, [anchor, sub])
            except (TypeError, ValueError, KeyError, AttributeError, IndexError):
                record["excluded"] += 1
                gap("invalid source page", loc, anchor)
    for rule in cfg.get("reports", []):
        check(rule["process"] in cfg["processes"], "process binding")
        found = 0
        for ref, x in claims.items():
            if (
                not x["active"]
                or not x.get("resolved")
                or x["property"] != rule["property"]
            ):
                continue
            if x.get("disposition") not in rule["statuses"]:
                continue
            w = x["evidence"][0]
            if w.get("reader") != rule["family"]:
                continue
            when = rule.get("times", {}).get(w["record"])
            if not when:
                gap("report time unknown", ref)
                continue
            at = time(when)
            if at > asof:
                gap("later report", ref)
                continue
            obj = x["resolved"]
            flow = rule["process"]
            add(
                dict(
                    case=obj,
                    source_id=x["occurrence"],
                    process=flow,
                    activity=rule["activity"],
                    grade="report",
                    at=at,
                    observed_at=asof,
                    objects=[dict(role="case", id=obj)],
                    claim=ref,
                ),
                dict(source=w["source"], digest=w["digest"], at=w["at"], claim=ref),
                digest([c["venture"], flow, x["occurrence"]]),
            )
            found += 1
        if not found:
            gap("unresolved reader input", rule["property"])
    check(len(bank) <= cfg.get("event_limit", 50000), "event bound")
    return bank, inventory, gaps, duplicates


def analyse(c, report, units):
    cfg = c["operations"]
    now = time(c["as_of"])
    bank, inventory, gaps, dups = extract(
        c, report["coverage"], units, report["claims"]
    )
    grouped = defaultdict(list)
    obj = defaultdict(list)
    flows = defaultdict(list)
    for key, box in sorted(bank.items()):
        e = box["event"]
        grouped[e["process"], e["case"]].append(key)
        for o in e["objects"]:
            obj[o["id"]].append([key, o["role"]])
    cases = {}
    openwork = []
    exceptions = []
    handoffs = []
    dependencies = []
    rules = []
    automations = []
    metrics = {}
    patterns = {}
    violations = []
    changes = []
    responsibility = defaultdict(Counter)
    decision = defaultdict(Counter)
    ev = lambda k: bank[k]["event"]

    def flag(cid, kind, refs):
        exceptions.append(dict(instance=cid, reason=kind, events=refs))

    for (flow, subject), refs in sorted(grouped.items()):
        spec = cfg["processes"][flow]
        cid = digest([c["venture"], flow, subject])
        refs.sort(key=lambda k: (ev(k)["at"], k))
        slots = defaultdict(list)
        byid = defaultdict(list)
        active = []
        state = None
        prior = None
        for k in refs:
            e = ev(k)
            byid[e["source_id"]].append(k)
            slots[e["at"]].append(k)
        parallel = []
        issues = set()
        graph = {}
        outcome = None
        attempts = []
        runs = defaultdict(list)
        for ts, keys in slots.items():
            observed = [
                k
                for k in keys
                if ev(k)["grade"]
                in ("effect", "transition", "reversal", "failure", "attempt")
            ]
            if len(observed) > 1:
                parallel.append(observed)
            writes = [k for k in observed if ev(k).get("after")]
            if len(observed) > 1 and any(
                ev(z)["grade"] == "reversal" for z in observed
            ):
                issues.add("unordered reversal")
            if len(writes) > 1:
                issues.add("simultaneous writes")
            for k in keys:
                e = ev(k)
                a = e["activity"]
                g = e["grade"]
                if g in ("plan", "report", "configuration", "snapshot"):
                    continue
                if e.get("actor"):
                    responsibility[flow, a][e["actor"]] += 1
                if e.get("decision"):
                    decision[flow, a, e.get("category", "unknown")][e["decision"]] += 1
                if e.get("run"):
                    runs[e["run"]].append(k)
                if e.get("predecessor"):
                    matches = byid[e["predecessor"]]
                    if len(matches) != 1:
                        issues.add("unresolved dependency")
                    else:
                        pred = matches[0]
                        graph.setdefault(k, []).append(pred)
                        if ev(pred)["at"] > ts or ev(pred)["grade"] not in (
                            "effect",
                            "transition",
                            "attempt",
                            "failure",
                        ):
                            issues.add("invalid predecessor")
                        else:
                            dependencies.append(
                                dict(
                                    instance=cid,
                                    before=pred,
                                    after=k,
                                    basis="explicit-reference",
                                    predecessor_grade=ev(pred)["grade"],
                                    elapsed_seconds=(
                                        stamp(ts) - stamp(ev(pred)["at"])
                                    ).total_seconds(),
                                )
                            )
                if g == "attempt":
                    attempts.append(k)
                if g == "failure":
                    flag(cid, "failed attempt", [k])
                if g == "reversal" or a in spec.get("reopens", []):
                    outcome = None
                    flag(cid, "reopened or reversed", [k])
                if (
                    e.get("after")
                    and len(writes) == 1
                    and g in ("effect", "transition", "reversal")
                ):
                    if state and e.get("before") and state != e["before"]:
                        issues.add("discontinuous state")
                    changes.append(
                        dict(
                            instance=cid,
                            ref=k,
                            before=e.get("before"),
                            after=e["after"],
                        )
                    )
                    state = e["after"]
                if g == "effect" and a in spec.get("ends", []):
                    if outcome:
                        issues.add("multiple terminal effects")
                    outcome = k
                if g in ("effect", "transition"):
                    if (
                        prior
                        and ev(prior).get("actor")
                        and e.get("actor")
                        and ev(prior)["actor"] != e["actor"]
                        and len(observed) == 1
                        and ev(prior)["at"] < ts
                    ):
                        handoffs.append(
                            dict(
                                instance=cid,
                                events=[prior, k],
                                basis="actor change only",
                            )
                        )
                    prior = k if len(observed) == 1 else None
                    active.append(k)
        try:
            list(TopologicalSorter(graph).static_order())
        except CycleError:
            issues.add("dependency cycle")
        unresolved_runs = []
        for run, keys in runs.items():
            delivered = any(
                ev(k)["grade"] == "effect" and ev(k)["activity"] in spec.get("ends", [])
                for k in keys
            )
            attempted = any(ev(k)["grade"] == "attempt" for k in keys)
            automations.append(
                dict(
                    instance=cid,
                    run=run,
                    attempt=attempted,
                    effect=delivered,
                    events=keys,
                )
            )
            if attempted and not delivered:
                unresolved_runs.append(run)
                flag(cid, "effect unverified", keys)
        for k in active:
            for rule in spec.get("requires", []):
                if ev(k)["activity"] != rule["then"]:
                    continue
                support = [
                    q
                    for q in active
                    if ev(q)["activity"] == rule["prior"]
                    and ev(q)["at"] < ev(k)["at"]
                    and ev(q)["grade"] in rule.get("grades", ["effect", "transition"])
                ]
                if not support:
                    violations.append(
                        dict(
                            instance=cid,
                            trigger=k,
                            missing=rule["prior"],
                            status="prior step unobserved",
                            owner=spec["owner"],
                        )
                    )
        for x in sorted(issues):
            flag(cid, x, refs)
        starts = [k for k in active if ev(k)["activity"] in spec["starts"]]
        end = outcome if not issues else None
        plans = [k for k in refs if ev(k)["grade"] == "plan"]
        due = ev(plans[-1]).get("due") if plans else None
        elapsed = None
        if starts and end and ev(starts[0])["at"] < ev(end)["at"]:
            elapsed = (
                stamp(ev(end)["at"]) - stamp(ev(starts[0])["at"])
            ).total_seconds()
        bands = [
            sorted(
                ev(k)["activity"]
                for k in keys
                if ev(k)["grade"] in ("transition", "effect")
            )
            for keys in slots.values()
        ]
        trace = [b for b in bands if b]
        status = (
            "conflict"
            if issues
            else "verified"
            if end
            else "reconcile"
            if attempts
            else "open"
            if starts
            else "unconfirmed"
        )
        if (
            attempts
            and end
            and (unresolved_runs or any(ev(k)["at"] >= ev(end)["at"] for k in attempts))
        ):
            end = None
            flag(cid, "attempt not covered by earlier effect", attempts)
            elapsed = None
            status = "reconcile"
        if not end and any(
            ev(k)["grade"] in ("transition", "effect", "reversal", "attempt", "failure")
            for k in refs
        ):
            owner = spec["owner"]
            reason = spec.get("next", "verify current state and completion evidence")
            if status == "conflict":
                reason = "resolve conflicting events"
            if status == "reconcile":
                reason = "check effect before retry"
            openwork.append(
                dict(
                    instance=cid,
                    process=flow,
                    subject=subject,
                    status=status,
                    owner=owner,
                    due=due,
                    overdue=bool(due and due < now),
                    resume=reason,
                    events=refs,
                    execution=False,
                )
            )
        cases[cid] = dict(
            process=flow,
            subject=subject,
            events=refs,
            trace=trace,
            state=None if issues else state,
            parallel_or_unknown=parallel,
            status=status,
            end=end,
            start=starts[0] if starts else None,
            cycle_seconds=elapsed,
            due=due,
        )
        flows[flow].append(cid)
    for flow, spec in cfg["processes"].items():
        ids = flows[flow]
        group = [cases[i] for i in ids]
        variants = defaultdict(list)
        adjacent = Counter()
        before = Counter()
        counts = Counter()
        delays = []
        rework = 0
        for cid in ids:
            z = cases[cid]
            trace = z["trace"]
            if not trace:
                continue
            variants[json.dumps(trace, ensure_ascii=False)].append(cid)
            seq = [a for band in trace for a in band]
            if len(seq) > len(set(seq)):
                rework += 1
            counts.update(set(seq))
            seen = set()
            relations = set()
            for band in trace:
                relations.update((x, y) for x in seen for y in band if x != y)
                seen.update(band)
            before.update(relations)
            for x, y in zip(trace, trace[1:]):
                if len(x) == len(y) == 1:
                    adjacent[x[0], y[0]] += 1
            if z["end"] and z["due"]:
                delays.append(
                    (stamp(ev(z["end"])["at"]) - stamp(z["due"])).total_seconds()
                )
        spans = [x["cycle_seconds"] for x in group if x["cycle_seconds"] is not None]
        done = sum(bool(x["end"]) for x in group)
        n = len(group)
        monthly = Counter(ev(run["end"])["at"][:7] for run in group if run["end"])
        metrics[flow] = dict(
            verified_by_month=dict(sorted(monthly.items())),
            observed=n,
            verified=done,
            unverified=n - done,
            cycle_sample=len(spans),
            median_cycle_seconds=median(spans) if spans else None,
            repeat_activity_instances=rework,
            deadline_sample=len(delays),
            late=sum(x > 0 for x in delays),
            completion_bounds=[done / n, 1] if n else None,
        )
        by_activity = defaultdict(list)
        for instance in group:
            for ref in instance["events"]:
                e = ev(ref)
                if e.get("actor") and e["grade"] in ("effect", "transition"):
                    by_activity[e["activity"]].append((e["at"], e["actor"]))
        shifts = []
        cadence = {}
        for activity, ordered in sorted(by_activity.items()):
            ordered.sort()
            times = [stamp(t) for t, _ in ordered]
            if len(times) > 1:
                cadence[activity] = dict(
                    sample=len(times) - 1,
                    median_gap_seconds=median(
                        (y - x).total_seconds() for x, y in zip(times, times[1:])
                    ),
                )
            if len(ordered) >= 6:
                mid = len(ordered) // 2
                early = Counter(a for _, a in ordered[:mid])
                late = Counter(a for _, a in ordered[mid:])
                if early.most_common(1)[0][0] != late.most_common(1)[0][0]:
                    shifts.append(
                        dict(
                            activity=activity,
                            split=ordered[mid][0],
                            early=dict(early),
                            late=dict(late),
                            basis="midpoint screen only",
                        )
                    )
        patterns[flow] = dict(
            actor_shift_candidates=shifts,
            cadence=cadence,
            activity_instances=dict(sorted(counts.items())),
            variants=[
                dict(sequence=json.loads(k), instances=v, count=len(v))
                for k, v in sorted(variants.items())
            ],
            adjacent=[[*pair, n] for pair, n in sorted(adjacent.items())],
            order_candidates=[
                dict(first=x, second=y, support=n, reverse=before[y, x], causal=False)
                for (x, y), n in sorted(before.items())
                if n >= cfg.get("minimum_support", 3)
            ],
            declared=spec.get("requires", []),
        )
    for (f, a, v), counts in sorted(decision.items()):
        rules.append(
            dict(
                process=f,
                activity=a,
                condition=v,
                observed=dict(sorted(counts.items())),
                status="hypothesis",
                question="Which conditions govern this decision?",
            )
        )
    workflows = {
        f: dict(
            owner=s["owner"],
            triggers=s["starts"],
            completion_evidence=s.get("ends", []),
            variation_count=len(patterns[f]["variants"]),
            review=[k for k in violations if cases[k["instance"]]["process"] == f],
            status="candidate",
            executable=False,
        )
        for f, s in cfg["processes"].items()
    }
    result = dict(
        inventory=inventory,
        events=bank,
        duplicates=dups,
        objects=obj,
        instances=cases,
        transitions=changes,
        dependencies=dependencies,
        patterns=patterns,
        rules=rules,
        actors=[
            dict(process=f, activity=a, counts=dict(sorted(v.items())))
            for (f, a), v in sorted(responsibility.items())
        ],
        handoffs=handoffs,
        automations=automations,
        exceptions=exceptions,
        metrics=metrics,
        conformance=violations,
        open_work=openwork,
        gaps=gaps,
        workflows=workflows,
    )
    result["automation_definitions"] = [
        k for k, box in bank.items() if box["event"]["grade"] == "configuration"
    ]
    result["status_only"] = [
        k
        for k, row in cases.items()
        if not row["end"]
        and not any(
            ev(ref)["grade"]
            in ("transition", "effect", "reversal", "attempt", "failure")
            for ref in row["events"]
        )
    ]
    result["questions"] = (
        [
            dict(
                owner="source-owner",
                request="Recover or verify " + g["source"],
                reason=g["reason"],
            )
            for g in gaps
        ]
        + [
            dict(
                owner=x["owner"],
                request="Locate " + x["missing"] + " before the observed action",
                instance=x["instance"],
            )
            for x in violations
        ]
        + [
            dict(
                owner=cfg["processes"][x["process"]]["owner"],
                request=x["question"],
                condition=x["condition"],
            )
            for x in rules
        ]
    )
    result["questions"].extend(
        dict(
            owner=cfg["processes"][cases[e["instance"]]["process"]]["owner"],
            instance=e["instance"],
            request="Verify outcome and any recovery receipt",
            reason=e["reason"],
        )
        for e in exceptions
        if cases[e["instance"]]["status"] != "verified"
    )
    return result


def contribute(c, r, units):
    book = analyse(c, r, units)
    r["operations"] = book
    used = {
        (w["source"], w["at"]) for box in book["events"].values() for w in box["proof"]
    }
    r["unmapped"] = [x for x in r["unmapped"] if tuple(x) not in used]
    roots = {x["id"]: x for x in c["roots"]}
    spec = c["operations"]
    for rule in spec.get("products", []):
        flow = rule["process"]
        owner = rule["recipient"]
        prop = rule["property"]
        check(
            owner in c["grant"]["recipients"] and flow in spec["processes"],
            "product binding",
        )
        check(
            rule["reviewer"]
            and rule["reviewed"]
            == digest(
                {k: v for k, v in rule.items() if k not in ("reviewed", "reviewer")}
            ),
            "product review",
        )
        refs = []
        values = []
        proofs = {}
        failed = False
        for cid, run in book["instances"].items():
            if run["process"] != flow:
                continue
            if run["status"] == "conflict":
                book["gaps"].append(
                    dict(reason="disputed instance omitted", source=cid)
                )
                continue

            def value(k):
                return book["events"][k]["event"]

            if rule["view"] == "events":
                for k in run["events"]:
                    e = value(k)
                    if (
                        e["activity"] not in rule["select"]
                        or e["grade"] not in rule["select"][e["activity"]]
                    ):
                        continue
                    check(
                        e["grade"] in ("effect", "transition", "failure"),
                        "non-observed projection",
                    )
                    fields = rule["fields"]
                    check(
                        set(fields.values())
                        <= set(
                            "case at activity source_id grade actor run mode after before result".split()
                        ),
                        "unapproved field",
                    )
                    values.append({dst: e[src] for dst, src in fields.items()})
                    refs.append(k)
            elif rule["view"] == "queue":
                plans = [k for k in run["events"] if value(k)["grade"] == "plan"]
                if not plans:
                    continue
                p = value(plans[-1])
                if (
                    not p.get("due")
                    or not p.get("expires")
                    or p["expires"] < p["due"]
                    or len({value(k)["at"] for k in plans}) != len(plans)
                ):
                    book["gaps"].append(dict(reason="invalid work window", source=cid))
                    continue
                state = (
                    "accepted"
                    if run["end"]
                    else "attempted"
                    if run["status"] == "reconcile"
                    else "open"
                    if run["status"] == "open"
                    else "unknown"
                )
                if (
                    any(value(k)["grade"] == "failure" for k in run["events"])
                    and not run["end"]
                ):
                    state = "unknown"
                if (
                    any(value(k)["grade"] == "reversal" for k in run["events"])
                    and not run["end"]
                ):
                    state = "unknown"
                values.append(
                    dict(
                        id=run["subject"],
                        due=p["due"],
                        expires=p["expires"],
                        state=state,
                        cost=rule["cost"],
                        requires=rule.get("requires", {}).get(run["subject"], []),
                    )
                )
                refs.extend(run["events"])
            else:
                raise ValueError("unsupported projection")
        if rule["view"] == "queue" and (
            any(
                g["source"]
                in {x["source"] for x in spec["sources"] if x["process"] == flow}
                for g in book["gaps"]
            )
            or any(
                z["status"] == "conflict"
                for z in book["instances"].values()
                if z["process"] == flow
            )
        ):
            book["gaps"].append(dict(reason="unsafe queue coverage", source=prop))
            continue
        if not refs:
            continue
        if rule["view"] == "queue":
            from graphlib import CycleError, TopologicalSorter

            ids = {item["id"] for item in values}
            try:
                check(
                    all(set(item["requires"]) <= ids for item in values),
                    "unknown predecessor",
                )
                list(
                    TopologicalSorter(
                        {item["id"]: item["requires"] for item in values}
                    ).static_order()
                )
            except (ValueError, CycleError):
                book["gaps"].append(
                    dict(reason="queue dependency unresolved", source=prop)
                )
                continue
        for k in refs:
            for w in book["events"][k]["proof"]:
                if "join" in w:
                    extra = w["join"]
                    jroot = roots[extra["source"].split("/")[0]]
                    if owner not in jroot["for"] or "observation" not in jroot[
                        "allow"
                    ].get(prop, []):
                        failed = True
                    proofs.setdefault(extra["source"], extra)
                root = roots[w["source"].split("/")[0]]
                if (
                    "reader" in root
                    or owner not in root["for"]
                    or "observation" not in root["allow"].get(prop, [])
                ):
                    failed = True
                proofs.setdefault(
                    w["source"],
                    dict(
                        source=w["source"],
                        digest=w["digest"],
                        at="operational-selection",
                        mapping=rule["reviewed"],
                    ),
                )
        if failed:
            book["gaps"].append(dict(reason="projection outside grant", source=prop))
            continue
        rec = dict(
            venture=c["venture"],
            subject=rule["subject"],
            property=prop,
            value=json.dumps(
                values, ensure_ascii=False, separators=(",", ":"), sort_keys=True
            ),
            kind="observation",
            occurrence=digest([c["venture"], flow, prop, owner]),
            authority=None,
            unit=None,
            valid_from=None,
            valid_until=None,
            active=True,
            audience=[owner],
        )
        key = digest(rec)
        r["claims"][key] = dict(**rec, evidence=list(proofs.values()))
        book.setdefault("products", {})[key] = dict(
            events=refs, recipient=owner, property=prop
        )
    for g in book["gaps"]:
        r["gaps"].append([g["source"], g["reason"]])


def index(book):
    return {k: digest(v["event"]) for k, v in book["events"].items()}
