"""Approved host acquisition and canonical evidence. Monetary values are integer minor units."""

from decimal import Decimal
from datetime import date
from collections import defaultdict
import re
from model import stamp, nonempty
from sources import digest, check
from op_sources import collect

KINDS = set(
    "opening closing posting pending reserve invoice bill credit payment supplier_report refund dispute fee payout transfer fx expense agreement delivery earning asset liability loan equity tax debit journal_credit commitment estimate reversal cancellation".split()
)
OPTIONAL = set(
    "account party product ref side batch link due start end class category basis rate rate_source state replaces journal channel customer event issued posted settled captured".split()
)


def minor(value, scale):
    check(
        type(value) in (str, int)
        and re.fullmatch(r"-?\d{1,19}(?:\.\d{1,9})?", str(value))
        and type(scale) is int
        and 0 <= scale <= 6,
        "exact decimal",
    )
    d = Decimal(value) * 10**scale
    check(d == int(d), "fractional minor unit")
    return int(d)


def mapped(row, fields, defaults, scales):
    x = {
        **defaults,
        **{k: row[v] for k, v in fields.items() if row.get(v) not in ("", None)},
    }
    if "amount" in x:
        x["minor"] = minor(x.pop("amount"), scales[x["currency"]])
    return x


def acquire(binding, fetch, convert, budget=50, limit=20000):
    a = collect(binding, fetch, budget)
    records = []
    for batch in a["pages"]:
        for row in convert(batch):
            check(len(records) < limit, "record bound")
            records.append(row)
    return dict(
        records=records, binding=binding, gaps=a["gaps"], complete=a["complete"]
    )


def validate(x, f, now):
    required = set("id entity currency kind date minor".split())
    check(
        required <= x.keys() <= required | OPTIONAL
        and all(nonempty(v) and len(v) <= 240 for k, v in x.items() if k != "minor"),
        "financial schema",
    )
    check(
        type(x["minor"]) is int
        and abs(x["minor"]) < 10**24
        and x["currency"] in f["scales"]
        and x["entity"] == f["entity"]
        and x["kind"] in KINDS,
        "financial boundary",
    )
    for k in ("date", "due", "start", "end", "issued", "posted", "settled", "captured"):
        if k in x:
            check(date.fromisoformat(x[k]).isoformat() == x[k], "ISO date")
    check(
        x["date"] <= now and x.get("start", "") <= x.get("end", "9999-12-31"),
        "effective interval",
    )
    kind = x["kind"]
    if kind not in (
        "opening",
        "closing",
        "posting",
        "transfer",
        "fx",
        "reversal",
        "pending",
    ):
        check(x["minor"] >= 0, "unsigned amount")
    if (
        kind
        in (
            "opening",
            "closing",
            "posting",
            "pending",
            "transfer",
            "fx",
            "reserve",
            "payout",
        )
        or "account" in x
    ):
        check(
            f["accounts"][x["account"]]["currency"] == x["currency"], "account currency"
        )
    if kind in (
        "invoice",
        "bill",
        "credit",
        "payment",
        "supplier_report",
        "refund",
        "dispute",
    ):
        check(x.get("side") in ("in", "out") and x.get("party"), "transaction scope")
    if kind in ("bill", "invoice"):
        check(x["side"] == ("in" if kind == "invoice" else "out"), "direction")
    if kind in ("transfer", "fx"):
        check(x.get("link"), "pair reference")
    if kind in ("debit", "journal_credit"):
        check(x.get("journal"), "journal")
    if kind in ("commitment", "estimate"):
        check(x.get("due") and x.get("side") in ("in", "out"), "schedule")


