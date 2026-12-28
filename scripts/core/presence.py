"""Evidence-only reconstruction. All identity, adoption and destination authority belongs to the host."""

from collections import Counter, defaultdict
from urllib.parse import urlsplit
import json, re
from sources import digest, check
from model import stamp, nonempty

KINDS = "page issue social post directory review article reproduction search answer journey archive institution geography relationship offer".split()
EXTRA = "property value until start origin fingerprint credit relation target status path rating theme channel rank query engine slot mentioned recommended citations area unit model retrieval repeat".split()
REQUIRED = "id url at kind market language audience locator".split()


def url(s):
    check(nonempty(s) and not re.search(r"[\s\\]", s), "invalid public location")
    u = urlsplit(s)
    check(
        u.scheme in ("https", "http")
        and u.hostname
        and u.username is None
        and not u.query
        and not u.fragment,
        "use public stable URL without tokens",
    )
    return u.hostname


def scope(x):
    return tuple(x[k] for k in ("market", "language", "audience"))


def validate(x, now):
    check(
        set(REQUIRED) <= x.keys() <= set(REQUIRED + EXTRA)
        and all(nonempty(x[k]) for k in REQUIRED)
        and x["kind"] in KINDS,
        "presence record shape",
    )
    url(x["url"])
    check(stamp(x["at"]) <= now, "future observation")
    for k in set(x) & set(EXTRA) - {
        "value",
        "retrieval",
        "repeat",
        "path",
        "rating",
        "rank",
        "mentioned",
        "recommended",
        "citations",
    }:
        check(nonempty(x[k]), "missing text " + k)
    check(
        ("property" in x) == ("value" in x)
        and type(x.get("value", "")) in (str, int, float, bool),
        "atomic assertion",
    )
    for k in ("origin", "target"):
        if k in x:
            url(x[k])
    if "until" in x and "start" in x:
        check(stamp(x["start"]) < stamp(x["until"]), "validity order")
    for k in ("until", "start"):
        if k in x:
            stamp(x[k])
    if "rating" in x:
        check(
            type(x["rating"]) in (int, float) and 1 <= x["rating"] <= 5, "rating scale"
        )
    if "rank" in x:
        check(type(x["rank"]) is int and x["rank"] > 0, "rank")
    if x["kind"] == "answer":
        check(
            nonempty(x["slot"])
            and type(x["mentioned"]) is bool
            and type(x["recommended"]) is bool
            and (not x["recommended"] or x["mentioned"])
            and type(x["citations"]) is list,
            "answer fields",
        )
        for u in x["citations"]:
            url(u)
    if x["kind"] == "search":
        check(all(nonempty(x[k]) for k in ("engine", "query")), "search conditions")
    if x["kind"] == "journey":
        check(
            type(x["path"]) is list and x["path"] and x["path"][0]["url"] == x["url"],
            "journey entry",
        )
        for step in x["path"]:
            check(
                set(step) == {"url", "state"}
                and step["state"]
                in ("seen", "blocked", "missing", "unknown", "loop", "goal"),
                "step",
            )
            url(step["url"])


