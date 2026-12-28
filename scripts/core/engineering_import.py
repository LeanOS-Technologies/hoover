"""Metadata-only projections from host-approved exports. No checkout, network access or script execution."""

from collections import Counter
from datetime import datetime, timezone
from sources import digest, check
from engineering_sources import validate
from model import stamp


def convert(family, payload, environment, at, namespace):
    out = []

    def put(k, ref, state="observed", **fields):
        row = dict(
            kind=k,
            id=namespace + "/" + ref,
            environment=environment,
            state=state,
            at=fields.pop("at", at),
            **fields,
        )
        validate(row, stamp(at))
        out.append(row)

    def node(name):
        return namespace + "/" + name

    if family == "repository":
        put("project", "repo", owner=payload["owner"], revision=payload["revision"])
        for a in payload["files"]:
            put(
                "component",
                a["path"],
                project=node("repo"),
                revision=payload["revision"],
                fingerprint=a["digest"],
            )
    elif family == "lineage":
        job = payload["job"]
        transform = job["namespace"] + "/" + job["name"]

        def dataset(x):
            return x["namespace"] + "/" + x["name"]

        ids = {dataset(x) for x in payload["inputs"] + payload["outputs"]}
        for i in sorted(ids):
            put("dataset", i)
        check(
            len(payload["inputs"]) * len(payload["outputs"]) <= 10000, "lineage budget"
        )
        for a in payload["inputs"]:
            for b in payload["outputs"]:
                put(
                    "flow",
                    digest([transform, dataset(a), dataset(b)]),
                    source=node(dataset(a)),
                    target=node(dataset(b)),
                    transform=transform,
                )
    elif family == "spans":
        for group in payload["resourceSpans"]:
            for scope in group["scopeSpans"]:
                for s in scope["spans"]:
                    start = int(s["startTimeUnixNano"])
                    end = int(s["endTimeUnixNano"])
                    check(end >= start, "span duration")
                    status = {
                        2: "failed",
                        1: "finished",
                        "STATUS_CODE_ERROR": "failed",
                        "STATUS_CODE_OK": "finished",
                    }.get(s.get("status", {}).get("code"), "unknown")
                    put(
                        "run",
                        s["traceId"] + "/" + s["spanId"],
                        status,
                        at=datetime.fromtimestamp(
                            end // 1000000000, timezone.utc
                        ).isoformat(),
                        capability=s["name"],
                        duration=(end - start) // 1000000,
                    )
    elif family == "provenance":
        for artifact in payload["subject"]:
            ref = artifact["digest"]["sha256"]
            put(
                "build",
                ref,
                component=node(payload["source_component"]),
                revision=payload["source_revision"],
                artifact=ref,
            )
    elif family == "schema":
        for t in payload:
            put(
                "dataset",
                t["table"],
                fields=[x["name"] for x in t["columns"]],
                schema=digest(t["columns"]),
            )
    elif family == "spreadsheet":
        for sheet in payload:
            # Retain function names and a content fingerprint, never cells or result values.
            import re

            formulas = sheet["formulas"]
            functions = sorted(
                {
                    v.upper()
                    for formula in formulas
                    for v in re.findall(r"([A-Za-z][A-Za-z0-9_.]*)\s*\(", formula)
                }
            )
            put(
                "automation",
                sheet["sheet"],
                actions=functions,
                fingerprint=digest(formulas),
            )
    elif family == "installation":
        for op, v in sorted(payload.items()):
            put(
                "binding",
                op,
                skills=[v["skill"]],
                runtime=v["worker"],
                count=1,
                fingerprint=digest(v),
            )
    else:
        raise ValueError("unknown technical dialect")
    check(
        len(out) <= 30000 and len({r["id"] for r in out}) == len(out),
        "duplicate ID or size",
    )
    return out
