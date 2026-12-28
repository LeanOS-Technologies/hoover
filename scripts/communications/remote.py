"""Read-only REST and incremental sync adapters. A host supplies credentials and grants."""

import base64
import hashlib
import hmac
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from messages import b64, check, decode, digest, gmail, outlook

G = "https://gmail.googleapis.com/gmail/v1/users/me"
M = "https://graph.microsoft.com/v1.0/me"


def enc(s):
    check(s and s not in (".", ".."), "bad resource identifier")
    return quote(s, safe="")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


def client(provider, token):
    check(token and not any(c.isspace() for c in token), "missing token")
    op = build_opener(NoRedirect())

    def read(url):
        check(
            url.startswith((G if provider == "gmail" else M) + "/")
            and not any(c in url for c in "\r\n#"),
            "unexpected endpoint",
        )
        headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
        if provider == "outlook":
            headers["Prefer"] = 'IdType="ImmutableId", outlook.body-content-type="text"'
        for i in range(3):
            try:
                with op.open(
                    Request(url, headers=headers, method="GET"), timeout=25
                ) as r:
                    raw = r.read(40 * 1024**2 + 1)
                    check(len(raw) <= 40 * 1024**2, "oversized reply")
                    return decode(raw)
            except HTTPError as e:
                delay = e.headers.get("Retry-After", str(2**i))
                if (
                    i == 2
                    or e.code not in (429, 503)
                    or not delay.isdigit()
                    or int(delay) > 30
                ):
                    raise
                time.sleep(int(delay))

    return read


def continuation(link, path):
    check(
        isinstance(link, str)
        and link.startswith(path + "?")
        and not any(c in link for c in "#\r\n"),
        "unexpected continuation",
    )
    return link


def capture(g, read, job, prior=None):
    provider = g.binding[0]
    google = provider == "gmail"
    query = job.get("query", "")
    folder = job.get("folder", "")
    ids = job.get("ids", [])
    delta = job.get("delta") is True
    check(isinstance(query, str) and isinstance(ids, list), "invalid selectors")
    check(sum(map(bool, [query, folder, ids])) == 1, "one selector required")
    if google:
        check(
            not folder and (not delta or query == "*"),
            "Gmail history requires explicit mailbox scope",
        )
    else:
        check(not delta or folder, "Graph delta requires a folder")
    if query == "*":
        check(job.get("whole_mailbox") is True, "explicit whole-mailbox grant required")
    bound = digest(
        [
            g.binding,
            query,
            folder,
            ids,
            delta,
            job.get("folder_id"),
            job.get("whole_mailbox"),
            job.get("attachments", False),
        ]
    )
    prior = prior or {}
    check(not prior or prior["selector"] == bound, "different selectors")
    calls = 0
    budget = job.get("budget", 200)
    failed = False
    observed = set()
    notices = []
    checkpoint = prior.get("cursor")

    def get(url):
        nonlocal calls, failed
        if calls >= budget:
            failed = True
            g.gap("api", "budget exhausted")
            return
        calls += 1
        try:
            return read(url)
        except HTTPError as e:
            failed = True
            if e.code in (410, 404) and ("/history?" in url or "/delta?" in url):
                g.gap("sync", "reset and rescan authorised scope")
            elif e.code == 401:
                raise ValueError("authorization expired")
            else:
                g.gap("api", "HTTP " + str(e.code))
        except (URLError, TimeoutError):
            failed = True
            g.gap("api", "network unavailable")

    def pages(path, params, initial=None):
        nonlocal failed, checkpoint
        url = initial or path + "?" + urlencode(params)
        seen = set()
        while url:
            if url in seen:
                failed = True
                g.gap("api", "cursor loop")
                return
            seen.add(url)
            reply = get(url)
            if reply is None:
                return
            yield reply
            if google:
                token = reply.get("nextPageToken")
                url = (
                    path + "?" + urlencode(dict(params, pageToken=token))
                    if token
                    else None
                )
                if not url and path.endswith("/history"):
                    check(reply.get("historyId"), "invalid history checkpoint")
                    checkpoint = reply["historyId"]
            else:
                nxt = reply.get("@odata.nextLink")
                url = continuation(nxt, path) if nxt else None
                if not url and path.endswith("/delta"):
                    checkpoint = continuation(reply.get("@odata.deltaLink"), path)

    def one(mid):
        nonlocal failed
        if mid in observed:
            return
        observed.add(mid)
        path = (G if google else M) + "/messages/" + enc(mid)
        x = get(
            path
            + (
                "?format=full"
                if google
                else "?$select=id,conversationId,internetMessageId,internetMessageHeaders,subject,from,sender,toRecipients,ccRecipients,replyTo,body,sentDateTime,receivedDateTime,parentFolderId,isDraft,hasAttachments,categories"
            )
        )
        if x is None:
            return
        check(x["id"] == mid, "wrong response")
        if folder and x.get("parentFolderId") != job.get("folder_id", folder):
            failed = True
            g.gap(mid, "moved outside selected folder or unresolved folder ID")
            return
        if not google and job.get("attachments"):
            x["attachments"] = []
            for a in pages(
                path + "/attachments", {"$select": "id,name,size,contentType,isInline"}
            ):
                x["attachments"].extend(a["value"])
        row = (gmail if google else outlook)(x)
        g.add(row)

    if ids:
        for mid in ids:
            one(mid)
    elif google:
        if delta and checkpoint:
            changes = set()
            for page in pages(
                G + "/history", dict(startHistoryId=checkpoint, maxResults=100)
            ):
                for record in page.get("history", []):
                    for field in (
                        "messagesAdded",
                        "messagesDeleted",
                        "labelsAdded",
                        "labelsRemoved",
                    ):
                        for item in record.get(field, []):
                            mid = item["message"]["id"]
                            if field == "messagesDeleted":
                                notices.append([mid, "reported removal"])
                                changes.discard(mid)
                            else:
                                changes.add(mid)
            for mid in sorted(changes):
                one(mid)
        else:
            if delta:
                profile = get(G + "/profile")
                if profile:
                    checkpoint = profile["historyId"]
            params = {"maxResults": 100}
            if query != "*":
                params["q"] = query
            else:
                params["includeSpamTrash"] = "true"
            for page in pages(G + "/messages", params):
                for item in page.get("messages", []):
                    one(item["id"])
    else:
        path = M + ("/mailFolders/" + enc(folder) if folder else "") + "/messages"
        if delta:
            path += "/delta"
        params = {"$select": "id", "$top": 50}
        if delta:
            params.pop("$top")
        if query and query != "*":
            params["$search"] = '"' + query.replace('"', "") + '"'
        initial = continuation(checkpoint, path) if checkpoint else None
        for page in pages(path, params, initial):
            for item in page["value"]:
                if "@removed" in item:
                    notices.append([item["id"], "removed from folder, check move"])
                else:
                    one(item["id"])
        if query and query != "*":
            g.gap("inventory", "Graph search is bounded")
    if failed:
        g.gap("sync", "checkpoint withheld, repeat from last successful state")
    return dict(
        selector=bound,
        cursor=prior.get("cursor") if failed else checkpoint,
        calls=calls,
        notices=notices,
        complete_run=not failed,
    )


