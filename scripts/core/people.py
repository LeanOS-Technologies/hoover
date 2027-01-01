"""Join reviewed conversations into relationships. The agent judges meaning, this checks it."""

import csv
import io
import re
import zipfile
from collections import defaultdict
from datetime import date

from sources import check, digest, parse, plain, read

CHANNELS = dict(linkedin="LinkedIn", gmail="Email", outlook="Email")
ABOUT = dict(
    reason="Why you are talking", offer="You offered", need="They need"
)
KINDS = ("question", "promise", "objection")
TURNS = dict(
    owner="Your turn",
    person="Their turn",
    both="Both of you",
    nobody="Nothing open",
    closed="Closed",
    unknown="Not known, part of the conversation was not read",
)
HEAD = [
    "Name", "Role", "Company", "Channels", "Last message", "Turn", "Next step",
    "Page",
]
RECEIPT = r"(?i)(received|thank you|thanks|many thanks|noted|got it|спасибо|получено|grazie|ricevuto)[\s.!]*"
MONTHS = "January February March April May June July August September October November December".split()


def say(day):
    if not day:
        return "date not shown"
    d = date.fromisoformat(day)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def unsay(words):
    if words == "date not shown":
        return None
    d, m, y = words.split()
    return date(int(y), MONTHS.index(m) + 1, int(d)).isoformat()


def address(key):
    return key.replace("linkedin:", "linkedin.com/in/", 1)


def keyed(words):
    return words.replace("linkedin.com/in/", "linkedin:", 1)


def load_captures(folders):
    """Verified reader results, merged into one message index with displayed order."""
    messages, threads = {}, {}
    for folder in folders:
        folder = plain(folder)
        data = parse(read(folder / "result.json", 128 * 1024**2))
        check(
            read(folder / "READY", 128).decode() == digest(data), "changed capture"
        )
        provider, account = data["binding"][:2]
        check(provider in CHANNELS, "unsupported channel")
        gaps = defaultdict(list)
        for k, why in data["gaps"]:
            gaps[k].append(why)
        rows = {m["anchor"]: m for m in data["messages"] if not m["disputed"]}
        disputed = {m["thread"] for m in data["messages"] if m["disputed"]}
        broken = bool(data.get("pending")) or any(
            k in gaps for k in ("thread", "message", "list")
        )
        for k, anchors in data["threads"].items():
            own = data.get("conversations", {}).get(k)
            if own:
                whole = own["end"] and own["continuous"]
            else:
                whole = not broken and k not in gaps
            title = own["title"] if own else rows[anchors[0]]["subject"]
            t = (provider, account, k)
            check(t not in threads, "combine captures of one conversation first")
            threads[t] = dict(
                channel=CHANNELS[provider],
                title=title or "No subject",
                whole=whole and k not in disputed,
                start=own["start"] if own else True,
                anchors=[a for a in anchors if not rows[a]["draft"]],
            )
            for n, a in enumerate(anchors):
                m = rows[a]
                messages[a] = dict(
                    m,
                    place=(t, n),
                    channel=CHANNELS[provider],
                    day=m.get("day") or (m["timestamp"] or "")[:10] or None,
                )
    return messages, threads


def load_previous(source, business, clean):
    """The previous business folder or ZIP, read as text."""
    if not source:
        return {}, []
    pages, table = {}, []
    if source.is_dir():
        base = source / "venture" / business
        base = base if base.is_dir() else source
        found = {
            p.name: read(p, 4000000).decode("utf-8-sig")
            for p in sorted((base / "People").glob("*"))
            if p.suffix in (".md", ".csv") and p.is_file() and not p.is_symlink()
        }
    else:
        prefix = f"venture/{business}/People/"
        with zipfile.ZipFile(source) as z:
            members = [i for i in z.infolist() if i.filename.startswith(prefix)]
            check(sum(i.file_size for i in members) < 64 * 1024**2, "previous size")
            found = {
                i.filename[len(prefix) :]: z.read(i).decode("utf-8-sig")
                for i in members
                if i.filename.endswith((".md", ".csv"))
            }
    check("People.csv" in found, "No people in the previous folder")
    table = [
        {k: v[1:] if re.match(r"'[=+@-]", v) else v for k, v in row.items()}
        for row in csv.DictReader(io.StringIO(found["People.csv"]))
    ]
    for row in table:
        body = found.get(row["Page"])
        check(body and body.startswith("# "), "Missing page: " + row["Page"])
        sections, now = defaultdict(list), "Who"
        for line in body.splitlines()[1:]:
            line = line.strip()
            if line.startswith("## "):
                now = clean(line[3:])
            elif line and not line.startswith("[Back to overview]"):
                sections[now].append(clean(line))
        pages[row["Page"]] = dict(
            title=clean(body.splitlines()[0][2:]), sections=sections, row=row
        )
    return pages, table


