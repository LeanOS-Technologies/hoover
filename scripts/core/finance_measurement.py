"""Policy-scoped economic measurements. All ratios are rational strings."""

from fractions import Fraction
from collections import Counter, defaultdict
from sources import check


def ratio(a, b):
    return str(Fraction(a, b)) if b else None


def distribute(n, weights):
    check(
        weights
        and all(type(w) is int and w >= 0 for w in weights.values())
        and sum(weights.values()),
        "allocation basis",
    )
    d = sum(weights.values())
    a = {k: n * w // d for k, w in weights.items()}
    for k in sorted(a, key=lambda k: (-((weights[k] * n) % d), k))[
        : n - sum(a.values())
    ]:
        a[k] += 1
    return a


def measure(f, xs, b, gap, report):
    sales = defaultdict(Counter)
    cost = defaultdict(Counter)
    buyers = defaultdict(Counter)
    earned = defaultdict(list)
    monthly = defaultdict(Counter)
    committed = Counter()
    runs = defaultdict(Counter)
    for i, x in xs.items():
        k = x["kind"]
        n = x["minor"]
        cc = x["currency"]
        p = x.get("product", "unassigned")
        if k in ("asset", "liability", "loan", "equity", "tax", "agreement"):
            b[
                dict(
                    asset="positions",
                    liability="positions",
                    loan="capital",
                    equity="capital",
                    tax="statutory",
                    agreement="agreements",
                )[k]
            ][i] = x
        if k in ("commitment", "estimate"):
            b["schedule"].append(
                dict(id=i, due=x["due"], side=x["side"], currency=cc, minor=n, basis=k)
            )
            if k == "commitment" and x["side"] == "out":
                committed[cc] += n
        if k in ("expense", "fee"):
            if k == "expense" and x.get("basis") not in f.get("cost_policies", []):
                gap(i, "cost policy missing")
                continue
            if (
                k == "expense"
                and x.get("ref")
                and (
                    x["ref"] not in b["payables"]
                    or xs[x["ref"]]["currency"] != cc
                    or xs[x["ref"]]["party"] != x.get("party")
                )
            ):
                gap(i, "unresolved procurement")
                continue
            category = x.get("category", k)
            cost[cc][category] += n
            drivers = f.get("drivers", {}).get(i)
            b["allocations"][i] = distribute(n, drivers) if drivers else {p: n}
        if k == "delivery":
            a = xs.get(x.get("ref"), {})
            if (
                a.get("kind") != "agreement"
                or a["currency"] != cc
                or a.get("party") != x.get("party")
                or a.get("product") != x.get("product")
                or not a.get("start", a["date"])
                <= x["date"]
                <= a.get("end", "9999-12-31")
                or a.get("basis") not in f.get("revenue_policies", [])
            ):
                gap(i, "delivery or policy unverified")
                continue
            earned[x["ref"]].append(i)
        if k == "earning":
            gap(i, "reported earning lacks performance join")
        if k in ("payment", "refund", "fee", "dispute", "loan", "equity"):
            runs[cc][k + "_" + x["side"] if "side" in x else k] += n
    b["schedule"].sort(key=lambda x: (x["due"], x["id"]))
    for i, x in b["agreements"].items():
        cc = x["currency"]
        n = x["minor"]
        ids = earned[i]
        amount = sum(xs[j]["minor"] for j in ids)
        valid = bool(ids) and amount <= n and x.get("party") and x.get("product")
        b["performance"][i] = dict(
            currency=cc,
            earned=amount if valid else None,
            remaining=n - amount if valid else None,
            evidence=ids,
        )
        if not valid:
            gap(i, "performance unresolved")
            continue
        sales[cc][x["product"]] += amount
        buyers[cc][x["party"]] += amount
        for j in ids:
            monthly[cc][xs[j]["date"][:7]] += xs[j]["minor"]
    for cc in sorted({x["currency"] for x in xs.values()}):
        rev = sum(sales[cc].values())
        exp = sum(cost[cc].values())
        known = bool(sales[cc] and cost[cc])
        b["revenue"][cc] = dict(sales[cc])
        b["costs"][cc] = dict(cost[cc])
        cust = buyers[cc]
        new = f.get("acquired", {}).get(cc, [])
        b["metrics"][cc] = dict(
            basis="observed admitted subset",
            monthly_earned=dict(monthly[cc]),
            earned=rev if sales[cc] else None,
            cost=exp if cost[cc] else None,
            contribution=rev - exp if known else None,
            margin=ratio(rev - exp, rev) if known else None,
            observed_per_customer=ratio(rev, len(cust)),
            cac=ratio(cost[cc]["acquisition"], len(set(new)))
            if "acquisition" in cost[cc] and set(new) <= cust.keys()
            else None,
            observed_events=dict(runs[cc]),
        )
        b["exposure"][cc] = dict(
            customer_hhi=ratio(sum(n * n for n in cust.values()), rev**2),
            committed_out=committed[cc],
        )
    for k, v in report.get("operations", {}).get("events", {}).items():
        e = v["event"]
        if e.get("process") == "billing":
            inv = f.get("billing", {}).get(e["case"])
            status = b["invoices"].get(inv, {}).get("state", "unresolved")
            b["operations"][k] = dict(
                case=e["case"], grade=e["grade"], invoice=inv, financial_state=status
            )
    for label, vals in f.get("controls", {}).items():
        if label not in xs or xs[label]["minor"] != vals:
            gap(label, "external register discrepancy")


def analyse_flows(f, xs, b):
    b["cashflows"] = {}
    b["allocation_coverage"] = {}
    b["projection_schedule"] = {}
    for cc in b["metrics"]:
        postings = defaultdict(Counter)
        for a, lines in b["movements"].items():
            if f["accounts"][a]["currency"] != cc or f["accounts"][a]["type"] not in (
                "bank",
                "cash",
                "wallet",
            ):
                continue
            for i, n in lines.items():
                x = xs[i]
                label = x.get("class", "unclassified")
                if x["kind"] in ("transfer", "fx"):
                    label = (
                        x["kind"]
                        if b["transfers" if x["kind"] == "transfer" else "fx"][
                            x["link"]
                        ]["matched"]
                        else "unresolved"
                    )
                postings[x["date"][:7]][label] += n
        b["cashflows"][cc] = {k: dict(v) for k, v in postings.items()}
        for side in ("in", "out"):
            invoices = [
                v
                for i, v in b["invoices"].items()
                if v["currency"] == cc and xs[i]["side"] == side
            ]
            total = sum(v["face"] for v in invoices)
            b["allocation_coverage"][cc + "/" + side] = dict(
                population="observed faces only",
                count=len(invoices),
                value_fraction=ratio(
                    sum(v["face"] for v in invoices if v["state"] == "matched"), total
                ),
            )
        balance = [
            x["available"] for x in b["liquidity"].values() if x["currency"] == cc
        ]
        value = sum(balance) if balance else None
        horizon = []
        for t in b["schedule"]:
            if t["currency"] != cc or t["basis"] != "commitment":
                continue
            if value is not None:
                value += t["minor"] * (1 if t["side"] == "in" else -1)
            horizon.append(dict(id=t["id"], due=t["due"], conditional_balance=value))
        b["projection_schedule"][cc] = horizon


def subscriptions(f, xs, b):
    """Recurring consideration is separately attested. Never derive it from repeated deposits."""
    for cc, metrics in b["metrics"].items():
        start = Counter()
        end = Counter()
        ids = []
        for key, months in f.get("recurring_months", {}).items():
            check(
                type(months) is int
                and months > 0
                and key in xs
                and xs[key]["kind"] == "agreement",
                "recurring terms",
            )
            x = xs[key]
            if x["currency"] != cc:
                continue
            check(
                x.get("party") and x.get("start") and x.get("end"), "subscription dates"
            )
            for day, values in ((f["start"], start), (f["end"], end)):
                if x["start"] <= day <= x["end"]:
                    values[x["party"]] += Fraction(x["minor"], months)
            ids.append(key)
        if not ids:
            continue
        base = sum(start.values())
        retained = sum(end[p] for p in start)
        metrics["recurring"] = dict(
            open_mrr=str(base),
            close_mrr=str(sum(end.values())),
            close_arr=str(12 * sum(end.values())),
            gross_retention=ratio(sum(min(start[p], end[p]) for p in start), base),
            net_retention=ratio(retained, base),
            new=str(sum(end[p] for p in end.keys() - start.keys())),
            lost=str(sum(start[p] for p in start.keys() - end.keys())),
            expansion=str(
                sum(max(end[p] - start[p], 0) for p in start.keys() & end.keys())
            ),
            contraction=str(
                sum(max(start[p] - end[p], 0) for p in start.keys() & end.keys())
            ),
            evidence=sorted(ids),
        )
