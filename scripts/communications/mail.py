"""Private offline runner plus explicitly selected live API reads."""

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from adapters import browser, conversations, host, ingest
from evidence import Ledger
from messages import check, decode, digest
from remote import capture, client


def main():
    a = argparse.ArgumentParser()
    a.add_argument(
        "route",
        choices=["native", "mcp", "browser", "api", "export", "local", "events"],
    )
    a.add_argument("--provider", choices=["gmail", "outlook", "linkedin"], required=True)
    a.add_argument("--scope", required=True)
    a.add_argument("--alias", action="append", default=[])
    a.add_argument("--input", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--prior", type=Path)
    a.add_argument("--claims", type=Path)
    a.add_argument("--readpst", action="store_true")
    a.add_argument("--live", action="store_true")
    q = a.parse_args()
    check(q.provider != "linkedin" or q.route == "browser", "LinkedIn is read in the browser")
    check(
        q.input.exists()
        and not q.input.is_symlink()
        and q.out.parent.is_dir()
        and not q.out.exists()
        and not q.out.is_symlink(),
        "paths",
    )
    check(not q.out.resolve().is_relative_to(q.input.resolve()), "output inside source")
    g = Ledger(q.provider, q.scope, q.route, q.alias)
    prior = decode(q.prior.read_bytes()) if q.prior else {}
    check(not prior or prior["binding"] == g.binding, "scope")
    pending = []
    sync = None
    if q.route in ("local", "export"):
        ingest(g, q.input, q.readpst)
    else:
        doc = decode(q.input.read_bytes())
        check(doc["binding"] == g.binding, "foreign input")
        if q.route == "browser":
            (conversations if q.provider == "linkedin" else browser)(g, doc)
        elif q.route in ("native", "mcp"):
            replies = iter(doc["responses"])
            pending = host(
                g, doc["requests"], lambda r: next(replies), doc.get("budget", 100)
            )
            check(next(replies, None) is None, "unused response")
        else:
            check(
                q.live and doc["job"].get("delta", False) == (q.route == "events"),
                "explicit live mode and matching job required",
            )
            sync = capture(
                g,
                client(q.provider, os.environ["HOOVER_MAIL_TOKEN"]),
                doc["job"],
                prior.get("sync"),
            )
    result = g.finish(prior, decode(q.claims.read_bytes()) if q.claims else [])
    if sync:
        result["progress"]["sync"] = sync
        if q.route == "events":
            result["delta"]["unobserved"] = []
            result["incremental"] = True
    if pending:
        result["pending"] = pending
    tmp = Path(tempfile.mkdtemp(dir=q.out.parent))
    try:
        for name, data in [
            ("result", result),
            ("progress", result["progress"]),
            ("records", result["records"]),
        ]:
            (tmp / (name + ".json")).write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
            )
        (tmp / "READY").write_text(digest(result))
        tmp.rename(q.out)
    except BaseException:
        shutil.rmtree(tmp)
        raise
    print(
        json.dumps(
            {
                k: len(result[k])
                for k in (
                    "messages",
                    "threads",
                    "edges",
                    "relationships",
                    "assets",
                    "gaps",
                    "records",
                )
            }
        )
    )


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except Exception as e:
        sys.exit(
            "Stopped: "
            + type(e).__name__
            + " — check scope, input type, source access and output destination"
        )