def entry(line):
    m = re.fullmatch(
        r"(Your|Their) (question|promise|objection) · ([^·]+) · ([^·]+) · “(.+)”", line
    )
    check(m, "Restate this open item as Hoover wrote it: " + line)
    return dict(
        by="owner" if m[1] == "Your" else "person",
        kind=m[2], day=unsay(m[3]), channel=m[4], quote=m[5], place=None,
    )


def turn(items, closed, whole):
    if not whole:
        return "unknown"
    if closed:
        return "closed"
    waits = set()
    for i in items:
        # A question or objection waits for the other side, a promise for its author.
        mine = (i["by"] == "owner") == (i["kind"] == "promise")
        waits.add("owner" if mine else "person")
    return "both" if len(waits) == 2 else waits.pop() if waits else "nobody"


def later(b, a):
    if a["place"] and b["place"] and a["place"][0] == b["place"][0]:
        return b["place"][1] > a["place"][1]
    check(a["day"] and b["day"], "Cannot tell which message came first")
    return b["day"] >= a["day"]


def relate(messages, threads, notes, previous, clean):
    owner = set(notes["owner"])
    check(owner, "Name the owner's own addresses")

    def cite(ref, authors=None):
        m = messages.get(ref.get("anchor"))
        q = ref.get("quote", "")
        check(
            m and not m["draft"] and q.strip() and q in m["text"],
            "Quote does not match its message: " + q[:80],
        )
        check(
            authors is None or set(m["author"]) & authors,
            "Written by someone else: " + q[:80],
        )
        return dict(
            quote=clean(q), day=m["day"], channel=m["channel"], place=m["place"],
            by="owner" if set(m["author"]) & owner else "person", m=m,
        )

    known = {}
    for name, p in previous.items():
        for line in p["sections"]["Contact"]:
            known[keyed(line)] = name
    used, taken, result = {}, set(), []
    for n in notes["people"]:
        keys = set(n["keys"])
        check(keys and not keys & owner, "Give each person their own address")
        for k in keys:
            check(k not in used, "One address belongs to two people: " + k)
            used[k] = n["name"]
        old = {known[k] for k in keys if k in known}
        check(len(old) < 2, "Two earlier pages for one person: " + n["name"])
        page = old.pop() if old else None
        past = previous.get(page)
        prior = {k for k, v in known.items() if past and v == page}
        for k in prior - keys:
            used[k] = n["name"]
        keys |= prior
        # Every address must be connected to the others by a stated reason.
        group = {k: k for k in keys}

        def root(k):
            while group[k] != k:
                k = group[k]
            return k

        for k in prior:
            group[root(k)] = root(min(prior))
        because = list(past["sections"]["Same person because"]) if past else []
        for j in n.get("joins", []):
            a, b = j["keys"]
            check({a, b} <= keys, "Join uses another person's address")
            names = f"{address(a)} and {address(b)}"
            if j["basis"] == "given":
                r = cite(j, keys)
                target = b if a in r["m"]["author"] else a
                check(
                    target.split(":", 1)[-1].lower() in r["quote"].lower(),
                    "The quote does not give the other address",
                )
                why = f"given in {r['channel']} on {say(r['day'])}"
            elif j["basis"] == "profile":
                check(
                    any(
                        k.split(":", 1)[-1].lower() in j["quote"].lower()
                        for k in (a, b)
                    ),
                    "The profile text does not show the address",
                )
                why = "shown on the profile"
            else:
                check(j["basis"] == "owner", "A shared name does not join people")
                why = "confirmed by you"
            line = clean(f"{names} · {why}")
            if line not in because:
                because.append(line)
            group[root(a)] = root(b)
        check(
            len({root(k) for k in keys}) == 1,
            "Say why these addresses are one person: " + n["name"],
        )
        mine = [
            t for t, v in threads.items()
            if any(
                set(messages[a]["author"] + messages[a]["to"]) & keys
                for a in v["anchors"]
            )
        ]
        exchanged = [
            messages[a] for t in mine for a in threads[t]["anchors"]
            if set(messages[a]["author"]) & keys
            or set(messages[a]["author"]) & owner
            and set(messages[a]["to"] + messages[a]["cc"]) & keys
        ]
        items = [entry(x) for x in past["sections"]["Open"]] if past else []
        items = [dict(i, name=n["name"]) for i in items]
        settled = []

        def settle(item, ref):
            r = cite(ref, keys | owner)
            check(later(r, item), "The closing message is not later")
            check(not re.fullmatch(RECEIPT, r["quote"].strip()), "Thanks closes nothing")
            if item["kind"] == "question":
                check(r["by"] != item["by"], "The asker cannot answer")
            if item["kind"] == "objection":
                check(r["by"] == item["by"], "Only the objector can resolve it")
            settled.append(f"{line_of(item)} · closed {say(r['day'])}, “{r['quote']}”")

        for c in n.get("closes", []):
            hit = [i for i in items if i["quote"] == clean(c["open"])]
            check(len(hit) == 1, "No such earlier open item: " + c["open"][:80])
            settle(hit[0], c)
            items.remove(hit[0])
        for i in n.get("items", []):
            check(i["kind"] in KINDS, "Unknown open item")
            r = dict(cite(i, keys | owner), kind=i["kind"])
            check(r["m"] in exchanged, "Not said between you and " + n["name"])
            if any(
                (x["kind"], x["quote"], x["by"]) == (r["kind"], r["quote"], r["by"])
                for x in items
            ):
                continue
            if i.get("closed"):
                settle(r, i["closed"])
            else:
                items.append(r)
        # A continued conversation must reach back to the last message read before.
        for t in mine:
            v = threads[t]
            start = clean(f"{v['channel']} · {v['title']}") + " · "
            marks_ = [x for x in (past["sections"]["Read up to"] if past else []) if x.startswith(start)]
            if marks_ and not v["start"]:
                tail = marks_[0].rsplit(" · ", 1)[1][1:-1]
                if not any(
                    (clean(messages[a]["text"])[:120] or "attachment").replace(" · ", " ") == tail
                    for a in v["anchors"]
                ):
                    v["whole"] = False
        ended = bool(n.get("ended")) and cite(n["ended"], keys)
        if not mine and past:
            state = next(k for k, v in TURNS.items() if v == past["row"]["Turn"])
            if state not in ("closed", "unknown") or ended:
                state = turn(items, ended, True)
        else:
            state = turn(items, ended, all(threads[t]["whole"] for t in mine))
        about = {}
        for k, title in ABOUT.items():
            if n.get(k):
                r = cite(n[k], owner if k == "offer" else keys if k == "need" else None)
                about[title] = (
                    f"{title} · {clean(n[k]['text'])} · {r['channel']}, "
                    f"{say(r['day'])}, “{r['quote']}”"
                )
            elif past:
                for x in past["sections"]["What this is about"]:
                    if x.startswith(title + " · "):
                        about[title] = x
        story = list(past["sections"]["Story"]) if past else []
        for s in sorted(
            (dict(cite(s, keys | owner), note=s.get("note", "")) for s in n.get("story", [])),
            key=lambda r: (r["day"] or "9", str(r["place"][0]), r["place"][1]),
        ):
            who = "You" if s["by"] == "owner" else n["name"]
            x = f"{say(s['day'])}, {s['channel']} · {clean(who)}: “{s['quote']}”"
            x += " · " + clean(s["note"]) if s["note"] else ""
            if x not in story:
                story.append(x)
        story += [x for x in settled if x not in story]
        reading = []
        for x in n.get("reading", []):
            r = cite(x)
            reading.append(
                f"{clean(x['text'])} · from {r['channel']}, {say(r['day'])}, “{r['quote']}”"
            )
        reading = reading or (list(past["sections"]["Hoover’s reading"]) if past else [])
        marks = {}
        for x in past["sections"]["Read up to"] if past else []:
            marks[x.rsplit(" · ", 2)[0]] = x
        for t in mine:
            v = threads[t]
            if not v["anchors"]:
                continue
            m = messages[v["anchors"][-1]]
            label = clean(f"{v['channel']} · {v['title']}")
            tail = clean(m["text"])[:120] or "attachment"
            marks[label] = f"{label} · {say(m['day'])} · “{tail.replace(' · ', ' ')}”"
        channels = {m["channel"] for m in exchanged}
        if past:
            channels |= set(past["row"]["Channels"].split(", "))
        days = [m["day"] for m in exchanged if m["day"]]
        days += [past["row"]["Last message"]] if past and past["row"]["Last message"] else []
        if page:
            taken.add(page)
        fact = lambda k: clean(n.get(k) or (past["row"][k.capitalize()] if past else ""))
        result.append(
            dict(
                page=page, name=clean(n["name"]), role=fact("role"),
                company=fact("company"), channels=sorted(channels - {""}),
                last=max(days, default=""), turn=state, items=items, about=about,
                next=clean(n.get("next") or ""), story=story, reading=reading,
                keys=sorted(keys), because=because, marks=list(marks.values()),
                corrections=list(past["sections"]["Your corrections"]) if past else [],
                changed="new" if not past else "updated",
            )
        )
    strays = defaultdict(set)
    for t, v in threads.items():
        for a in v["anchors"]:
            for k in messages[a]["author"]:
                if k not in used and k not in owner:
                    strays[t].add(address(k))
    return result, [k for k in previous if k not in taken], strays


