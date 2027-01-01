"""Only hosts call live connector and browser tools. Capture logs must match their grants."""

import mailbox
import shutil
import stat
import subprocess
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path, PurePosixPath

from messages import (
    base,
    chat,
    check,
    decode,
    digest,
    gmail,
    headers,
    mime,
    outlook,
    profile,
)


def host(ledger, requests, read, budget=100):
    queue = list(requests)
    seen = set()
    if not queue:
        ledger.gap("inventory", "not attempted")
    while queue and budget > 0:
        req = queue.pop(0)
        op = req["op"]
        budget -= 1
        check(
            op in ("search", "list", "thread", "message", "attachments"),
            "unsupported operation",
        )
        key = digest(req)
        if key in seen:
            ledger.gap(op, "stalled")
            continue
        seen.add(key)
        resp = read(req)
        check(
            resp["binding"] == ledger.binding and resp["request"] == req,
            "wrong account or operation",
        )
        if resp.get("error"):
            ledger.gap(op, resp["error"])
            if resp["error"] in ("login", "denied", "wrong-account"):
                break
            continue
        if not resp.get("items") and op in ("message", "thread"):
            ledger.gap(op, "empty retrieval")
        if op == "search":
            ledger.gap(op, "discovery only")
        elif op == "attachments":
            a = digest([*ledger.binding[:2], req["id"]])
            check(a in ledger.mail and len(ledger.mail[a]) == 1, "unknown parent")
            r = next(iter(ledger.mail[a].values()))
            from messages import file

            for f in resp["items"]:
                item = file(
                    f.get("name"),
                    f.get("contentType"),
                    f.get("size"),
                    f.get("id"),
                    f.get("isInline"),
                )
                if item not in r["attachments"]:
                    r["attachments"].append(item)
            ledger.mail[a] = {digest(r): r}
        else:
            for m in resp["items"]:
                if op == "message":
                    check(m.get("id") == req["id"], "wrong message")
                if op == "thread":
                    check(
                        (
                            m.get("threadId")
                            or m.get("thread_id")
                            or m.get("conversationId")
                        )
                        == req["id"],
                        "wrong thread",
                    )
                ledger.add((gmail if ledger.binding[0] == "gmail" else outlook)(m))
        if resp.get("next") is not None:
            queue.insert(0, dict(req, cursor=resp["next"]))
        elif resp.get("exhausted") is not True:
            ledger.gap(op, "unknown continuation or capped result")
    if queue:
        ledger.gap("queue", "budget or access stop")
    return queue


def browser(ledger, doc):
    check(doc["binding"] == ledger.binding, "wrong scope")
    if doc.get("error"):
        ledger.gap("browser", doc["error"])
        return
    for t in doc["threads"]:
        check(t.get("verified") is True and t.get("id"), "unverified thread")
        previous = []
        seen = {}
        k = t["id"]
        if not (
            t.get("start") is True
            and t.get("end") is True
            and t.get("continuous") is True
        ):
            ledger.gap(k, "partial boundaries")
        for window in t["windows"]:
            check(window["thread"] == k, "thread changed")
            ids = [m["id"] for m in window["messages"]]
            if previous and not any(
                previous[-n:] == ids[:n]
                for n in range(1, min(len(previous), len(ids)) + 1)
            ):
                ledger.gap(k, "overlap missing")
            previous = ids
            for m in window["messages"]:
                check(
                    m["id"] and m.get("expanded") is True and m.get("body") is not None,
                    "missing message",
                )
                if m.get("provisional"):
                    ledger.gap(k, "local anchor")
                seen[m["id"]] = 1
                ledger.add(
                    base(
                        m["id"],
                        k,
                        headers(m["headers"].items()),
                        m["body"],
                        m.get("time"),
                        m.get("attachments", []),
                        [],
                        draft=m.get("draft", False),
                    )
                )
        if not seen or t.get("count", len(seen)) != len(seen):
            ledger.gap(k, "message count mismatch")
    if not doc.get("exhausted"):
        ledger.gap("browser", "sample or incomplete listing")


