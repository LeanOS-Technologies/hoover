"""Read-only business evidence. A communication cannot by itself verify an external effect."""

import re
from collections import Counter, defaultdict

from messages import check, digest

SIGNALS = {
    "request": r"\b(please|could you|can you|would you|прошу|можете|potresti|puoi)\b",
    "offer": r"\b(offer|propose|proposal|proposition|collaborer|en parler|предлагаю|предложение|proposta)\b",
    "intent": r"\b(i will|we will|i.ll|we.ll|обещаю|сделаю|invierò)\b",
    "assent": r"\b(accepted|confirmed|agreed|approved|согласна|подтверждаю|approvato)\b",
    "qualification": r"\b(if|unless|subject to|pending|not|decline|cancel|если|не|отмена|non|solo se)\b",
    "time": r"\b(deadline|due|by|before|до|срок|entro)\b",
    "reported-action": r"\b(sent|paid|completed|signed|отправлено|оплачено|firmato)\b",
}


def signals(text):
    for i, line in enumerate(text.splitlines(), 1):
        tags = [k for k, v in SIGNALS.items() if re.search(v, line, re.I)]
        if tags:
            yield dict(line=i, tags=tags)


def identity(r):
    return digest(
        [
            r["author"],
            r["to"],
            r["subject"],
            r["sent"],
            r["text"],
            r["quoted"],
            r["attachments"],
        ]
    )


class Ledger:
    def __init__(self, provider, scope, route, aliases=()):
        check(
            provider in ("gmail", "outlook", "linkedin") and scope.strip(),
            "missing binding",
        )
        self.binding = [provider, scope, route]
        self.mail = {}
        self.conversations = {}
        self.locations = defaultdict(list)
        self.gaps = []
        self.duplicates = 0
        self.aliases = {s.lower() for s in aliases}

    def gap(self, key, reason):
        self.gaps.append([str(key), reason])

    def add(self, r, location=None):
        anchor = digest([*self.binding[:2], r["id"]])
        h = digest(r)
        if location:
            self.locations[anchor].append(location)
        slot = self.mail.setdefault(anchor, {})
        if h in slot:
            self.duplicates += 1
            return
        if slot:
            self.gap(anchor, "multiple representations, review")
        slot[h] = r

    def finish(self, prior=None, claims=None):
        prior = prior or {}
        check(not prior or self.binding == prior["binding"], "different scope or route")
        index = defaultdict(set)
        threads = defaultdict(list)
        people = defaultdict(set)
        rows = []
        by = {}
        edges = []
        leads = []
        assets = []
        gaps = list(self.gaps)
        for a, versions in self.mail.items():
            for h, r in versions.items():
                row = dict(**r, anchor=a, digest=h, disputed=len(versions) > 1)
                rows.append(row)
                if row["disputed"]:
                    continue
                by[a] = row
                if r["internet_id"]:
                    index[r["internet_id"]].add(a)
                if r["thread"]:
                    threads[r["thread"]].append(a)
                for gap in r["gaps"]:
                    gaps.append([a, gap])
                for f in r["attachments"]:
                    assets.append(dict(f, anchor=a))
                for role in ("author", "sender", "to", "cc", "reply_to"):
                    for person in r[role]:
                        people[person].add((a, role))
                if not r["draft"] and not r["automatic"]:
                    leads.extend(dict(v, anchor=a) for v in signals(r["text"]))
        parent = {}
        copies = []
        for keys in index.values():
            if len(keys) > 1:
                groups = {identity(by[a]) for a in keys}
                copies.append(
                    dict(
                        anchors=sorted(keys),
                        status="possible-copy"
                        if len(groups) == 1
                        else "different-content",
                    )
                )
        for a, r in by.items():
            targets = r["in_reply_to"] or r["references"][-1:]
            if not targets:
                continue
            matches = index.get(targets[0], set())
            if len(targets) != 1 or len(matches) != 1:
                gaps.append([a, "missing or ambiguous reply parent"])
                continue
            b = next(iter(matches))
            if b == a:
                gaps.append([a, "self reference"])
                continue
            rel = "reply" if r["in_reply_to"] else "reference-candidate"
            if rel == "reply":
                parent[a] = b
            edges.append([a, rel, b])
        seen = set()
        for a in parent:
            path = set()
            while a in parent and a not in seen:
                if a in path:
                    gaps.append([a, "reply cycle"])
                    break
                path.add(a)
                a = parent[a]
            seen.update(path)
        tkey = lambda a: (by[a]["timestamp"] or "~", a)
        if self.binding[0] == "linkedin":
            # Displayed order is the only order. Dates carry no offset.
            place = {a: i for i, a in enumerate(self.mail)}
            tkey = lambda a: (place[a], a)
        for keys in threads.values():
            keys.sort(key=tkey)
        adjacent = defaultdict(set)
        for a, b in parent.items():
            adjacent[a].add(b)
            adjacent[b].add(a)
        chains = []
        visited = set()
        for a in sorted(by):
            if a in visited:
                continue
            stack = [a]
            chain = []
            while stack:
                b = stack.pop()
                if b in visited:
                    continue
                visited.add(b)
                chain.append(b)
                stack.extend(adjacent[b] - visited)
            chains.append(sorted(chain, key=tkey))
        relationships = []
        for person, items in people.items():
            keys = sorted(set(a for a, _ in items), key=tkey)
            relationships.append(
                dict(
                    address=person,
                    roles=dict(Counter(k for _, k in items)),
                    messages=len(keys),
                    first=keys[0],
                    last=keys[-1],
                    self_alias=person in self.aliases,
                )
            )
        records, review = assertions(by, claims or [])
        state = {a: digest(sorted(v)) for a, v in self.mail.items()}
        old = prior.get("seen", {})
        delta = dict(
            added=sorted(state.keys() - old.keys()),
            changed=sorted(a for a in state.keys() & old.keys() if state[a] != old[a]),
            unobserved=sorted(old.keys() - state.keys()),
        )
        extra = {}
        if self.binding[0] == "linkedin":
            extra["conversations"] = self.conversations
        return dict(
            **extra,
            binding=self.binding,
            messages=rows,
            locations=self.locations,
            reply_components=chains,
            threads=threads,
            edges=edges,
            relationships=relationships,
            assets=assets,
            leads=leads,
            records=records,
            review=review,
            copies=copies,
            gaps=gaps,
            duplicates=self.duplicates,
            account_total=None,
            delta=delta,
            progress=dict(binding=self.binding, seen={**old, **state}),
        )


