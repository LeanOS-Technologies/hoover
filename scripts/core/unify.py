"""Reader projections for H3/H9. Host mappings are trusted, reader records are data."""

from collections import defaultdict

from sources import check, digest, parse, plain, read


def capture(folder, spec, rows, proof):
    def load(name):
        proof[name + ".json"] = read(plain(folder / (name + ".json")), 128 * 1024**2)
        return parse(proof[name + ".json"])

    proof["READY"] = read(folder / "READY", 128)
    ready = proof["READY"].decode()
    family = spec["family"]
    binding = spec["binding"]
    check(family in ("sessions", "workspaces", "communications"), "reader type")
    if family != "sessions":
        check(
            len(binding) == 3
            and binding[0]
            in (
                ("confluence", "notion")
                if family == "workspaces"
                else ("gmail", "outlook", "linkedin")
            ),
            "unexpected provider",
        )
    check(digest(rows) == spec["reviewed"], "changed review")
    if family == "sessions":
        inv = load("inventory")
        check(ready == digest(inv) and binding == [inv["scope"]], "foreign inventory")
        events = load("evidence")
        objects = {e["anchor"]: e for e in events}
        check(len(objects) == len(events), "ambiguous session anchors")
        issues = [
            *inv["not_found"],
            *[k for k, t in inv["threads"].items() if t["issues"]],
        ]
    else:
        data = load("result")
        check(
            ready == digest(data)
            and binding == data["binding"]
            and rows == data["records"],
            "foreign or changed result",
        )
        objects = (
            data["nodes"]
            if family == "workspaces"
            else {e["anchor"]: e for e in data["messages"]}
        )
        issues = data["gaps"] + data.get("pending", []) + data.get("unresolved", [])
    if family == "communications":
        from collections import Counter

        mail_counts = Counter(e["anchor"] for e in data["messages"])
        check(all(mail_counts[row["anchor"]] == 1 for row in rows), "ambiguous email")
    seen = set()
    out = []
    for r in rows:
        check(
            r["id"] not in seen and r["kind"] == "report" and not r.get("adopted"),
            "identity or authority",
        )
        seen.add(r["id"])
        key = r["key"] if family == "workspaces" else r["anchor"]
        e = objects[key]
        check(
            not e.get("variants")
            and not e.get("disputed")
            and r["quote"].strip()
            and r["quote"] in e["text"],
            "witness",
        )
        if family == "sessions":
            h = digest({k: v for k, v in e.items() if k not in ("digest", "anchor")})
            check(
                key in inv["threads"][e["thread"]]["turns"]
                and e["scope"] == binding[0]
                and r["speaker"] == e["speaker"]
                and r["thread"] == e["thread"]
                and r["message"] == e["message"],
                "speaker",
            )
            check(r["status"] != "user-decision" or e["speaker"] == "user", "authority")
        elif family == "workspaces":
            h = digest(
                [*binding[:2], key, {k: v for k, v in e.items() if k != "digest"}]
            )
        else:
            h = digest(
                {
                    k: v
                    for k, v in e.items()
                    if k not in ("anchor", "digest", "disputed")
                }
            )
            check(
                r["message"] == e["id"]
                and r["thread"] == e["thread"]
                and key == digest([*binding[:2], e["id"]]),
                "message",
            )
            if r["status"] in (
                "acceptance-candidate",
                "commitment-candidate",
                "amendment",
                "cancellation",
            ):
                other = objects[r["basis"]]
                check(
                    not e["automatic"]
                    and not e["draft"]
                    and not other["draft"]
                    and not other["disputed"]
                    and other["anchor"] != key
                    and r["terms"] in other["text"]
                    and r["basis_digest"] == other["digest"],
                    "invalid basis",
                )
        check(h == e["digest"] == r["digest"], "changed passage")
        out.append((r, key))
    return out, len(issues)


