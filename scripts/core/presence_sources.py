"""Pure adapters. The authorised host performs I/O, chooses the extraction policy and approves retention."""

from html.parser import HTMLParser
from urllib.parse import urljoin
import xml.etree.ElementTree as ET
import re
from op_sources import collect
from sources import digest, check
from presence import validate, url
from model import stamp


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.head = []
        self.in_title = False
        self.meta = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        if tag == "meta" and a.get("content"):
            k = a.get("property", a.get("name"))
            if k in (
                "description",
                "og:title",
                "og:site_name",
                "product:price:amount",
                "product:price:currency",
            ):
                self.meta[k] = a["content"]

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, text):
        if self.in_title:
            self.head.append(text)


def page_records(raw, context):
    check(len(raw) <= 4000000, "page budget")
    p = Page()
    p.feed(raw)
    p.close()
    base = context["url"]
    url(base)
    gaps = []
    out = []

    def emit(anchor, **kw):
        out.append(dict(**context, id=digest([context, anchor]), locator=anchor, **kw))

    title = " ".join("".join(p.head).split())
    emit(
        "document",
        kind="page",
        status="seen",
        **(dict(property="title", value=title) if title else {}),
    )
    for k, v in p.meta.items():
        emit("meta " + k, kind="page", property=k, value=v)
    for j, s in enumerate(p.links):
        if s.startswith(("#", "mailto:", "tel:")):
            continue
        try:
            target = urljoin(base, s)
            url(target)
        except ValueError:
            gaps.append("unretained link " + str(j))
            continue
        emit(
            "anchor " + str(j),
            kind="relationship",
            relation="link",
            target=target,
            status="unknown",
        )
    return out, gaps


def feed_records(raw, context):
    check(
        isinstance(raw, str)
        and len(raw) <= 4000000
        and not re.search(r"<!\s*(ENTITY|DOCTYPE)", raw, re.I),
        "unsafe feed",
    )
    root = ET.fromstring(raw)
    rows = []
    gaps = []
    for item in root.iter():
        item.tag = item.tag.split("}")[-1]
    check(
        root.tag in ("feed", "rss", "urlset", "sitemapindex"),
        "unsupported discovery source",
    )
    for i, item in enumerate(
        x for x in root.iter() if x.tag in ("entry", "item", "url", "sitemap")
    ):
        ref = item.find("link")
        dest = item.findtext("loc") if ref is None else ref.get("href", ref.text)
        try:
            check(dest, "missing URL")
            target = urljoin(context["url"], dest)
            url(target)
        except ValueError:
            gaps.append("unretained item " + str(i))
            continue
        rows.append(
            dict(
                **context,
                id=digest([context, i, target]),
                kind="relationship",
                locator=item.tag + " " + str(i),
                target=target,
                relation="index-reference",
                status="unknown",
            )
        )
    return rows, gaps


def acquire(binding, fetch, as_of, *, budget=50, limit=10000):
    """fetch(cursor) returns the existing Hoover page envelope with reviewed observation rows as body."""
    result = collect(binding, fetch, budget)
    rows = []
    now = stamp(as_of)
    for batch in result["pages"]:
        check(
            isinstance(batch, list) and len(rows) + len(batch) <= limit, "record budget"
        )
        for row in batch:
            validate(row, now)
            rows.append(row)
    return dict(
        records=rows,
        gaps=result["gaps"],
        coverage="partial" if result["gaps"] else "sample",
        binding=binding,
    )
