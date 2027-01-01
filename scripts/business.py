"""Generate a private, human-readable business folder from authorised evidence."""

import argparse, csv, os, re, shutil, sys, tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from publish import publish, allowed as formats, opaque

sys.path.insert(0, str(Path(__file__).resolve().parent / "core"))
import people
from hoover import load, build, plain, allowed, check, FORMATS, overlaps, fingerprint


def text(val):
    s = " ".join(str(val or (0 if val == 0 else "")).split())
    s = re.sub(r"(?i)\.(jsonl?|sqlite)\b", "", s)
    s = opaque.sub("source record", s)
    s = re.sub(
        r"(?i)(?:bearer\s+|(?:token|password|secret|api.key)\s*[=:]\s*)\S+",
        "[private]",
        s,
    )
    return s.translate(
        str.maketrans({"[": "(", "]": ")", "<": "‹", ">": "›", "!": "！"})
    )


def label(s):
    return text(s).replace("_", " ").replace("-", " ")


def slug(s):
    s = re.sub(r"[^\w-]+", "-", text(s), flags=re.UNICODE).strip("-_")[:55]
    return s or "Record"


def safe_cell(v):
    v = text(v)
    return "'" + v if v.startswith(("=", "+", "-", "@")) else v


def source_plan(src, business, out):
    check(
        src.is_dir() and src.parent != src and not overlaps(src, out.parent),
        "Select a dedicated input and separate output directory",
    )
    now = datetime.now(timezone.utc)
    scope = dict(venture=business, actor="owner", purpose="private-review")
    root = dict(
        id="Records",
        path=str(src),
        formats=FORMATS,
        allow={},
        exclude=[
            "*.pem",
            "*.key",
            "*.env",
            "credentials*",
            "password*",
            "*secret*",
            "*token*",
            "*.sqlite",
        ],
        **{"for": []},
    )
    return dict(
        **scope,
        as_of=now.isoformat(),
        mode="export",
        mandate="private-folder",
        roots=[root],
        tables=[],
        routes={},
        tasks=[],
        strategy="standalone",
        grant=dict(
            **scope,
            start=now.isoformat(),
            end=(now + timedelta(hours=1)).isoformat(),
            roots=["Records"],
            recipients=[],
            inspect=True,
            exports=["portable"],
            output_root=str(out.parent),
        ),
    )


class Book:
    def __init__(self, folder):
        self.root = folder
        self.pages = {}
        self.start = []
        self.notes = []
        self.originals = []
        self.names = set()
        self.findings = []
        self.copies = {}

    def unique(self, name):
        p = Path(name)
        k = 1
        while name.casefold() in self.names:
            k += 1
            name = str(p.with_name(p.stem + "-" + str(k) + p.suffix))
        self.names.add(name.casefold())
        return name

    def page(self, path, title, lines):
        if not lines:
            return
        path = self.unique(path)
        self.pages[path] = [title, lines]

    def table(self, path, title, head, rows):
        if not rows:
            return
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("w", encoding="utf-8-sig", newline="") as stream:
            w = csv.writer(stream)
            w.writerow(head)
            for row in rows:
                w.writerow([safe_cell(v) for v in row])
        self.notes.append(f"[{title}]({path})")

    def finish(self, title, date):
        overview = [
            "# " + title,
            "Private review · " + text(date),
            "## What to check first",
        ] + list(dict.fromkeys(self.start))[:16]
        if not self.start:
            overview.append(
                "Only the supplied records were examined. See the source notes for limits."
            )
        overview += ["## Business records"]
        for name, (heading, lines) in self.pages.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            back = (
                "../" * (len(path.parts) - len(self.root.parts) - 1) + "Start-Here.md"
            )
            path.write_text(
                "\n\n".join(["# " + heading] + lines + [f"[Back to overview]({back})"])
                + "\n",
                encoding="utf8",
            )
            overview.append(f"[{heading}]({name})")
        overview += self.notes
        if self.originals:
            overview += ["## Original documents"] + self.originals
        (self.root / "Start-Here.md").write_text(
            "\n\n".join(overview) + "\n", encoding="utf8"
        )