def attach(c, base, units, cov, claims, gaps, left, collector):
    review = {}
    feeds = set()
    consumed = set()
    for root in c["roots"]:
        if "reader" not in root:
            continue
        spec = root["reader"]
        loc = root["id"] + "/records.json"
        family = spec["family"]
        binding = spec["binding"]
        scope = [family, binding[:1] if family == "sessions" else binding[:2]]
        key = digest(scope)
        check(key not in feeds, "combine same-account captures in their reader first")
        feeds.add(key)
        table = units.get(loc)
        if table is None:
            gaps.append([loc, "unavailable capture"])
            continue
        try:
            proof = {}
            pairs, issues = capture(
                base / root["path"], spec, list(table.values()), proof
            )
            if collector is not None:
                collector.captures[root["id"]] = proof
        except (ValueError, KeyError, OSError, TypeError, IndexError, AttributeError):
            gaps.append([loc, "invalid, stale or unreviewed capture"])
            continue
        if issues:
            gaps.append([loc, "source coverage incomplete", issues])
        if not pairs:
            gaps.append([loc, "no reviewed records"])
        for (at, _), (row, anchor) in zip(table.items(), pairs):
            matches = [
                m
                for m in spec["map"]
                if (m["property"], m["status"]) == (row["property"], row["status"])
            ]
            if len(matches) != 1:
                gaps.append([loc, at, "missing or ambiguous disposition mapping"])
                continue
            m = matches[0]
            prop = m["target"]
            check(set(m["for"]) <= set(root["for"]), "reader audience")
            check(root["allow"].get(prop) == ["report"], "reader authority")
            check(
                all(
                    isinstance(row[k], str) and row[k].strip()
                    for k in ("subject", "property", "id", "value", "status")
                ),
                "invalid record",
            )
            term = m.get("terms", {}).get(row["id"], m)
            a, b = term.get("from"), term.get("until")
            from model import stamp

            check(not (a and b) or stamp(a) < stamp(b), "bad term")
            blocked = row["status"] in (
                "rejected",
                "superseded",
                "rejection",
                "draft",
                "gap",
                "conflict",
                "open-question",
            )
            current = (not a or stamp(a) <= stamp(c["as_of"])) and (
                not b or stamp(c["as_of"]) < stamp(b)
            )
            occ = digest([c["venture"], scope, anchor, row["id"]])
            witness = dict(
                source=loc,
                at=at,
                digest=cov[loc]["digest"],
                mapping=digest(m),
                reader=family,
                binding=binding,
                anchor=anchor,
                passage_digest=row["digest"],
                record=row["id"],
                status=row["status"],
                quote=row["quote"],
                context={
                    k: row[k]
                    for k in (
                        "interval",
                        "condition",
                        "authority",
                        "owner",
                        "next",
                        "actor",
                        "speaker",
                        "basis",
                        "basis_digest",
                        "terms",
                    )
                    if k in row
                },
            )
            rec = dict(
                venture=c["venture"],
                subject=row["subject"],
                property=prop,
                value=row["value"],
                unit=m.get("unit"),
                kind="report",
                occurrence=occ,
                valid_from=a,
                valid_until=b,
                active=current and not blocked,
                authority=None,
                audience=sorted(set(root["for"]) & set(m["for"])),
                disposition=row["status"],
            )
            ref = digest(rec)
            claims[ref] = dict(**rec, evidence=[witness])
            consumed.add((loc, at))
            if blocked:
                gaps.append([loc, at, row["status"]])
            review[occ] = dict(ref=ref, proof=digest(witness), origin=scope)
    left[:] = [x for x in left if tuple(x) not in consumed]
    return review


def reconcile(claims):
    groups = defaultdict(list)
    review = []
    for ref, x in claims.items():
        if x["active"] and x["resolved"]:
            groups[x["resolved"], x["property"]].append(ref)
    for (s, p), refs in groups.items():
        if not any("disposition" in claims[k] for k in refs):
            continue
        by = defaultdict(list)
        quotes = defaultdict(set)
        for k in refs:
            for witness in claims[k]["evidence"]:
                if witness.get("quote"):
                    quotes[digest(" ".join(witness["quote"].split()))].add(k)
        for k in refs:
            by[digest([claims[k]["unit"], claims[k]["value"]])].append(k)
        review.append(
            dict(
                subject=s,
                property=p,
                groups=[sorted(v) for _, v in sorted(by.items())],
                state="competing-values"
                if len(by) > 1
                else "shared-value"
                if len(refs) > 1
                else "single",
                possible_copies=[
                    sorted(v) for _, v in sorted(quotes.items()) if len(v) > 1
                ],
                independence="unverified",
                authority="owner-review",
            )
        )
    return review
