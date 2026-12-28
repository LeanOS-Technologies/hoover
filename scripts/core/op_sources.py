"""Read adapters. Provider writes and authentication remain with the host."""

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from sources import check, digest, parse, plain, read

ROUTES = ("native", "mcp", "browser", "api", "export", "local", "events")


def iso(ts):
    if isinstance(ts, (float, int)) or str(ts).isdigit():
        return datetime.fromtimestamp(int(ts) / 1000, timezone.utc).isoformat()
    return ts


def rows(provider, page, context):
    """Return locator, normalized fields. Provider naming never grants effect authority."""
    if provider in ("sheets", "excel"):
        matrix = page["values"]
        if matrix:
            header = matrix[0]
            check(len(header) == len(set(header)) and all(header), "ambiguous header")
            for i, line in enumerate(matrix[1:], 2):
                check(len(line) <= len(header), "ragged")
                yield str(i), dict(zip(header, line))
        return
    if provider == "jira":
        for h in page.get("values", page.get("histories", [])):
            for i, x in enumerate(h["items"]):
                yield (
                    str(h["id"]) + "/" + str(i),
                    dict(
                        id=str(h["id"]) + "/" + str(i),
                        at=h["created"],
                        actor=h.get("author", {}).get("accountId"),
                        activity=x["field"],
                        before=x.get("fromString"),
                        after=x.get("toString"),
                        case=context.get("case"),
                    ),
                )
        return
    if provider == "clickup":
        for h in page.get("history_items", []):

            def val(x):
                return x.get("status") if isinstance(x, dict) else x

            yield (
                str(h["id"]),
                dict(
                    id=str(h["id"]),
                    at=iso(h["date"]),
                    case=page["task_id"],
                    activity=h["field"],
                    actor=h.get("user", {}).get("id"),
                    before=val(h.get("before")),
                    after=val(h.get("after")),
                ),
            )
        return
    if provider == "linear":
        x = page["data"]
        yield (
            str(x["id"]),
            dict(
                id=digest(
                    [
                        x["id"],
                        page.get("createdAt"),
                        page["action"],
                        page.get("updatedFrom"),
                        x,
                    ]
                ),
                case=x["id"],
                activity=page["action"],
                actor=page.get("actor", {}).get("id"),
                at=page.get("createdAt") or x.get("updatedAt"),
                before=page.get("updatedFrom", {}).get("stateId"),
                after=x.get("stateId"),
            ),
        )
        return
    if provider == "zendesk":
        for audit in page["audits"]:
            for i, x in enumerate(audit["events"]):
                item = str(audit["id"]) + "/" + str(x.get("id", i))
                yield (
                    item,
                    dict(
                        id=item,
                        case=audit["ticket_id"],
                        at=audit["created_at"],
                        actor=audit.get("author_id"),
                        activity=x.get("field_name") or x["type"],
                        before=x.get("previous_value"),
                        after=x.get("value"),
                    ),
                )
        return
    if provider == "hubspot":
        for obj in page.get("results", [page]):
            for prop, versions in obj["propertiesWithHistory"].items():
                for x in versions:
                    code = digest([obj["id"], prop, x])
                    yield (
                        code,
                        dict(
                            id=code,
                            case=obj["id"],
                            at=x["timestamp"],
                            activity=prop,
                            after=x["value"],
                            actor=x.get("updatedByUserId"),
                        ),
                    )
        return
    if provider == "airtable":
        for x in page["records"]:
            yield x["id"], dict(x["fields"], id=x["id"])
        return
    if provider in ("make", "zapier", "generic"):
        for i, row in enumerate(page["rows"]):
            yield str(i), row
        return
    check(
        provider
        in ("asana", "trello", "gcal", "outlook", "github", "n8n", "mailchimp"),
        "unknown adapter",
    )
    items = (
        page
        if isinstance(page, list)
        else page[
            {
                "asana": "data",
                "gcal": "items",
                "outlook": "value",
                "n8n": "data",
                "mailchimp": "campaigns",
            }.get(provider, "rows")
        ]
    )
    for i, x in enumerate(items):
        if provider == "asana":
            out = dict(
                id=x["gid"],
                case=context.get("case"),
                at=x["created_at"],
                activity=x["resource_subtype"],
                actor=(x.get("created_by") or {}).get("gid"),
            )
        elif provider == "github":
            out = dict(
                id=x.get("id") or x.get("node_id"),
                case=context.get("case"),
                at=x.get("created_at"),
                activity=x["event"],
                actor=(x.get("actor") or {}).get("login"),
            )
        elif provider == "trello":
            data = x["data"]
            out = dict(
                id=x["id"],
                case=(data.get("card") or {}).get("id"),
                at=x["date"],
                activity=x["type"],
                actor=x.get("idMemberCreator"),
                before=data.get("listBefore", {}).get("name"),
                after=data.get("listAfter", {}).get("name"),
            )
        elif provider in ("gcal", "outlook"):
            start = x.get("start", {})
            date = start.get("dateTime")
            if (
                provider == "outlook"
                and date
                and start.get("timeZone") == "UTC"
                and "+" not in date
                and not date.endswith("Z")
            ):
                date += "Z"
            out = dict(
                id=x["id"],
                case=x.get("recurringEventId") or x.get("seriesMasterId") or x["id"],
                at=x.get("updated")
                or x.get("lastModifiedDateTime")
                or x.get("created")
                or x.get("createdDateTime"),
                due=date or start.get("date"),
                activity="cancelled"
                if x.get("isCancelled") or x.get("status") == "cancelled"
                else "scheduled",
            )
        elif provider == "n8n":
            out = dict(
                id=x["id"],
                case=x["workflowId"],
                at=x.get("stoppedAt") or x.get("startedAt"),
                activity=x.get("status", "unknown"),
                run=x["id"],
            )
        elif provider == "mailchimp":
            out = dict(
                id=x["id"],
                case=x["id"],
                at=x.get("send_time") or x.get("create_time"),
                activity=x["status"],
            )
        else:
            out = x
        yield str(i), out