ROWS = 500
ORDER = {"contradicted": 0, "confirmed": 1, "reported": 2, "outdated": 4, "not reviewed": 5, "not read": 6}
PRIVATE = re.compile("(?i)secret|token|key|password|digest|auth|phone|email|iban|passport|account")


def pieces(s, size=600):
    """Whole sentences up to the size, so a long paragraph stays readable and complete."""
    out = [""]
    for part in re.split(r"(?<=[.!?;])\s+", " ".join(s.split())):
        while len(part) > size:
            cut = part.rfind(" ", 0, size)
            cut = cut if cut > 0 else size
            out.append(part[:cut])
            part = part[cut:].strip()
        if out[-1] and len(out[-1]) + len(part) >= size:
            out.append("")
        out[-1] = (out[-1] + " " + part).strip()
    return [s for s in out if s]


def passages(book, col, r):
    """List every readable line and row, and every file that was not read. Nothing is left out silently."""
    quoted = {
        (e["source"], e["at"], " ".join((e.get("quote") or "").split()))
        for c in r["claims"].values()
        for e in c["evidence"]
    }

    def add(subject, about, says, status, source):
        book.findings.append([subject, about, says, status, "", source])

    seen = set()
    for h, a in sorted(col.assets.items(), key=lambda pair: pair[1]["locations"][0]):
        loc = a["locations"][0]
        seen.update(a["locations"])
        rows = col.rows.get(loc, {})
        title = heading = label(Path(loc).stem)
        if not rows:
            add(title, "file", "The contents were not read. Open the original.", "not read", text(loc))
            continue
        if a.get("adapter_gap"):
            add(title, "file", "Only a part was read. Check the original.", "not read", text(loc))
        if loc.endswith("/records.json"):
            add(title, "records", f"{len(rows)} collected records. Their findings are on the pages of this folder.", "not reviewed", text(loc))
            continue
        for n, (k, row) in enumerate(rows.items()):
            where = f"{text(loc)}, {text(k)}"
            if isinstance(row, dict) and set(row) == {"text"}:
                line = str(row["text"]).strip()
                mark = re.match(r"#{1,6}\s+(.+)", line) if a["extension"] == "md" else None
                if mark:
                    heading = text(mark[1])[:85]
                    continue
                if (loc, k, " ".join(line.split())) in quoted or not re.search(r"\w", line):
                    continue
                line = re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", line)
                for s in pieces(line):
                    add(heading, "passage", s, "not reviewed", where)
                continue
            if n >= ROWS:
                add(title, "rows", f"{len(rows) - n} more rows. Read the source.", "not reviewed", text(loc))
                break
            cells = []
            for field, v in row.items() if isinstance(row, dict) else [("value", row)]:
                if v is None or v == "":
                    continue
                if PRIVATE.search(str(field)):
                    v = "withheld"
                elif isinstance(v, (dict, list)):
                    v = "see the source"
                cells.append(label(field) + " — " + text(v))
            for s in pieces(" · ".join(cells)):
                add(title, "row", s, "not reviewed", where)
    for loc, v in sorted(r["coverage"].items()):
        if loc not in seen and v["status"] not in ("read", "enumerated", "excluded"):
            add(label(Path(loc).stem), "file", "Not read: " + label(v["status"]) + ".", "not read", text(loc))


def copies(book, source):
    """Where the cited files are in this folder; empty when a file stayed at its source."""
    found = (book.copies.get(s) or book.copies.get(s.rsplit(", ", 1)[0]) for s in source.split(" · "))
    return " · ".join(dict.fromkeys(s for s in found if s))