def count(n):
    return "1 person" if n == 1 else f"{n} people"


def line_of(i):
    side = "Your" if i["by"] == "owner" else "Their"
    return f"{side} {i['kind']} · {say(i['day'])} · {i['channel']} · “{i['quote']}”"


def write(book, captures, notes, previous, business, today, clean, slug):
    messages, threads = load_captures(captures)
    clean_ = lambda s: clean(s).replace("！", "!").replace("“", '"').replace("”", '"')
    tidy = lambda s: clean(s).replace("！", "!")
    pages, _ = load_previous(previous, business, tidy)
    people, same, strays = relate(messages, threads, notes, pages, clean_)
    for name in pages:
        book.names.add(("People/" + name).casefold())
    rows = []

    def put(name, title, lines):
        # Earlier pages keep their name, so links and corrections stay in place.
        book.pages["People/" + name] = [title, lines]

    for p in people:
        name = p["page"] or book.unique(f"People/{slug(p['name'])}.md")[7:]
        who = ", ".join(x for x in (p["role"], p["company"]) if x)
        lines = [who] if who else []
        lines += ["## Now", TURNS[p["turn"]]]
        if p["last"]:
            lines.append("Last message " + say(p["last"]))
        if p["next"]:
            lines.append("Suggested next step · " + p["next"])
        for title, body in [
            ("Open", [line_of(i) for i in p["items"]]),
            ("What this is about", [p["about"][t] for t in ABOUT.values() if t in p["about"]]),
            ("Story", p["story"]),
            ("Hoover’s reading", p["reading"]),
            ("Your corrections", p["corrections"]),
            ("Contact", [address(k) for k in p["keys"]]),
            ("Same person because", p["because"]),
            ("Read up to", p["marks"]),
        ]:
            if body:
                lines += ["## " + title] + body
        put(name, p["name"], lines)
        rows.append(
            dict(zip(HEAD, [
                p["name"], p["role"], p["company"], ", ".join(p["channels"]),
                p["last"], TURNS[p["turn"]], p["next"], name,
            ]), changed=p["changed"], items=p["items"])
        )
    for name in same:
        old = pages[name]
        lines = list(old["sections"]["Who"])
        for title, body in old["sections"].items():
            if title != "Who" and body:
                lines += ["## " + title] + body
        put(name, old["title"], lines)
        rows.append(
            dict(old["row"], changed="", items=[entry(x) for x in old["sections"]["Open"]])
        )
    rows.sort(key=lambda r: (list(TURNS.values()).index(r["Turn"]), r["Last message"] or "9", r["Name"]))

    def brief(r):
        s = f"[{r['Name']}]({r['Page']})"
        if r["Company"]:
            s += ", " + r["Company"]
        if r["Last message"]:
            n = (date.fromisoformat(today) - date.fromisoformat(r["Last message"])).days
            s += f" · last message {say(r['Last message'])}, " + (
                "today" if n == 0 else "1 day ago" if n == 1 else f"{n} days ago"
            )
        return s + (" · " + r["Next step"] if r["Next step"] else "")

    view = []
    changed = [r for r in rows if r["changed"]]
    if pages and changed:
        view += ["## What changed"] + [f"{brief(r)} · {r['changed']}" for r in changed]
    for state in TURNS.values():
        group = [brief(r) for r in rows if r["Turn"] == state]
        if group:
            view += ["## " + state] + group
    themes = []
    for t in notes.get("themes", []):
        check(t["anchors"], "Name the messages behind a theme")
        for a in t["anchors"]:
            check(a in messages, "Theme without its message")
        n = len({tuple(messages[a]["author"]) for a in t["anchors"]})
        themes.append(f"{clean_(t['text'])} · {count(n)}")
    if themes:
        view += ["## What people keep asking for"] + themes
    twins = defaultdict(list)
    for r in rows:
        if r["Company"]:
            twins[r["Name"].casefold(), r["Company"].casefold()].append(r)
    pairs = [
        f"{g[0]['Name']}, {g[0]['Company']} · "
        + " and ".join(f"[{r['Channels'] or 'page'}]({r['Page']})" for r in g)
        + " · same name and company, not joined"
        for g in twins.values() if len(g) > 1
    ]
    if pairs:
        view += ["## Possibly the same person"] + pairs
    view += ["To correct something, tell your AI, or write it on the person’s page under a heading named Your corrections."]
    read_ = ["## Read"]
    for t, v in sorted(threads.items(), key=str):
        state = "read to the end" if v["whole"] else "partly read"
        if not v["start"]:
            state += ", earlier messages not read"
        s = f"{v['channel']} · {clean_(v['title'])} · {len(v['anchors'])} messages, {state}"
        if strays.get(t):
            s += " · no page for " + ", ".join(map(clean_, sorted(strays[t])))
        read_.append(s)
    for state, title in [
        ("unread", "Unread, not opened"), ("unclear", "Unclear, tell Hoover whether to read"),
        ("left-out", "Left out"),
    ]:
        left = [x for x in notes.get("not_read", []) if x["state"] == state]
        if left:
            read_ += ["## " + title] + [
                " · ".join(clean_(x[k]) for k in ("channel", "name", "why") if x.get(k))
                for x in left
            ]
    check(
        all(x["state"] in ("unread", "unclear", "left-out") for x in notes.get("not_read", [])),
        "Unknown reason for not reading",
    )
    book.pages["People/Overview.md"] = ["People", view]
    book.pages["People/Conversations-read.md"] = ["Conversations read and not read", read_]
    book.table("People/People.csv", "People list", HEAD, [[r[k] for k in HEAD] for r in rows])
    waiting = [r for r in rows if r["Turn"] in (TURNS["owner"], TURNS["both"])]
    for r in waiting[:8]:
        book.start.append("Waiting for you · " + brief(r).replace("](", "](People/", 1))
    if len(waiting) > 8:
        book.start.append(f"Also waiting for you · {count(len(waiting) - 8)}. See [People](People/Overview.md)")
    owing = [r for r in rows if r["Turn"] == TURNS["person"]]
    if owing:
        book.start.append(f"Waiting for an answer from {count(len(owing))}. See [People](People/Overview.md)")
    if pages:
        book.start.append(f"Changed since the previous folder · {count(len(changed))}")
    book.start += ["Often asked · " + t for t in themes[:3]]
