"""Conservation tests and explicit allocations. Posting feeds alone move bank balances."""

from collections import defaultdict, Counter
from fractions import Fraction
from sources import check


def reconcile(f, xs, b, gap):
    lines = defaultdict(list)
    pairs = defaultdict(list)
    batches = defaultdict(list)
    journals = defaultdict(list)
    applications = defaultdict(list)
    face = {}
    credits = {}
    scope = lambda x: tuple(x[t] for t in ("party", "side", "currency"))
    for key, x in xs.items():
        k = x["kind"]
        b["events"].setdefault(x.get("event", key), []).append(key)
        if x.get("party"):
            b["parties"].setdefault(x["party"], []).append(key)
        if "account" in x:
            lines[x["account"]].append(key)
        if k in ("transfer", "fx"):
            pairs[x["link"]].append(key)
        if x.get("batch"):
            batches[x["batch"]].append(key)
        if k in ("debit", "journal_credit"):
            journals[(x["currency"], x["journal"])].append(key)
        if k in ("invoice", "bill"):
            face[key] = x
        if k in ("payment", "credit", "refund", "dispute"):
            credits[key] = x
        if k == "pending":
            gap(key, "pending movement")
    for a, desc in f["accounts"].items():
        ids = lines[a]
        curr = desc["currency"]
        proc = desc["type"] == "processor"
        debit = {"refund", "dispute", "fee", "payout"} if proc else set()
        allowed = (
            {"payment", "reversal"} | debit
            if proc
            else {"posting", "transfer", "fx", "reversal"}
        )
        m = {
            i: xs[i]["minor"]
            * (
                -1
                if xs[i]["kind"] in debit
                or proc
                and xs[i].get("side") == "out"
                and xs[i]["kind"] == "payment"
                else 1
            )
            for i in ids
            if xs[i]["kind"] in allowed
        }
        b["movements"][a] = m

        def control(k):
            candidates = [xs[i] for i in ids if xs[i]["kind"] == k]
            if (
                len(candidates) == 1
                and candidates[0]["date"] == f["start" if k == "opening" else "end"]
            ):
                return candidates[0]["minor"]

        o = control("opening")
        c = control("closing")
        net = sum(m.values())
        res = None if o is None or c is None else c - o - net
        b["balances"][a] = dict(
            currency=curr, opening=o, closing=c, net=net, residual=res
        )
        if res != 0:
            gap(a, "missing controls or nonzero residual")
        if desc["type"] in ("bank", "cash", "wallet"):
            held = sum(xs[i]["minor"] for i in ids if xs[i]["kind"] == "reserve")
            if res == 0 and desc.get("restrictions_reviewed") is True:
                b["liquidity"][a] = dict(
                    currency=curr, available=c - held, restricted=held
                )
            else:
                gap(a, "availability unverified")
    for link, ids in pairs.items():
        legs = sorted([xs[i] for i in ids], key=lambda x: x["minor"])
        src = legs[0]
        dst = legs[-1]
        fx = src["kind"] == "fx"
        key = "fx" if fx else "transfers"
        ok = (
            len(ids) == 2
            and src["account"] != dst["account"]
            and src["minor"] < 0 < dst["minor"]
            and src["kind"] == dst["kind"]
            and all(i in b["movements"][xs[i]["account"]] for i in ids)
        )
        delta = None
        if fx:
            ok = (
                ok
                and src["currency"] != dst["currency"]
                and bool(src.get("rate_source"))
                and bool(src.get("rate"))
            )
            if ok:
                ratio = Fraction(src["rate"])
                check(ratio > 0, "FX rate")
                expected = round(
                    -src["minor"]
                    * ratio
                    * 10 ** f["scales"][dst["currency"]]
                    / 10 ** f["scales"][src["currency"]]
                )
                delta = dst["minor"] - expected
                ok = delta == 0
        else:
            ok = (
                ok
                and src["currency"] == dst["currency"]
                and sum(z["minor"] for z in legs) == 0
            )
        b[key][link] = dict(evidence=ids, matched=ok, rounding_residual=delta)
        if not ok:
            gap(link, "transfer mismatch")
    for name, ids in batches.items():
        ps = [i for i in ids if xs[i]["kind"] == "payout"]
        banks = [i for i in ids if xs[i]["kind"] == "posting"]
        net = sum(
            xs[i]["minor"] * (1 if xs[i]["kind"] == "payment" else -1)
            for i in ids
            if xs[i]["kind"] in ("payment", "refund", "fee", "dispute")
        )
        ok = (
            len(ps) == len(banks) == 1
            and len({xs[i]["currency"] for i in ids}) == 1
            and net == xs[ps[0]]["minor"] == xs[banks[0]]["minor"]
            and all(
                xs[i].get("account") == xs[ps[0]]["account"]
                for i in ids
                if i not in banks
            )
            and f["accounts"][xs[ps[0]]["account"]]["type"] == "processor"
            and f["accounts"][xs[banks[0]]["account"]]["type"] == "bank"
        )
        b["batches"][name] = dict(net=net, matched=ok, evidence=ids)
        if not ok:
            gap(name, "payout bridge unresolved")
    for (curr, j), ids in journals.items():
        residual = sum(
            xs[i]["minor"] * (1 if xs[i]["kind"] == "debit" else -1) for i in ids
        )
        b["journals"].append(
            dict(journal=j, currency=curr, evidence=ids, residual=residual)
        )
        if residual or len(ids) < 2:
            gap(j, "journal imbalance")
    for row in f.get("allocations", []):
        applications[row["payment"]].append((row["invoice"], row["minor"]))
    for i in applications.keys() - credits.keys():
        gap(i, "missing allocation source")
    used = Counter()
    applied = defaultdict(list)
    candidates = defaultdict(list)
    for i, x in face.items():
        candidates[scope(x)].append(i)
    for i, x in credits.items():
        parts = applications.get(i, [(x["ref"], x["minor"])] if x.get("ref") else [])
        ok = (
            all(
                t in face and scope(face[t]) == scope(x) and type(n) is int and n > 0
                for t, n in parts
            )
            and sum(n for t, n in parts) <= x["minor"]
        )
        if not ok:
            gap(i, "invalid allocation")
            parts = []
        for t, n in parts:
            sign = -1 if x["kind"] in ("refund", "dispute") else 1
            used[i] += n
            applied[t].append(dict(source=i, minor=n * sign))
        left = x["minor"] - used[i]
        if left:
            b["unallocated"][i] = dict(
                minor=left, currency=x["currency"], candidates=candidates[scope(x)][:20]
            )
            gap(i, "unallocated amount")
    reports = defaultdict(list)
    for i, x in xs.items():
        if x["kind"] == "supplier_report":
            if x.get("ref") in face and scope(x) == scope(face[x["ref"]]):
                reports[x["ref"]].append(i)
            else:
                gap(i, "unbound supplier assertion")
    for i, x in face.items():
        due = x["minor"] - sum(v["minor"] for v in applied[i])
        state = "over-applied" if due < 0 else "open" if due else "matched"
        if state != "matched":
            gap(i, "settlement " + state)
        b["invoices"][i] = dict(
            currency=x["currency"],
            face=x["minor"],
            residual=due,
            state=state,
            applications=applied[i],
            reported=reports[i],
            reported_residual=x["minor"] - xs[reports[i][0]]["minor"]
            if len(reports[i]) == 1
            else None,
        )
        b["receivables" if x["side"] == "in" else "payables"][i] = due