def documents(book, col, r, copy):
    listing = []
    headings = []
    sections = []
    observed = []
    sampled = set()
    passages(book, col, r)
    for h, a in sorted(col.assets.items(), key=lambda pair: pair[1]["locations"][0]):
        loc = a["locations"][0]
        p = col.paths[h]
        ext = a["extension"]
        rows = col.rows.get(loc, {})
        source = text(loc)
        title = label(Path(loc).stem)
        status = "read" if rows else "contents unverified"
        if a.get("adapter_gap"):
            status = "partial extraction, check original" if rows else "not read"
        if ext in ("md", "txt"):
            lines = [(k, v.get("text", "").strip()) for k, v in rows.items()]
            first = next((v[2:] for k, v in lines if v.startswith("# ")), None)
            if first:
                title = text(first)[:85]
            topics = [
                (k, text(v.lstrip("# "))) for k, v in lines if re.match(r"^#{2,4} ", v)
            ]
            if topics:
                first_section = next(
                    i for i, (_, v) in enumerate(lines) if v.startswith("##")
                )
                lead = [
                    text(v)
                    for _, v in lines[:first_section]
                    if v and not v.startswith(("#", "!")) and len(v) < 400
                ]
                references = set(
                    re.findall(
                        r"\]\((https?://[^ )]+)",
                        "\n".join(v for _, v in lines if not v.startswith("!")),
                    )
                )
                headings.append(f"## {title}")
                headings.extend(lead[:2])
                headings.append(
                    f"{len(references)} distinct web links in the text. Destinations have not been verified."
                )
                headings.append("## Sections")
                headings.extend(f"{v} · {source}, {k}" for k, v in topics[:80])
                sections.append(
                    f"{title} · {len(topics)} section headings. "
                    + ", ".join(v for k, v in topics[:5])
                )
            for k, v in lines:
                if len(v) > 650 or not v or v.startswith(("#", "!")):
                    continue
                if not topics and re.search(
                    r"(?i)\b(due|signed|agree(?:d|s|ment|ments)?|pays?|paid|approved?|invoices?|invoiced|payments?|availability|book(?:ed|ings?)|schedul(?:e|es|ed)|suppl(?:y|ies|ied)|deliver(?:s|ed|y|ies)?|places?|placed|sponsor(?:s|ed|ship)?|prices?|costs?|owes?|owed|promised?)\b",
                    v,
                ):
                    observed.append(f"{text(v)} — {source}, {k}")
        if len(a["locations"]) > 1:
            source += " · also " + ", ".join(map(label, a["locations"][1:]))
        description = f"{source} — {status}"
        if copy and ext in formats and a["size"] > 0:
            category = (
                label(a["domain"]).title() if a["domain"] != "unclassified" else "Other"
            )
            base = Path(loc).parent.name + "-" + Path(loc).stem
            related = [
                x
                for x in r["claims"].values()
                if any(e["source"] == loc for e in x["evidence"])
            ]
            props = {x["property"]: x for x in related}
            for key, area, suffix in [
                ("instrument", "Agreements", "Terms"),
                ("receipt", "Agreements", "Signature-evidence"),
                ("request", "Enquiries", "Enquiry"),
                ("reply", "Audience", "Reader-replies"),
                ("topic", "Editorial", "Planning-notes"),
            ]:
                if key in props:
                    category = area
                    base = str(props[key]["subject"]) + "-" + suffix
                    break
            filename = book.unique(
                "Originals/"
                + slug(category)
                + "/"
                + slug(base)
                + "."
                + ("txt" if ext == "md" else ext)
            )
            dest = book.root / filename
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as stream:
                check(fingerprint(p, a["size"], stream)[0] == h, "Original changed")
            book.copies[text(loc)] = filename
            book.originals.append(
                f"[{title} · {label(Path(loc).parent.name)}]({filename})"
            )
            description += " · copy included"
        else:
            description += " · original stays at source"
        listing.append(description)
        if rows and ext in ("csv", "tsv", "json", "jsonl") and len(rows) <= 40:
            for k, row in rows.items():
                if not isinstance(row, dict):
                    continue
                vals = [
                    label(field) + " — " + text(value)
                    for field, value in row.items()
                    if isinstance(value, (int, float, str))
                    and value != ""
                    and len(str(value)) <= 180
                    and not opaque.search(str(value))
                    and not re.search(
                        "(?i)secret|token|key|password|digest|auth|phone|email|iban|passport|account",
                        field,
                    )
                ]
                if vals and "History/" not in loc and not loc.endswith("/records.json"):
                    q = " · ".join(vals[:8])
                    if q not in sampled:
                        observed.append(f"{q} ({source}, {k})")
                        sampled.add(q)
    counts = Counter(v["status"] for v in r["coverage"].values())
    listing += [
        "## Limits",
        "Only the selected sources were inspected. Duplicate originals appear once. A filename does not establish the contents.",
    ]
    listing.extend(label(k) + " — " + str(v) for k, v in counts.items())
    book.page("Sources.md", "Source index and coverage", listing)
    if sections:
        book.start.extend(sections[:2])
        book.page("Editorial/Contents.md", "Publication contents", headings)
    book.page("Evidence/Source-notes.md", "Supporting passages and records", observed)
    if not r["claims"] and not sections:
        book.start.extend(observed[:3])


