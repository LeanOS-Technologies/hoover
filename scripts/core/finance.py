"""One scoped Finance reconstruction. No provider writes, postings or effect dispatch."""

import json
from sources import digest, check
from finance_sources import ingest
from finance_reconciliation import reconcile
from finance_measurement import measure, analyse_flows, subscriptions


def index(b):
    return {
        **{k: digest(v["record"]) for k, v in b["observations"].items()},
        "@basis": b["basis"],
    }


def contribute(c, r, units):
    f = c["finance"]
    b = {
        k: {}
        for k in "coverage observations superseded conflicts events parties movements balances transfers fx batches journals invoices unallocated receivables payables liquidity positions statutory agreements capital allocations performance revenue costs metrics exposure operations products".split()
    }
    b.update(
        entity=f["entity"],
        sources=f["sources"],
        accounts=f["accounts"],
        basis=digest(f),
        schedule=[],
        duplicates=[],
        gaps=[],
        journals=[],
    )

    def gap(key, reason):
        b["gaps"].append(dict(owner="accounting", source=key, reason=reason))

    xs = ingest(c, r, units, b, gap)
    b.update(start=f["start"], end=f["end"])
    reconcile(f, xs, b, gap)
    measure(f, xs, b, gap, r)
    analyse_flows(f, xs, b)
    subscriptions(f, xs, b)
    r["finance"] = b
    project(c, r, b)
    for g in b["gaps"]:
        r["gaps"].append([g["source"], g["reason"]])


def project(c, r, b):
    f = c["finance"]
    scope = f.get("budget")
    if not scope:
        return
    cc = scope["currency"]
    limit = scope["limit"]
    floor = scope["floor"]
    check(
        all(type(x) is int and x >= 0 for x in (limit, floor)) and cc in f["scales"],
        "budget scope",
    )
    ok = (
        scope.get("reviewed") is True
        and any(v["currency"] == cc for v in b["liquidity"].values())
        and not b["gaps"]
        and all(v["complete"] for v in b["coverage"].values())
    )
    cash = sum(x["available"] for x in b["liquidity"].values() if x["currency"] == cc)
    cap = (
        min(
            limit,
            max(0, cash - floor - b["exposure"].get(cc, {}).get("committed_out", 0)),
        )
        if ok
        else 0
    )
    b["capacity"] = dict(
        currency=cc,
        ceiling=cap,
        status="bounded simulation" if ok and b["liquidity"] else "unverified, hold",
    )
    roots = {v["id"]: v for v in c["roots"]}
    proof = []
    for src in f["sources"]:
        loc = src["source"]
        if loc in r["coverage"] and "digest" in r["coverage"][loc]:
            proof.append(
                dict(
                    source=loc,
                    at="finance-selection",
                    digest=r["coverage"][loc]["digest"],
                    mapping=digest(f),
                )
            )
    for op, rule in f.get("outputs", {}).items():
        owner = rule["recipient"]
        prop = rule["property"]
        check(
            owner
            == {
                "S4.organic-review": "marketing-strategist",
                "C3.organic-cycle": "campaign-manager",
            }[op],
            "recipient binding",
        )
        if not proof or any(
            owner not in root["for"] or "observation" not in root["allow"].get(prop, [])
            for root in roots.values()
            if root.get("finance")
        ):
            b["gaps"].append(
                dict(source=op, owner=owner, reason="missing finance grant")
            )
            continue
        data = dict(subject=c["venture"] + "/" + f["subject"], capacity=cap)
        if op.startswith("S4"):
            data.update(proposals=scope["proposals"], slots=scope["slots"])
        else:
            data.update(tasks=scope["tasks"], now=c["as_of"], max_tasks=scope["slots"])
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
        key = digest(rec)
        r["claims"][key] = dict(**rec, evidence=proof)
        b["products"][op] = dict(ref=key, recipient=owner, property=prop)


def release(c, b, selection):
    """A scoped digest pins the exact payload of each selective disclosure."""
    rule = c["financial_releases"][selection]
    book = b["finance"]
    if rule["mode"] == "assessment":
        result = {
            cc: {k: book["metrics"][cc][k] for k in rule["fields"]}
            for cc in rule["currencies"]
        }
    elif rule["mode"] == "operational":
        result = {}
        for item in b["projection"].values():
            if item["state"] not in ("approved-candidate", "native"):
                continue
            rec = item["record"]
            if (
                rec["owner"] == rule["recipient"]
                and rec["field"] in rule["fields"]
                and any(
                    p["property"] == rec["field"] for p in book["products"].values()
                )
            ):
                result[rec["field"]] = rec
    else:
        raise ValueError("release mode")
    check(result and rule["purpose"] and rule["recipient"], "empty release")
    return dict(
        recipient=rule["recipient"],
        purpose=rule["purpose"],
        mode=rule["mode"],
        as_of=c["as_of"],
        venture=c["venture"],
        period=[book["start"], book["end"]],
        scales=c["finance"]["scales"],
        warning="Observed subset only. No expenditure authority.",
        data=result,
    )