def attachment(provider, read, mid, aid, expected_size=None):
    path = (
        (G if provider == "gmail" else M)
        + "/messages/"
        + enc(mid)
        + "/attachments/"
        + enc(aid)
    )
    r = read(path)
    if provider == "gmail":
        data = b64(r["data"])
    else:
        check(
            r.get("id") == aid
            and r.get("@odata.type") == "#microsoft.graph.fileAttachment",
            "linked or embedded file",
        )
        data = base64.b64decode(r["contentBytes"], validate=True)
    check(
        expected_size is None or len(data) == expected_size, "attachment size mismatch"
    )
    return dict(
        parent=mid,
        id=aid,
        sha256=hashlib.sha256(data).hexdigest(),
        size=len(data),
        coverage="bytes-hashed",
    )


def notifications(provider, packet, context, seen=()):
    """Trusted receiver callback only. Context is supplied independently of the event."""
    check(context.verified and context.provider == provider, "untrusted context")
    keys = set(seen)
    queue = []
    dups = 0
    if provider == "gmail":
        check(packet["subscription"] == context.subscription, "wrong subscription")
        m = packet["message"]
        body = decode(base64.b64decode(m["data"], altchars=b"-_", validate=True))
        check(
            body["emailAddress"].casefold() == context.mailbox.casefold()
            and body.get("historyId"),
            "wrong mailbox",
        )
        events = [m["messageId"]]
    else:
        events = []
        for e in packet["value"]:
            check(
                context.secret
                and hmac.compare_digest(e.get("clientState", ""), context.secret)
                and e["subscriptionId"] == context.subscription
                and e["tenantId"] == context.tenant,
                "unbound notification",
            )
            events.append(
                e.get("id")
                or digest(
                    [
                        e.get("subscriptionId"),
                        e.get("resource"),
                        e.get("changeType"),
                        e.get("resourceData"),
                        e.get("subscriptionExpirationDate"),
                        context.delivery,
                    ]
                )
            )
    for k in events:
        h = digest([provider, context.subscription, k])
        if h in keys:
            dups += 1
            continue
        keys.add(h)
        queue.append(h)
    return dict(seen=sorted(keys), duplicates=dups, refresh=bool(queue), pending=queue)