def collect(binding, fetch, budget=100):
    """The host supplies verified account context. Preserve original response envelopes."""
    check(
        len(binding) == 3
        and binding[2] in ROUTES
        and all(isinstance(v, str) and v for v in binding),
        "binding",
    )
    pages = []
    seen = set()
    cursor = None
    gaps = []
    prior = None
    for _ in range(budget):
        k = digest(cursor)
        if k in seen:
            gaps.append("cursor loop")
            break
        seen.add(k)
        x = fetch(cursor)
        check(x["binding"] == binding and x["cursor"] == cursor, "foreign response")
        if x.get("error"):
            gaps.append("source error")
            break
        if binding[2] == "browser":
            check(x.get("verified") is True, "unverified page")
            if not x.get("continuous") or prior is not None and x.get("first") != prior:
                gaps.append("window discontinuity")
            prior = x.get("last")
            if not prior:
                gaps.append("missing boundary")
        if binding[2] == "events":
            check(x.get("authenticated") is True, "trusted receiver required")
        pages.append(x["body"])
        cursor = x.get("next")
        if cursor is None:
            if x.get("exhausted") is not True:
                gaps.append("unknown continuation")
            break
    else:
        gaps.append("read budget")
    return dict(binding=binding, pages=pages, gaps=gaps, complete=not gaps)


class StopRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def rest(binding, endpoint, authorization, continuation):
    """Exact host-configured GET endpoint. Caller supplies vendor paging policy."""
    target = urlsplit(endpoint)
    check(
        binding[2] == "api"
        and target.scheme == "https"
        and target.hostname
        and not target.username
        and not target.fragment,
        "host",
    )
    opener = build_opener(StopRedirect())

    def fetch(cursor):
        url = endpoint if cursor is None else cursor
        u = urlsplit(url)
        check(
            (u.scheme, u.netloc, u.path) == (target.scheme, target.netloc, target.path)
            and not u.fragment,
            "foreign continuation",
        )
        req = Request(
            url,
            method="GET",
            headers={"Authorization": authorization, "Accept": "application/json"},
        )
        with opener.open(req, timeout=25) as r:
            buf = r.read(16777217)
            check(len(buf) <= 16777216, "page limit")
        data = parse(buf)
        nxt, done = continuation(data)
        return dict(binding=binding, cursor=cursor, body=data, next=nxt, exhausted=done)

    return fetch


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser()
    p.add_argument("log", type=Path)
    p.add_argument("--binding", nargs=3, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    check(a.binding[2] != "events", "event validation must happen in trusted host")
    xs = iter(parse(read(plain(a.log), 64000000)))
    data = collect(a.binding, lambda cursor: next(xs))
    check(next(xs, None) is None, "unread pages")
    with plain(a.out).open("x") as f:
        json.dump(
            [
                dict(
                    binding=data["binding"],
                    page=v,
                    complete=data["complete"],
                    gaps=data["gaps"],
                )
                for v in data["pages"]
            ],
            f,
        )