def facts(book, r, b):
    groups = defaultdict(list)
    properties = defaultdict(list)
    todo = []
    priority = []
    said = defaultdict(set)
    for c in r["claims"].values():
        if c["active"]:
            said[c["resolved"] or c["subject"], c["property"]].add(str(c["value"]))
    for c in sorted(r["claims"].values(), key=lambda c: (str(c["resolved"] or c["subject"]), c["property"])):
        key = c["resolved"] or c["subject"], c["property"]
        val = c["value"]
        long = isinstance(val, (dict, list)) or len(str(val)) > 1300
        status = (
            "outdated"
            if not c["active"]
            else "contradicted"
            if len(said[key]) > 1 and key[1] != "reply"
            else c.get("disposition")
            or {"accepted": "confirmed", "confirmation": "confirmed", "hypothesis": "assumed"}.get(c["kind"], "reported")
        )
        book.findings.append(
            [
                key[0],
                label(key[1]),
                "Too long for this list. Read the source." if long else c["evidence"][0].get("quote") or val,
                label(status),
                (c.get("valid_from") or "")[:10],
                " · ".join(dict.fromkeys(text(e["source"]) + ", " + text(e["at"]) for e in c["evidence"])),
            ]
        )
    for c in r["claims"].values():
        val = c["value"]
        if (
            isinstance(val, (dict, list))
            or str(val).strip().startswith(("[", "{"))
            or len(str(val)) > 1300
        ):
            continue
        subject = text(c["resolved"] or c["subject"])
        prop = c["property"]
        ev = c["evidence"][0]
        kind = label(c.get("disposition") or c["kind"])
        wording = text(ev.get("quote") or val)
        proof = text(ev["source"]) + ", " + text(ev["at"])
        entry = f"{label(prop).capitalize()} ({kind}) — {wording} · {proof}"
        if not c["active"]:
            entry = "Earlier record outside its validity period · " + entry
        groups[subject].append(entry)
        if not c["active"]:
            continue
        properties[subject, prop].append((str(val), kind))
        if (
            prop
            in (
                "receipt",
                "artwork",
                "placement",
                "request",
                "constraints",
                "reported_transfer",
                "bank_settlement",
            )
            or c["kind"] == "confirmation"
        ):
            priority.append(
                (
                    {
                        "receipt": 0,
                        "constraints": 1,
                        "placement": 2,
                        "artwork": 3,
                        "reported_transfer": 4,
                    }.get(prop, 5),
                    subject + " · " + entry,
                )
            )
    for subject in sorted(groups):
        vals = {
            key: xx[0][0]
            for (ss, key), xx in properties.items()
            if ss == subject and len(xx) == 1
        }
        if all(k in vals for k in ("receipt", "parties", "placement")):
            priority.append(
                (
                    -1,
                    f"{text(vals['parties'])} · {subject} has signature evidence. Check the promised placement on {text(vals['placement'])} against the delivered copy.",
                )
            )
        rates = {
            vals[k] for k in ("draft_rate", "asking_rate", "offered_rate") if k in vals
        }
        if len(rates) > 1:
            todo.append(
                f"Different prices appear for {subject} ({', '.join(sorted(map(text, rates)))}). Check which terms were approved before quoting."
            )
    for item in b.get("requirements", []):
        if item["status"] in ("missing", "conflict", "unverified", "partial"):
            rule = item["rule"]
            todo.append(
                label(rule.get("owner", "Owner")).capitalize()
                + " · "
                + text(rule.get("request", rule.get("property", "Check the source")))
            )
    for (s, k), values in properties.items():
        if k == "reported_transfer" and not properties.get((s, "bank_settlement")):
            todo.append(
                "Payment for "
                + s
                + " was reported. Verify the bank posting before counting cash or following up."
            )
        if (
            k == "cadence"
            and properties.get((s, "website_cadence"))
            and values[0][0] != properties[s, "website_cadence"][0][0]
        ):
            todo.append(
                "Publishing frequency for "
                + s
                + " is "
                + text(values[0][0])
                + ". The website was reported as "
                + text(properties[s, "website_cadence"][0][0])
                + ". Check the live subscription terms."
            )
        if k != "reply" and len(set(x for x, y in values)) > 1:
            todo.append(
                "Check the different "
                + label(k)
                + " records for "
                + s
                + " before combining them."
            )
    for s, lines in sorted(groups.items()):
        has = lambda k: bool(properties.get((s, k)))
        section = (
            "Agreements"
            if has("instrument") or has("signers")
            else "Enquiries"
            if has("request")
            else "Audience"
            if has("reply")
            else "Business"
        )
        name = (
            "Issue " + s
            if s.isdigit() and (has("cadence") or has("reply") or has("topic"))
            else s
        )
        if has("request"):
            lines.insert(
                0,
                "An enquiry alone does not establish a booking. Check signed terms before promising availability.",
            )
        book.page(
            section + "/" + slug(name) + ".md",
            section + " · " + name,
            sorted(set(lines)),
        )
    book.start.extend(todo[:5] + [e for _, e in sorted(priority)[:7]])
    book.page("Open-questions.md", "Questions to resolve", todo)