def conversations(ledger, doc):
    """LinkedIn conversations as displayed, windows ordered oldest first."""
    check(doc["binding"] == ledger.binding, "wrong scope")
    if doc.get("error"):
        ledger.gap("browser", doc["error"])
    for t in doc.get("threads", []):
        k = t.get("id")
        check(t.get("verified") is True and k, "unverified conversation")
        check(k not in ledger.conversations, "conversation captured twice")
        names = {}
        for p in t["participants"]:
            key = profile(p.get("profile"))
            if key:
                names[key] = p["name"]
            else:
                ledger.gap(k, "participant without a profile")
        previous = []
        seen = set()
        joined = True
        for window in t["windows"]:
            check(window["thread"] == k, "conversation changed")
            rows = [chat(m, k, names) for m in window["messages"]]
            ids = [r["id"] for r in rows]
            if len(set(ids)) != len(ids):
                ledger.gap(k, "identical messages counted once")
            if previous and not any(
                previous[-n:] == ids[:n]
                for n in range(1, min(len(previous), len(ids)) + 1)
            ):
                ledger.gap(k, "overlap missing")
                joined = False
            previous = ids
            for m, r in zip(window["messages"], rows):
                check(
                    not r["author"] or r["author"][0] in names,
                    "author is not a participant",
                )
                if not m.get("id"):
                    ledger.gap(k, "local anchor")
                seen.add(r["id"])
                ledger.add(r)
        if t.get("count", len(seen)) != len(seen):
            ledger.gap(k, "message count mismatch")
            joined = False
        state = dict(
            start=t.get("start") is True,
            end=t.get("end") is True and bool(seen),
            continuous=t.get("continuous") is True and joined,
        )
        if not all(state.values()):
            ledger.gap(k, "partial boundaries")
        ledger.conversations[k] = dict(
            state, title=t.get("title") or ", ".join(names.values()), names=names
        )
    if not doc.get("exhausted"):
        ledger.gap("browser", "sample or incomplete listing")


MAX = 64 * 1024**2


def ingest(g, p, allow_pst=False):
    check(not p.is_symlink(), "unsafe input")

    def parse(path, locator):
        suffix = path.suffix.lower()
        maildir = any(k in PurePosixPath(locator).parts for k in ("cur", "new"))
        if not maildir and (
            suffix in (".mbox", ".mbx", "") or path.name.lower() in ("inbox", "sent")
        ):
            with path.open("rb") as f:
                check(f.readline(200).startswith(b"From "), "invalid mailbox")
            box = mailbox.mbox(str(path), create=False)
            try:
                for i, k in enumerate(box.iterkeys()):
                    with closing(box.get_file(k)) as f:
                        raw = f.read(MAX + 1)
                    if len(raw) > MAX:
                        g.gap(locator, "oversized message")
                        continue
                    g.add(mime(raw), [locator, i])
            finally:
                box.close()
        elif suffix == ".pst":
            check(allow_pst and shutil.which("readpst"), "trusted readpst required")
            with tempfile.TemporaryDirectory() as tmp:
                subprocess.run(
                    ["readpst", "-e", "-o", tmp, str(path.resolve())],
                    check=True,
                    timeout=300,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                ingest(g, Path(tmp))
            g.gap(locator, "PST conversion, verify provider-specific fields")
        elif path.stat().st_size > MAX:
            g.gap(locator, "oversized file")
        elif suffix in (".eml", ".emlx") or maildir:
            raw = path.read_bytes()
            if suffix == ".emlx":
                count, _, rest = raw.partition(b"\n")
                check(0 < int(count) <= len(rest), "invalid length")
                raw = rest[: int(count)]
            g.add(mime(raw), [locator])
        elif suffix == ".json":
            d = decode(path.read_bytes())
            rows = d if isinstance(d, list) else d.get("value", d.get("messages", [d]))
            for i, m in enumerate(rows):
                check(
                    "id" in m
                    and (
                        "payload" in m or "raw" in m
                        if g.binding[0] == "gmail"
                        else "body" in m
                    ),
                    "unrecognised JSON",
                )
                g.add((gmail if g.binding[0] == "gmail" else outlook)(m), [locator, i])
        else:
            g.gap(locator, "unsupported member")

    if p.is_dir():
        for f in sorted(p.rglob("*")):
            if f.is_symlink():
                g.gap("file", "symlink skipped")
            elif f.is_file() and "tmp" not in f.relative_to(p).parts:
                parse(f, f.relative_to(p).as_posix())
    elif p.suffix.lower() == ".zip":
        with zipfile.ZipFile(p) as z, tempfile.TemporaryDirectory() as d:
            seen = set()
            total = 0
            for i, m in enumerate(z.infolist()):
                if m.is_dir():
                    continue
                name = m.filename
                total += m.file_size
                check(
                    name not in seen
                    and i < 20000
                    and total <= 512 * 1024**2
                    and not name.startswith("/")
                    and ".." not in PurePosixPath(name).parts
                    and chr(92) not in name
                    and not stat.S_ISLNK(m.external_attr >> 16)
                    and not m.flag_bits & 1,
                    "unsafe or excessive archive",
                )
                seen.add(name)
                dest = Path(d) / (str(i) + PurePosixPath(name).suffix)
                with z.open(m) as f, dest.open("xb") as o:
                    shutil.copyfileobj(f, o)
                parse(dest, name)
    else:
        parse(p, p.name)
    g.gap("inventory", "supplied files only")
