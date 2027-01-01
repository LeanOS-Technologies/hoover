"""Canonical mail projections. Only decoded visible plain text is eligible for assertions."""

import base64
import hashlib
import json
import re
from datetime import date, datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import unquote


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def pairs(p):
    check(len(p) == len(dict(p)), "duplicate JSON key")
    return dict(p)


def decode(b):
    return json.loads(b, object_pairs_hook=pairs)


def b64(s):
    return base64.b64decode(s + "=" * (-len(s) % 4), altchars=b"-_", validate=True)


def instant(v):
    if not v:
        return None
    try:
        if str(v).isdigit():
            dt = datetime.fromtimestamp(int(v) / 1000, timezone.utc)
        else:
            try:
                dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
            except ValueError:
                dt = parsedate_to_datetime(str(v))
        return dt.astimezone(timezone.utc).isoformat() if dt.tzinfo else None
    except (ValueError, TypeError, OverflowError, OSError):
        return None


class Render(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.out = []
        self.inline = False

    def handle_starttag(self, t, attrs):
        a = dict(attrs)
        if t == "img":
            self.inline = True
        if t in ("br", "hr"):
            self.out.append("\n")
            return
        if t in (
            "meta",
            "link",
            "img",
            "input",
            "wbr",
            "source",
            "col",
            "area",
            "base",
            "embed",
            "track",
            "param",
        ):
            return
        style = re.sub(r"\s+", "", a.get("style") or "").lower()
        hidden = (
            t in ("head", "script", "style", "noscript", "iframe", "object", "template")
            or "hidden" in a
            or "display:none" in style
            or "visibility:hidden" in style
        )
        if not hidden and not any(h for _, h in self.stack):
            if t == "blockquote" or re.search(
                r"gmail_quote|divrplyfwdmsg|yahoo_quoted|moz-cite-prefix|appendonsend",
                str(a.get("class")) + " " + str(a.get("id")),
                re.I,
            ):
                self.out.append("\n-----Original Message-----\n")
            elif t in ("div", "p", "tr", "li", "section", "h1", "h2", "h3"):
                self.out.append("\n")
            elif t in ("td", "th"):
                self.out.append(" ")
        self.stack.append((t, hidden))

    def handle_endtag(self, t):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == t:
                del self.stack[i:]
                break

    def handle_data(self, s):
        if not any(h for _, h in self.stack):
            self.out.append(s)


def html(s):
    p = Render()
    p.feed(s)
    p.close()
    return re.sub(r"\n[ \t\r\n]*\n", "\n\n", "".join(p.out)).strip(), p.inline


def segment(body):
    s = body.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ").strip()
    boundary = re.compile(
        r"(?im)^[ \t]*(?:>+|[-_]{2,}\s*(?:original message|forwarded message|исходное сообщение|пересылаемое сообщение|messaggio originale)|begin forwarded message:|on [^\n]{1,450}(?:\n[^\n]{0,450}){0,2}wrote:|.{0,240}писал(?:а|\(а\))?:|il giorno .{1,280}ha scritto:|am .{1,280}schrieb .{0,150}:|(?:from|от|da|von):[^\n]{0,400}\n(?:\s*\n)?\s*(?:sent|date|отправлено|дата|inviato|gesendet|to|кому)\s*:)"
    )
    m = boundary.search(s)
    own = s[: m.start()].strip() if m else s
    # Remove a trailing contact card only when multiple explicit fields agree.
    card = re.search(
        r"(?im)^(?:mobile|phone|tel|телефон):[ \t]*[^\n]+(?:\n[ \t]*)+(?:web|email|site):",
        own,
    )
    if card:
        own = own[: card.start()].strip()
    sig = re.search(
        r"(?im)^(?:-- ?$|sent from my |get outlook for |отправлено с )", own
    )
    if sig:
        own = own[: sig.start()].strip()
    return own, s[m.start() :] if m else ""


def ids(s):
    if isinstance(s, list):
        return [x for item in s for x in ids(item)]
    if not s:
        return []
    return re.findall(r"<[^<>\s]+>", str(s)) or [str(s).strip()]


def addr(x):
    if isinstance(x, dict):
        x = x.get("emailAddress", x)
        return x.get("address", "") if isinstance(x, dict) else x
    return x or ""


def addresses(values):
    if not isinstance(values, list):
        values = [values]
    return sorted(
        set(
            a.strip().lower()
            for _, a in getaddresses([str(addr(v)) for v in values])
            if "@" in a
        )
    )


def profile(value):
    """One participant key per LinkedIn profile. Opaque member IDs are case sensitive."""
    m = re.fullmatch(
        r"(?i)(?:https?://)?(?:[a-z0-9-]+\.)?linkedin\.com/in/([^/?#\s]+)(?:[/?#]\S*)?|linkedin:([^/?#\s:]+)",
        str(value or "").strip(),
    )
    if not m:
        return None
    slug = unquote(m[1] or m[2])
    return "linkedin:" + (slug if slug.startswith("ACo") else slug.lower())


def chat(m, thread, participants):
    """A message between people on a channel without mail headers. Dates are as displayed."""
    author = profile(m.get("author"))
    text = m["body"].replace("\r\n", "\n").replace("\xa0", " ").strip()
    day, clock = m.get("date"), m.get("time")
    gaps = []
    if not author:
        gaps.append("missing author")
    if day:
        date.fromisoformat(day)
    else:
        gaps.append("date not shown")
    if not text:
        gaps.append("no independent text")
    files = [file(n, None) for n in m.get("attachments", [])]
    mid = m.get("id")
    if not mid:
        mid = "visible-" + digest([thread, author, day, clock, text, files])
    return dict(
        id=str(mid),
        thread=str(thread),
        internet_id=None,
        subject="",
        author=[author] if author else [],
        sender=[],
        to=sorted(p for p in participants if p != author),
        cc=[],
        reply_to=[],
        in_reply_to=[],
        references=[],
        timestamp=None,
        sent=None,
        day=day,
        clock=clock,
        labels=[],
        draft=bool(m.get("draft", False)),
        automatic=bool(m.get("automatic", False)),
        text=text,
        quoted="",
        attachments=files,
        gaps=gaps,
    )


def headers(items):
    h = {}
    for k, v in items:
        k = k.lower()
        if k in ("from", "to", "cc", "reply-to", "references") and k in h:
            h[k] += ", " + str(v)
        else:
            h[k] = str(v)
    return h


def file(name, typ, size=None, key=None, inline=False, data=None):
    f = dict(
        name=re.split(r"[/\\]", str(name or "unnamed"))[-1][:250],
        mime=typ,
        size=size,
        id=key,
        inline=bool(inline),
        coverage="reference",
    )
    if data is not None:
        f.update(
            sha256=hashlib.sha256(data).hexdigest(),
            size=len(data),
            coverage="bytes-hashed",
        )
    return f


def base(mid, thread, h, body, when, files, gaps, labels=None, draft=False):
    own, quoted = segment(body)
    if not own:
        gaps.append("no independent text")
    if not instant(when):
        gaps.append("unknown timestamp or offset")
    if not addresses(h.get("from")):
        gaps.append("missing author")
    if not mid:
        mid = "local-" + digest([h.get("message-id"), body, h.get("date"), files])
        gaps.append("local identity")
    rfc = ids(h.get("message-id"))
    return dict(
        id=str(mid),
        thread=str(thread or ""),
        internet_id=rfc[0] if len(rfc) == 1 else None,
        subject=h.get("subject", ""),
        author=addresses(h.get("from")),
        sender=addresses(h.get("sender")),
        to=addresses(h.get("to")),
        cc=addresses(h.get("cc")),
        reply_to=addresses(h.get("reply-to")),
        in_reply_to=ids(h.get("in-reply-to")),
        references=ids(h.get("references")),
        timestamp=instant(when),
        sent=instant(h.get("date")),
        labels=sorted(labels or []),
        draft=bool(draft),
        automatic=h.get("auto-submitted", "no").lower() != "no"
        or bool(re.search(r"(?im)^.{0,140} reacted via\s", own)),
        text=own,
        quoted=quoted,
        attachments=files,
        gaps=sorted(set(gaps)),
    )


def mime(raw, mid="", thread="", labels=None, when=None):
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    h = headers(msg.items())
    files = []
    gaps = []

    def walk(part, depth=0):
        check(depth < 45, "MIME depth")
        typ = part.get_content_type()
        disp = part.get_content_disposition()
        name = part.get_filename()
        if part.defects:
            gaps.append("MIME defect")
        if (
            name
            or disp == "attachment"
            or typ.startswith("message/")
            or not (typ.startswith("multipart/") or typ in ("text/plain", "text/html"))
        ):
            files.append(
                file(
                    name,
                    typ,
                    inline=disp == "inline",
                    data=part.get_payload(decode=True),
                )
            )
            return ""
        if part.is_multipart():
            sub = list(part.iter_parts())
            texts = [walk(c, depth + 1) for c in sub]
            if typ == "multipart/alternative":
                return next(
                    (
                        t
                        for c, t in zip(sub, texts)
                        if t.strip() and c.get_content_type() == "text/plain"
                    ),
                    next((t for t in texts if t.strip()), ""),
                )
            return "\n".join(t for t in texts if t)
        try:
            s = part.get_content()
        except (LookupError, UnicodeError):
            gaps.append("undecodable part")
            return ""
        if not isinstance(s, str):
            gaps.append("unknown MIME")
            return ""
        return html(s)[0] if typ == "text/html" else s

    s = walk(msg)
    if labels is None:
        labels = [
            x.strip() for x in h.get("x-gmail-labels", "").split(",") if x.strip()
        ]
    return base(
        mid,
        thread,
        h,
        s,
        when or h.get("date"),
        files,
        gaps,
        labels,
        any(x.lower() == "draft" for x in labels),
    )


def gmail(x):
    thread = x.get("threadId") or x.get("thread_id")
    labels = x.get("labelIds") or x.get("label_ids") or []
    when = x.get("internalDate") or x.get("internal_date")
    if x.get("raw"):
        return mime(b64(x["raw"]), x["id"], thread, labels, when)
    p = x.get("payload") or {}
    h = headers((v["name"], v["value"]) for v in p.get("headers") or [])
    files = []
    gaps = []

    def walk(part, depth=0):
        check(depth < 45, "part depth")
        typ = part.get("mimeType") or part.get("mime_type") or ""
        d = part.get("body") or {}
        name = part.get("filename")
        key = d.get("attachmentId") or d.get("attachment_id")
        ph = headers((v["name"], v["value"]) for v in part.get("headers") or [])
        s = d.get("data") or d.get("base64_url_content")
        if (
            name
            or typ.startswith("message/")
            or ph.get("content-disposition", "").lower().startswith("attachment")
            or typ
            and not typ.startswith("multipart/")
            and typ not in ("text/plain", "text/html")
        ):
            files.append(
                file(
                    name,
                    typ,
                    d.get("size"),
                    key,
                    "inline" in ph.get("content-disposition", "").lower(),
                    b64(s) if s else None,
                )
            )
            return ""
        if part.get("parts"):
            ts = [
                (c.get("mimeType") or c.get("mime_type"), walk(c, depth + 1))
                for c in part["parts"]
            ]
            if typ == "multipart/alternative":
                return next(
                    (s for t, s in ts if t == "text/plain" and s.strip()),
                    next((s for _, s in ts if s.strip()), ""),
                )
            return "\n".join(s for _, s in ts if s)
        if key and not s and not d.get("content"):
            gaps.append("deferred body part")
            return ""
        if s:
            match = re.search(
                r'charset=["\x27]?([^;"\x27\s]+)', ph.get("content-type", ""), re.I
            )
            try:
                val = b64(s).decode(match[1] if match else "utf8")
            except (UnicodeError, LookupError):
                gaps.append("charset")
                return ""
        else:
            val = d.get("content") or ""
        return html(val)[0] if typ == "text/html" else val

    return base(
        x.get("id"),
        thread,
        h,
        walk(p),
        when or h.get("date"),
        files,
        gaps,
        labels,
        "DRAFT" in labels,
    )


def outlook(x):
    h = headers((v["name"], v["value"]) for v in x.get("internetMessageHeaders") or [])
    for target, key in [
        ("from", "from"),
        ("from", "from_recipient"),
        ("sender", "sender"),
        ("to", "toRecipients"),
        ("cc", "ccRecipients"),
        ("reply-to", "replyTo"),
        ("subject", "subject"),
        ("date", "sentDateTime"),
        ("message-id", "internetMessageId"),
        ("in-reply-to", "inReplyTo"),
        ("references", "references"),
    ]:
        if x.get(key):
            h[target] = x[key]
    body = x.get("body") or x.get("uniqueBody") or {}
    text = body.get("content") or ""
    gaps = []
    if body.get("contentType", "").lower() == "html":
        text, inline = html(text)
        if inline and "attachments" not in x:
            gaps.append("inline references unverified")
    files = [
        file(
            f.get("name"),
            f.get("contentType"),
            f.get("size"),
            f.get("id"),
            f.get("isInline"),
        )
        for f in x.get("attachments") or []
    ]
    if (x.get("hasAttachments") or x.get("has_attachments")) and not files:
        gaps.append("attachment list missing")
    row = base(
        x.get("id"),
        x.get("conversationId"),
        h,
        text,
        x.get("receivedDateTime") or x.get("sentDateTime"),
        files,
        gaps,
        x.get("categories"),
        x.get("isDraft"),
    )
    row["folder"] = x.get("parentFolderId") or x.get("parent_folder_id")
    return row