def operations(book, o):
    lines = []
    cases = []
    timeline = []
    pending = defaultdict(list)
    for x in o["open_work"]:
        cases.append(
            [
                x["owner"],
                x["process"],
                x["subject"],
                x["status"],
                x.get("due") or "Not recorded",
                x["resume"],
            ]
        )
        pending[x["process"]].append(x)
    for k, m in sorted(o["metrics"].items()):
        summary = f"{label(k).capitalize()} · {m['verified']} confirmed outcomes in {m['observed']} observed cases. {m['unverified']} remain unverified."
        if m["deadline_sample"]:
            summary += f" {m['late']} late among {m['deadline_sample']} with a comparable deadline."
        if m["median_cycle_seconds"] is not None:
            summary += f" Median elapsed time {m['median_cycle_seconds'] / 3600:g} hours across {m['cycle_sample']} measured cases."
        lines.append(summary)
        if k == "edition" or len(o["metrics"]) == 1:
            book.start.insert(0, summary)
        if len(pending[k]) <= 8:
            for x in pending[k]:
                if x.get("due"):
                    msg = f"{label(k).capitalize()} {text(x['subject'])} · {label(x['owner'])} · recorded due date {x['due'][:10]}. Check delivery before repeating the work."
                    lines.append(msg)
                    if k == "edition":
                        book.start.insert(1, msg)
    counts = Counter()
    for x in sorted(o["events"].values(), key=lambda x: x["event"]["at"]):
        e = x["event"]
        p = x["proof"][0]
        counts[e["process"], e["activity"], e["grade"]] += 1
        timeline.append(
            [
                e["at"],
                e["process"],
                e["case"],
                e["activity"],
                e["grade"],
                e.get("actor", "Unknown"),
                text(p["source"]),
                p["at"],
            ]
        )
    lines += [
        "## Evidence limits",
        "An attempt, a schedule or a payment report cannot by itself establish completion. Missing confirmation does not prove failure.",
    ]
    lines.extend(
        f"{label(p)} · {label(a)} ({label(g)}) — {n}"
        for (p, a, g), n in sorted(counts.items())
    )
    book.page("Operations/Results.md", "Work completed and still open", lines)
    book.table(
        "Operations/Follow-up.csv",
        "Cases to check by owner",
        ["Owner", "Work", "Case", "Status", "Due", "Check first"],
        cases,
    )
    book.table(
        "Operations/Timeline.csv",
        "Event history with sources",
        ["When", "Work", "Case", "Action", "Evidence", "Actor", "Source", "Location"],
        timeline,
    )