def reconstruct(c, r, units):
    cfg = c["presence"]
    now = stamp(c["as_of"])
    ttl = cfg["ttl_days"]
    subject = cfg["subject"]
    check(
        nonempty(subject) and type(ttl) is int and ttl >= 0 and cfg["sources"],
        "presence scope",
    )
    roots = {v["id"]: v for v in c["roots"]}
    book = {
        key: []
        for key in "coverage gaps claims discrepancies relationships propagation attribution journeys history offers official identifiers".split()
    }
    bank = book["observations"] = {}
    bad = set()
    counts = Counter()
    check(
        len(cfg["scope"]) == 3 and all(nonempty(v) for v in cfg["scope"]),
        "comparison scope",
    )
    check(
        all(
            not ({"reader", "operational"} & v.keys())
            and set(sum(v["allow"].values(), [])) <= {"observation"}
            for v in roots.values()
            if v.get("presence")
        ),
        "presence is observation only",
    )
    host = set(cfg["domains"])
    reviews = cfg.get("reviewed", {})

    def gap(src, msg, owner="source-owner"):
        book["gaps"].append(dict(source=src, reason=msg, owner=owner))

    seen = set()
    for s in cfg["sources"]:
        loc = s["source"]
        root = roots[loc.split("/")[0]]
        check(
            loc not in seen
            and root.get("presence") is True
            and not ("reader" in root or "operational" in root)
            and s["interface"]
            in ("export", "browser", "api", "connector", "web", "archive", "manual")
            and s["coverage"] in ("complete", "sample", "partial", "blocked", "unknown")
            and s["retain"] == "approved",
            "capture authority",
        )
        seen.add(loc)
        rows = units.get(loc, {})
        cov = r["coverage"].get(loc, {})
        state = cov.get("status", "unavailable")
        check(not rows or s["coverage"] != "blocked", "blocked capture")
        book["coverage"].append(dict(**s, state=state, rows=len(rows)))
        if (
            state != "read"
            or s["coverage"] != "complete"
            or s.get("expected", len(rows)) != len(rows)
        ):
            gap(loc, "bounded or incomplete capture")
        for at, x in rows.items():
            validate(x, now)
            key = x["id"]
            w = dict(source=loc, at=at, digest=cov["digest"], mapping=digest(s))
            if key in bad:
                continue
            if key in bank:
                if bank[key]["record"] != x:
                    del bank[key]
                    bad.add(key)
                    gap(key, "conflicting identifier")
                    continue
                bank[key]["proof"].append(w)
                counts["duplicates"] += 1
            else:
                bank[key] = dict(record=x, proof=[w])
    for loc, cov in r["coverage"].items():
        if "/" in loc and roots.get(loc.split("/")[0], {}).get("presence"):
            check(
                loc in seen
                and (
                    cov["status"] in ("read", "empty")
                    or (cov["status"] == "opaque" and cov["digest"] == digest(b"[]"))
                ),
                "unreviewed capture",
            )
    groups = defaultdict(list)
    timeline = defaultdict(list)
    current = defaultdict(list)
    themes = Counter()
    surfaces = defaultdict(set)
    planned = {p["id"]: p for p in cfg.get("panel", [])}
    answers = {}
    pages = []
    links = {}
    proofs = set()
    check(len(planned) == len(cfg.get("panel", [])), "panel identifiers")
    latest = {}

    def context(x):
        return (
            x["url"],
            x.get("property"),
            x.get("unit"),
            *scope(x),
            x["kind"],
            x.get("engine"),
            x.get("query"),
        )

    for z in bank.values():
        x = z["record"]
        if (
            "property" in x
            and x["kind"] in ("page", "offer", "directory", "institution", "geography")
            and ("start" not in x or stamp(x["start"]) <= now)
        ):
            latest[context(x)] = max(
                stamp(x["at"]), latest.get(context(x), stamp(x["at"]))
            )
    for key, z in sorted(bank.items()):
        x = z["record"]
        u = x["url"]
        d = url(u)
        kind = x["kind"]
        sc = scope(x)
        match = reviews.get(u, "owned" if d in host else "ambiguous")
        check(
            match in ("owned", "related", "ambiguous", "excluded"), "identity decision"
        )
        if match == "owned" and kind in ("search", "answer", "review", "archive"):
            match = "related"
        z["identity_basis"] = (
            "exact URL review"
            if u in reviews
            else "domain"
            if d in host
            else "unverified"
        )
        z["identity"] = match
        counts[match] += 1
        if match == "ambiguous":
            gap(key, "identity needs corroboration", "identity-owner")
        if match not in ("owned", "related"):
            continue
        surfaces[u].add(kind)
        groups[kind].append(key)
        if match == "owned":
            book["official"].append(key)
        fresh = (now - stamp(x["at"])).total_seconds() <= ttl * 86400
        active = (
            kind != "archive"
            and latest.get(context(x), stamp(x["at"])) == stamp(x["at"])
            and fresh
            and ("start" not in x or stamp(x["start"]) <= now)
            and ("until" not in x or now < stamp(x["until"]))
        )
        z["current"] = active
        if not active:
            book["history"].append(key)
        if not fresh and kind != "archive":
            gap(key, "recheck stale capture")
        if "property" in x:
            prop = x["property"]
            book["claims"].append(key)
            timeline[context(x)].append(key)
            if kind == "offer" or prop in ("price", "plan", "availability"):
                book["offers"].append(key)
            if active:
                current[(prop, x.get("unit"), *sc)].append(key)
                if (
                    match == "owned"
                    and kind in ("page", "offer")
                    and sc == tuple(cfg["scope"])
                    and x.get("unit") == cfg.get("compare", {}).get(prop)
                ):
                    pages.append(
                        dict(
                            property=prop,
                            value=x["value"],
                            source=u,
                            observed_at=x["at"],
                        )
                    )
                    proofs.add(key)
        if not active:
            continue
        if "relation" in x:
            book["relationships"].append(
                dict(
                    source=key,
                    type=x["relation"],
                    target=x.get("target"),
                    status="reported",
                )
            )
        if kind == "review":
            themes[x.get("theme", "unspecified")] += 1
        if kind == "answer":
            p = planned.get(x["slot"])
            if (
                not p
                or (p["country"], p["language"]) != sc[:2]
                or any(x.get(f) != p[f] for f in ("model", "retrieval", "repeat"))
                or x.get("engine") != p["provider"]
                or x.get("query") != p["prompt"]
            ):
                gap(key, "unplanned panel conditions")
                continue
            check(x["slot"] not in answers, "repeated answer slot")
            answers[x["slot"]] = dict(
                slot=x["slot"],
                state="observed",
                provider=p["provider"],
                model=p["model"],
                retrieval=p["retrieval"],
                mentioned=x["mentioned"],
                recommended=x["recommended"],
                citations=x["citations"],
                at=x["at"],
                source=u,
            )
        if kind == "journey":
            path = x["path"]
            visited = set()
            end = "incomplete"
            for i, step in enumerate(path):
                end = "loop" if step["url"] in visited else step["state"]
                visited.add(step["url"])
                if end != "seen":
                    break
            book["journeys"].append(
                dict(
                    source=key,
                    step=i,
                    outcome=end if end != "seen" else "incomplete",
                    last=step["url"],
                )
            )
            if end != "goal":
                gap(
                    key,
                    "journey " + ("incomplete" if end == "seen" else end),
                    "distribution",
                )
        if "target" in x and x.get("relation") == "link":
            status = x.get("status", "unknown")
            check(status in ("live", "missing", "unknown"), "placement state")
            pair = (u, x["target"])
            review = cfg.get("placement_reviews", {}).get(key, {})
            if review:
                check(
                    review.get("digest") == digest(x)
                    and nonempty(review.get("reviewer")),
                    "placement review drift",
                )
                check(
                    all(
                        review.get(k) is None or type(review[k]) is bool
                        for k in ("relevant", "editorial", "paid")
                    )
                    and type(review.get("previously_live", False)) is bool
                    and type(review.get("rel", [])) is list,
                    "placement review",
                )
            q = links.setdefault(
                pair,
                dict(
                    source=u,
                    target=x["target"],
                    status=status,
                    relevant=review.get("relevant"),
                    editorial=review.get("editorial"),
                    paid=review.get("paid"),
                    rel=review.get("rel", []),
                    observed_at=x["at"],
                    previously_live=review.get("previously_live", False),
                    evidence=[],
                ),
            )
            if q["evidence"]:
                q.update(
                    relevant=None,
                    editorial=None,
                    paid=None,
                    previously_live=False,
                    rel=[],
                )
            if status != q["status"]:
                q["status"] = "unknown"
            q["evidence"].append(key)
    book.update(
        identifiers=sorted({url(u) for u in surfaces}),
        surfaces={u: sorted(v) for u, v in surfaces.items()},
        groups=dict(groups),
        counts=dict(counts),
        themes=dict(themes),
    )
    for key in groups["reproduction"]:
        x = bank[key]["record"]
        origin = x.get("origin")
        matches = [
            i
            for i in groups["issue"]
            + groups["article"]
            + groups["post"]
            + groups["page"]
            if bank[i]["identity"] == "owned"
            and (not origin or bank[i]["record"]["url"] == origin)
            and x.get("fingerprint")
            and bank[i]["record"].get("fingerprint") == x["fingerprint"]
            and stamp(bank[i]["record"]["at"]) <= stamp(x["at"])
        ]
        book["propagation"].append(dict(source=key, candidates=matches))
        if len(matches) != 1 or x.get("credit") != "present":
            book["attribution"].append(
                dict(
                    source=key,
                    action="inspect provenance and permission",
                    credit=x.get("credit", "unknown"),
                )
            )
    for k, ids in timeline.items():
        ids.sort(key=lambda i: stamp(bank[i]["record"]["at"]))
        for a, b in zip(ids, ids[1:]):
            if bank[a]["record"]["value"] != bank[b]["record"]["value"]:
                book.setdefault("changes", []).append(
                    dict(
                        before=a,
                        after=b,
                        simultaneous=stamp(bank[a]["record"]["at"])
                        == stamp(bank[b]["record"]["at"]),
                    )
                )
    book.setdefault("changes", [])
    auth = []
    refs = []
    for prop in cfg.get("compare", []):
        facts = [
            (k, v)
            for k, v in r["claims"].items()
            if v["resolved"] == subject
            and v["property"] == prop
            and v["active"]
            and v["kind"] == "accepted"
            and v["unit"] == cfg["compare"][prop]
        ]
        if len(facts) != 1:
            gap(prop, "no unique adopted comparator", "product-marketing")
            continue
        k, v = facts[0]
        refs.append(k)
        auth.append(
            dict(
                property=prop,
                value=v["value"],
                owner=str(v["authority"]),
                source=k,
                valid_until=v["valid_until"] or c["as_of"],
                adopted=True,
            )
        )
        if (prop, cfg["compare"][prop], *cfg["scope"]) not in current:
            gap(prop, "no comparable current observation")
    for k, ids in current.items():
        ref = [
            f
            for f in auth
            if f["property"] == k[0]
            and cfg["compare"][k[0]] == k[1]
            and tuple(k[2:]) == tuple(cfg["scope"])
        ]
        values = {digest(bank[i]["record"]["value"]) for i in ids}
        if len(values) > 1 or (ref and digest(ref[0]["value"]) not in values):
            book["discrepancies"].append(
                dict(
                    property=k[0],
                    unit=k[1],
                    scope=k[2:],
                    evidence=ids,
                    internal=[f["source"] for f in ref],
                )
            )
    for kind in cfg.get("expected", []):
        if not any(bank[i]["current"] for i in groups[kind]):
            gap(kind, "no resolved observation")
    missing = sorted(planned.keys() - answers.keys())
    for i in missing:
        gap(i, "missing panel slot")
    book["channels"] = []
    for kind, fields in {
        "post": ["channel"],
        "social": ["channel"],
        "geography": ["area"],
        "institution": ["property"],
        "directory": ["status"],
        "review": ["theme"],
        "search": ["engine", "query"],
    }.items():
        buckets = defaultdict(list)
        for i in groups[kind]:
            z = bank[i]
            x = z["record"]
            if z["current"]:
                buckets[(*scope(x), *(x.get(f) for f in fields))].append(i)
        for coordinates, items in buckets.items():
            values = [bank[i]["record"] for i in items]
            ratings = [v["rating"] for v in values if "rating" in v]
            ranks = [v["rank"] for v in values if "rank" in v]
            book["channels"].append(
                dict(
                    kind=kind,
                    scope=coordinates[:3],
                    by=dict(zip(fields, coordinates[3:])),
                    count=len(items),
                    rating_counts=dict(Counter(map(str, ratings))),
                    best_observed_rank=min(ranks, default=None),
                    evidence=items,
                )
            )
    book["visibility"] = dict(
        planned=len(planned),
        observed=len(answers),
        missing=missing,
        search_samples=len(groups["search"]),
    )
    book["access"] = dict(Counter(x["outcome"] for x in book["journeys"]))
    book["availability"] = [
        dict(source=i, state=bank[i]["record"].get("status", "unknown"))
        for i in groups["offer"] + groups["page"]
        if bank[i]["current"]
    ]
    book["groups"] = {k: groups[k] for k in KINDS}
    base = dict(subject=c["venture"] + "/" + subject, as_of=c["as_of"])
    jobs = {
        "P2.search-context": (
            dict(**base, ttl_days=ttl, website=pages, authoritative=auth),
            proofs,
            refs,
        ),
        "R5.editorial-authority": (
            dict(**base, ttl_days=ttl, placements=list(links.values())),
            [i for v in links.values() for i in v["evidence"]],
            [],
        ),
        "M1.citation-panel": (
            dict(**base, panel=list(planned.values()), answers=list(answers.values())),
            [
                i
                for i in groups["answer"]
                if bank[i]["current"] and bank[i]["record"]["slot"] in answers
            ],
            [],
        ),
    }
    return book, jobs