def assertions(by, claims):
    rows = []
    seen = set()
    groups = defaultdict(list)
    review = []
    for c in claims:
        check(
            all(
                isinstance(c.get(k), str) and c[k].strip()
                for k in (
                    "id",
                    "anchor",
                    "digest",
                    "quote",
                    "subject",
                    "property",
                    "value",
                    "status",
                    "actor",
                    "authority",
                    "interval",
                    "condition",
                    "owner",
                    "next",
                )
            ),
            "incomplete assertion",
        )
        r = by.get(c["anchor"])
        status = c["status"]
        check(
            r
            and r["digest"] == c["digest"]
            and c["quote"] in r["text"]
            and c["id"] not in seen,
            "invalid passage, quote, identity or digest",
        )
        check(
            status
            in (
                "request",
                "proposal",
                "intent",
                "acceptance-candidate",
                "commitment-candidate",
                "amendment",
                "rejection",
                "cancellation",
                "reported-action",
                "acknowledgment",
                "reaction",
                "gap",
                "conflict",
                "draft",
            ),
            "unsupported disposition",
        )
        check(not r["draft"] or status == "draft", "draft is not sent")
        if status in (
            "acceptance-candidate",
            "commitment-candidate",
            "amendment",
            "cancellation",
        ):
            check(
                not re.fullmatch(
                    r"(?i)(received|thank you|thanks|noted|got it|ok|принято|получено|ricevuto)[.! ]*",
                    c["quote"].strip(),
                ),
                "receipt only",
            )
            check(
                not r["automatic"]
                and [c["actor"].lower()] == [x.lower() for x in r["author"]]
                and c["authority"].strip().lower()
                not in ("unknown", "unverified", "none", "n/a"),
                "check speaker and authority",
            )
            check(
                c.get("basis") in by
                and c["basis"] != c["anchor"]
                and not by[c["basis"]]["draft"],
                "missing distinct terms",
            )
            check(
                c.get("terms")
                and c["terms"] in by[c["basis"]]["text"]
                and c.get("basis_digest") == by[c["basis"]]["digest"],
                "invalid terms",
            )
        seen.add(c["id"])
        row = dict(c, kind="report", thread=r["thread"], message=r["id"], adopted=False)
        groups[c["subject"], c["property"], c["interval"]].append(row)
        rows.append(row)
    for group in groups.values():
        if (
            len({x["value"] for x in group}) > 1
            or len({x["status"] for x in group}) > 1
        ):
            review.append([x["id"] for x in group])
    return rows, review