def domains(book, b):
    f = b.get("finance", {})
    if f:
        lines = []

        def amount(x, cc):
            if x is None:
                return "unknown"
            scale = f.get("scales", {}).get(cc)
            if scale is None:
                return str(x) + " minor units of " + text(cc)
            from decimal import Decimal

            return (
                text(cc)
                + " "
                + format(Decimal(x).scaleb(-scale), ",." + str(scale) + "f")
            )

        for cc, m in f["metrics"].items():
            rec = " · ".join(
                label(k).capitalize() + " " + amount(m.get(k), cc)
                for k in ["earned", "cost", "contribution"]
            )
            lines.extend(["## " + text(cc), rec])
            book.start.append(rec)
        for k, x in f.get("balances", {}).items():
            lines.append(
                "Closing balance "
                + amount(x["closing"], x["currency"])
                + " · unreconciled difference "
                + amount(x["residual"], x["currency"])
            )
        for k, x in f.get("invoices", {}).items():
            lines.append(
                "Invoice "
                + text(k)
                + " · "
                + label(x["state"])
                + " · outstanding "
                + amount(x.get("residual"), x.get("currency"))
            )
        lines.append(
            "Only the observed records are included. Payment and revenue recognition are separate checks."
        )
        book.page("Finance/Financial-review.md", "Financial review", lines)
    for domain, keys in [
        ("presence", ["offers", "journeys", "availability", "discrepancies"]),
        ("engineering", ["outcomes", "capacity", "constraints", "reliability"]),
    ]:
        d = b.get(domain)
        if not d:
            continue
        lines = []
        for k in keys:
            vals = d.get(k, {})
            if not vals:
                continue
            lines.append("## " + label(k).title())
            for key, x in (
                vals.items() if isinstance(vals, dict) else enumerate(vals, 1)
            ):
                if isinstance(x, dict):
                    fields = [
                        label(y) + " — " + text(v)
                        for y, v in x.items()
                        if isinstance(v, (int, str, float))
                        and len(str(v)) < 180
                        and not opaque.search(str(v))
                        and not re.search("(?i)token|secret|password|key", y)
                    ]
                    if fields:
                        lines.append(text(key) + " · " + " · ".join(fields))
                elif isinstance(x, str):
                    lines.append(text(x))
        lines.extend(
            "Check · " + text(g["reason"]) for g in d.get("gaps", []) if g.get("reason")
        )
        book.page(domain.title() + "/Review.md", domain.title() + " review", lines)


def relationships(book, args, business, now):
    from sources import parse, read

    notes = parse(read(args.people, 16000000))
    people.write(
        book, args.conversations, notes, args.previous, business, now[:10], text, slug
    )


