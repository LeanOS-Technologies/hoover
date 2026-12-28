"""Produce cross-source review pointers only in a common authorised scope."""

import json
import sys
from collections import defaultdict
from pathlib import Path

from evidence import identity
from messages import check, decode


def compare(results):
    check(len(results) > 1, "two results required")
    ids = defaultdict(list)
    people = defaultdict(set)
    claims = defaultdict(list)
    for i, data in enumerate(results):
        for r in data["messages"]:
            if not r["disputed"] and r["internet_id"]:
                ids[r["internet_id"]].append((i, r["anchor"], identity(r)))
        for p in data["relationships"]:
            people[p["address"]].add(i)
        for c in data["records"]:
            claims[c["subject"], c["property"], c["interval"]].append(
                (i, c["id"], c["value"], c["status"])
            )
    return dict(
        bindings=[d["binding"] for d in results],
        addresses=[(p, sorted(v)) for p, v in people.items() if len(v) > 1],
        matches=[
            dict(
                status="possible-copy"
                if len({x[2] for x in v}) == 1
                else "different-projection",
                sources=[x[:2] for x in v],
            )
            for v in ids.values()
            if len({x[0] for x in v}) > 1
        ],
        review=[
            [x[:2] for x in v]
            for v in claims.values()
            if len({x[0] for x in v}) > 1 and len({x[2:] for x in v}) > 1
        ],
    )


if __name__ == "__main__":
    print(json.dumps(compare([decode(Path(p).read_bytes()) for p in sys.argv[1:]])))