def contribute(c, r, units):
    book, jobs = reconstruct(c, r, units)
    r["presence"] = book
    book["products"] = {}
    roots = {v["id"]: v for v in c["roots"]}
    for op, rule in c["presence"].get("outputs", {}).items():
        data, keys, internal = jobs[op]
        owner = rule["recipient"]
        prop = rule["property"]
        check(
            owner
            == {
                "P2.search-context": "product-marketing",
                "M1.citation-panel": "marketing-scientist",
                "R5.editorial-authority": "distribution",
            }[op],
            "operation owner",
        )
        evidence = [
            w for key in sorted(keys) for w in book["observations"][key]["proof"]
        ]
        if (
            not evidence
            or any(
                owner not in roots[w["source"].split("/")[0]]["for"]
                or "observation"
                not in roots[w["source"].split("/")[0]]["allow"].get(prop, [])
                for w in evidence
            )
            or any(owner not in r["claims"][k]["audience"] for k in internal)
        ):
            book["gaps"].append(
                dict(
                    source=op, reason="missing evidence or audience grant", owner=owner
                )
            )
            continue
        for k in internal:
            evidence += r["claims"][k]["evidence"]
        rec = dict(
            venture=c["venture"],
            subject=c["presence"]["subject"],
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
        r["claims"][key] = dict(**rec, evidence=evidence)
        book["products"][op] = dict(ref=key, recipient=owner, property=prop)
    for g in book["gaps"]:
        r["gaps"].append([g["source"], g["reason"]])


def index(b):
    return {
        k: digest([v["record"], v["identity"], v.get("current")])
        for k, v in b["observations"].items()
    }
