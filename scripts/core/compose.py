"""Draft an inert extension of an existing Hoover case. No granted readers or worker writes."""

import argparse
import json
import os
import sys
from pathlib import Path

from sources import check, digest, overlaps, parse, plain, read
from unify import capture


def compose(case, inputs):
    folder = case.parent
    c = parse(read(case, 16000000))
    used = {x["id"] for x in c["roots"]}
    paths = [plain(folder / x["path"]) for x in c["roots"]]
    for id, family, source in inputs:
        check(
            id.isidentifier()
            and id not in used
            and family in ("sessions", "workspaces", "communications"),
            "reader identity",
        )
        path = plain(source)
        check(
            path.is_dir() and not any(overlaps(path, q) for q in paths),
            "source overlap",
        )
        rows = parse(read(path / "records.json", 4000000))
        check(isinstance(rows, list), "record array")

        def load(name):
            return parse(read(path / name, 128 * 1024**2))

        binding = (
            [load("inventory.json")["scope"]]
            if family == "sessions"
            else load("result.json")["binding"]
        )
        spec = dict(family=family, binding=binding, reviewed=digest(rows), map=[])
        capture(path, spec, rows, {})
        props = set()
        for r in rows:
            pair = (r["property"], r["status"])
            if pair in props:
                continue
            props.add(pair)
            spec["map"].append(
                {"property": pair[0], "status": pair[1], "target": pair[0], "for": []}
            )
        c["roots"].append(
            {
                "id": id,
                "path": os.path.relpath(path, folder),
                "formats": ["json"],
                "for": [],
                "allow": {k: ["report"] for k, _ in sorted(props)},
                "reader": spec,
            }
        )
        paths.append(path)
        used.add(id)
    c.update(
        grant={},
        approvals={},
        actor="",
        mandate="",
        as_of="",
        purpose="",
        mode="export",
        strategy="standalone",
    )
    for k in ("checkpoint", "ledger", "adopted_root", "ownership", "installed_root"):
        c.pop(k, None)
    return c


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("case", type=Path)
    parser.add_argument(
        "--capture",
        action="append",
        nargs=3,
        metavar=("ROOT", "FAMILY", "DIRECTORY"),
        required=True,
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        case = plain(args.case)
        dest = plain(args.out)
        check(
            dest.parent == case.parent and not dest.exists(),
            "fresh adjacent plan required",
        )
        draft = compose(case, args.capture)
        check(
            all(
                not overlaps(dest, plain(case.parent / x["path"]))
                for x in draft["roots"]
            ),
            "output inside evidence",
        )
        with dest.open("x", encoding="utf8") as f:
            json.dump(draft, f, ensure_ascii=False, indent=2)
    except Exception as e:
        sys.exit(
            "Draft failed. Check source scope, records, verified captures and destination. "
            + type(e).__name__
        )