def main():
    os.umask(0o077)
    ap = argparse.ArgumentParser()
    source = ap.add_mutually_exclusive_group()
    source.add_argument("--folder", type=plain)
    source.add_argument("--plan", type=plain)
    ap.add_argument("--business")
    ap.add_argument("--out", type=plain, required=True)
    ap.add_argument("--copy-approved", action="store_true")
    ap.add_argument("--title")
    ap.add_argument("--review", type=plain)
    ap.add_argument("--anchors", type=plain)
    ap.add_argument("--people", type=plain, help="reviewed notes on people")
    ap.add_argument("--conversations", type=plain, action="append", default=[])
    ap.add_argument("--previous", type=plain, help="earlier folder or ZIP")
    args = ap.parse_args()
    check(args.folder or args.plan or args.people, "Supply a folder, plan or people")
    check(
        args.people or not (args.conversations or args.previous),
        "Supply the notes on people",
    )
    if not (args.folder or args.plan):
        check(args.business, "Supply a business slug")
        check(not (args.anchors or args.review), "Anchors and review need a folder")
        with tempfile.TemporaryDirectory(dir=args.out.parent) as d:
            folder = Path(d) / "book"
            folder.mkdir()
            book = Book(folder)
            now = datetime.now().astimezone().isoformat()
            relationships(book, args, args.business, now)
            book.finish(text(args.title or label(args.business).title()), now[:10])
            print(publish(folder, args.business, args.out), "business files checked")
        return
    if args.folder:
        check(args.business, "Supply a business slug")
        c = source_plan(args.folder, args.business, args.out)
        base = args.out.parent
    else:
        c = load(args.plan)
        base = args.plan.parent
        check(not args.business or args.business == c["venture"], "Business mismatch")
    check(
        "portable" in c["grant"].get("exports", []), "No private portable export grant"
    )
    allowed(c, base, args.out)
    check(not args.out.exists() and args.out.suffix == ".zip", "Use a fresh ZIP")
    if args.anchors:
        check(bool(args.folder), "Add reviewed maps directly to an advanced plan")
        from sources import read

        content = read(args.anchors, 4000000).decode("utf-8-sig")
        data = csv.DictReader(content.splitlines(), delimiter="\t")
        c["mappings"] = []
        for row in data:
            source = row["file"]
            check(
                ".." not in Path(source).parts and not Path(source).is_absolute(),
                "Relative file required",
            )
            prop = row["property"]
            check(
                row["quote"].strip()
                and row["subject"].strip()
                and not row["subject"].startswith("$")
                and not row["quote"].startswith("$"),
                "Use a complete source excerpt",
            )
            c["roots"][0]["allow"][prop] = ["report"]
            c["mappings"].append(
                dict(
                    source="Records/" + source,
                    at="line:" + str(int(row["line"])),
                    subject=row["subject"],
                    facts={prop: row["quote"]},
                    kind="report",
                    reviewer="host",
                    quote=row["quote"],
                    digest=row["sha256"],
                    **{"for": []},
                )
            )
        check(c["mappings"], "No reviewed lines")
    cl, r, b = build(c, base)
    if args.anchors:
        check(
            not r["gaps"]
            and sum(len(x["evidence"]) for x in r["claims"].values())
            == len(c["mappings"]),
            "Review missing or stale anchors before delivery",
        )
    if "finance" in b:
        b["finance"]["scales"] = c["finance"].get("scales", {})
    with tempfile.TemporaryDirectory(dir=args.out.parent) as d:
        folder = Path(d) / "book"
        folder.mkdir()
        book = Book(folder)
        if args.people:
            relationships(book, args, c["venture"], c["as_of"])
        facts(book, r, b)
        if b.get("operations"):
            operations(book, b["operations"])
        domains(book, b)
        documents(book, cl, r, args.copy_approved)
        book.table(
            "Findings.csv",
            "Every finding with its status and source",
            ["Subject", "About", "What it says", "Status", "Valid from", "Source", "Copy"],
            [row + [copies(book, row[5])] for row in sorted(book.findings, key=lambda row: ORDER.get(row[3], 3))],
        )
        if args.review:
            from sources import read

            note = read(args.review, 300000).decode()
            check(
                note.startswith("# ") and not opaque.search(note),
                "Use a reviewed plain text note",
            )
            book.start.insert(0, text(note.splitlines()[0][2:]))
            book.page(
                "Owner-review.md",
                "Owner review",
                [text(s) for s in note.splitlines()[1:] if s.strip()]
                or [text(note[2:])],
            )
        book.finish(text(args.title or label(c["venture"]).title()), c["as_of"])
        for h, path in cl.paths.items():
            check(fingerprint(path, cl.assets[h]["size"])[0] == h, "Source changed")
        if args.plan:
            check(load(args.plan) == c, "Plan changed")
        print(publish(folder, c["venture"], args.out), "business files checked")


if __name__ == "__main__":
    main()