def ingest(c, r, units, b, gap):
    f = c["finance"]
    now = stamp(c["as_of"]).date().isoformat()
    check(
        f["entity"] in c["grant"].get("finance_entities", [])
        and f["sources"]
        and date.fromisoformat(f["start"])
        <= date.fromisoformat(f["end"])
        <= date.fromisoformat(now),
        "financial mandate",
    )
    for code, p in f["scales"].items():
        check(
            re.fullmatch("[A-Z]{3}", code) and type(p) is int and 0 <= p <= 6,
            "currency precision",
        )
    for a in f["accounts"].values():
        check(
            a["currency"] in f["scales"]
            and a["type"] in ("bank", "processor", "cash", "card", "wallet"),
            "account type",
        )
    roots = {x["id"]: x for x in c["roots"] if x.get("finance")}
    seen = set()
    stock = b["observations"]
    blocked = set()
    for src in f["sources"]:
        loc = src["source"]
        root = roots[loc.split("/")[0]]
        check(
            loc not in seen
            and src["retain"] == "approved"
            and not {"reader", "presence", "operational"} & root.keys()
            and all(set(v) <= {"observation"} for v in root["allow"].values()),
            "dedicated finance root",
        )
        seen.add(loc)
        rows = units.get(loc, {})
        cov = r["coverage"].get(loc, {})
        ok = (
            bool(rows)
            and src["coverage"] == "complete"
            and src.get("expected", len(rows)) == len(rows)
            and src.get("start", f["start"]) <= f["start"]
            and src.get("end", f["end"]) >= f["end"]
        )
        b["coverage"][loc] = dict(
            rows=len(rows), status=cov.get("status", "missing"), complete=ok
        )
        if not ok:
            gap(loc, "incomplete source")
        for at, raw in rows.items():
            x = (
                mapped(raw, src["map"], src.get("defaults", {}), f["scales"])
                if "map" in src
                else raw
            )
            validate(x, f, now)
            k = x["id"]
            check(k != "@basis", "reserved key")
            check(x["kind"] in src["kinds"], "source role")
            w = dict(source=loc, at=at, digest=cov["digest"], mapping=digest(src))
            v = stock.setdefault(k, dict(record=x, proof=[]))
            if v["record"] != x:
                blocked.add(k)
                b["conflicts"].setdefault(k, []).append(dict(record=x, proof=w))
                gap(k, "conflicting identifier")
                continue
            if v["proof"]:
                b["duplicates"].append(k)
            v["proof"].append(w)
    for loc, v in r["coverage"].items():
        if "/" in loc and loc.split("/")[0] in roots:
            check(loc in seen and v["status"] == "read", "unreviewed financial capture")
    for key, v in stock.items():
        x = v["record"]
        if x["date"] < f["start"] or x["date"] > f["end"]:
            if (
                x["kind"] == "agreement"
                and x["date"] <= f["end"]
                and x.get("end", "") >= f["start"]
            ):
                continue
            b.setdefault("outside_window", []).append(key)
    changes = defaultdict(list)
    for k, v in stock.items():
        x = v["record"]
        if x.get("replaces") and x["date"] <= f["end"]:
            changes[x["replaces"]].append(k)
    for old, keys in changes.items():
        y = stock.get(old, {}).get("record", {})
        z = stock[keys[0]]["record"]
        valid = (
            len(keys) == 1
            and old not in blocked
            and keys[0] not in blocked
            and old != keys[0]
            and y
            and y["date"] <= z["date"]
            and all(
                y.get(t) == z.get(t) for t in ("account", "party", "currency", "side")
            )
            and (
                y["kind"] == z["kind"]
                or y["kind"] == "pending"
                and z["kind"] == "posting"
                or z["kind"] == "cancellation"
            )
        )
        if not valid:
            gap(old, "ambiguous correction")
            blocked.update(keys)
        else:
            b["superseded"][old] = keys[0]
    for key in b["superseded"]:
        trail = set()
        while key in b["superseded"]:
            check(key not in trail, "correction cycle")
            trail.add(key)
            key = b["superseded"][key]
    outside = set(b.get("outside_window", []))
    return {
        k: v["record"]
        for k, v in sorted(stock.items())
        if k not in blocked
        and k not in b["superseded"]
        and k not in outside
        and v["record"]["kind"] != "cancellation"
    }
