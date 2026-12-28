"""Read-only technical evidence adapters. Never import or execute collected code."""

import ast, re
from collections import defaultdict
from pathlib import Path
from op_sources import collect
from model import stamp, nonempty
from sources import check, digest, read, plain, parse

VIEWS = dict(
    system="systems",
    project="projects",
    component="components",
    dependency="dependencies",
    build="builds",
    deployment="deployments",
    resource="resources",
    interface="interfaces",
    integration="integrations",
    dataset="datasets",
    flow="lineage",
    authority="authority",
    rule="rules",
    service="services",
    automation="automations",
    agent="agents",
    skill="skills",
    binding="bindings",
    workflow="workflows",
    permission="control",
    right="rights",
    recovery="recovery",
)
FIELDS = dict(
    system="owner",
    project="revision owner",
    component="revision project imports fingerprint",
    dependency="source target relation",
    build="component revision artifact",
    deployment="component revision build slot",
    resource="unit period limit demand owner",
    interface="schema meaning unit identity endpoint",
    integration="source target",
    dataset="schema fields",
    flow="source target transform",
    authority="property purpose dataset",
    rule="trigger condition effect component",
    service="owner plan options",
    automation="trigger actions fingerprint",
    agent="skills count fingerprint runtime",
    skill="skills count fingerprint",
    binding="skills count fingerprint runtime",
    workflow="trigger actions",
    permission="principal operation",
    right="owner expires support",
    recovery="action capability",
    run="capability duration revision",
    receipt="run",
    test="capability expected observed",
    page="url html status robots sitemap",
)
COMMON = "id kind at environment state".split()


def acquire(binding, fetch, convert, budget=50, limit=30000):
    batch = collect(binding, fetch, budget)
    out = []
    for page in batch["pages"]:
        for item in convert(page):
            check(len(out) < limit, "record limit")
            out.append(item)
    return dict(
        records=out, gaps=batch["gaps"], complete=batch["complete"], binding=binding
    )


def scan(root, allow, at, environment):
    """Review only explicitly named local artifacts. Return structural metadata."""
    root = plain(Path(root))
    out = []
    check(len(allow) <= 5000, "file budget")
    for name in sorted(allow):
        path = plain(root / name)
        check(
            root in path.parents
            and not Path(name).is_absolute()
            and ".." not in Path(name).parts,
            "artifact frame",
        )
        data = read(path, 2000000)
        fp = digest(data)

        def emit(key, kind, **kw):
            out.append(
                dict(
                    id=key,
                    kind=kind,
                    at=at,
                    environment=environment,
                    state="observed",
                    **kw,
                )
            )

        if path.suffix == ".py":
            tree = ast.parse(data)
            imports = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Import):
                    imports.update(t.name for t in n.names)
                if isinstance(n, ast.ImportFrom) and n.module:
                    imports.add(n.module)
            emit(
                name, "component", fingerprint=fp, revision=fp, imports=sorted(imports)
            )
        elif path.name == "PROFILE.md":
            emit(name, "agent", fingerprint=fp)
        elif path.name == "SKILL.md":
            m = re.search(r"^name:\s*([A-Za-z0-9_-]+)\s*$", data.decode(), re.M)
            emit(
                name,
                "skill",
                skills=[m[1] if m else path.parent.name],
                count=1,
                fingerprint=fp,
            )
        elif path.suffix == ".json":
            obj = parse(data.decode())
            if "openapi" in obj:
                for route, methods in obj["paths"].items():
                    for method, desc in methods.items():
                        if method in (
                            "get",
                            "post",
                            "put",
                            "delete",
                            "patch",
                            "head",
                            "options",
                        ):
                            emit(
                                name + "#" + method + route,
                                "interface",
                                endpoint=method + " " + route,
                                schema=digest(desc),
                            )
            elif "nodes" in obj:
                emit(
                    name,
                    "automation",
                    actions=[v["type"] for v in obj["nodes"]],
                    fingerprint=fp,
                )
            elif "bomFormat" in obj and obj["bomFormat"] == "CycloneDX":
                for x in obj.get("components", []):
                    emit(
                        x.get("bom-ref", x["name"]),
                        "component",
                        revision=x.get("version", "unknown"),
                    )
                for x in obj.get("dependencies", []):
                    for target in x.get("dependsOn", []):
                        emit(
                            digest([name, x["ref"], target]),
                            "dependency",
                            source=x["ref"],
                            target=target,
                            relation="requires",
                        )
            else:
                emit(name, "component", revision=fp, fingerprint=fp)
                for target in obj.get("dependencies", {}):
                    emit(
                        digest([name, target]),
                        "dependency",
                        source=name,
                        target=target,
                        relation="declared",
                    )
        else:
            emit(name, "component", fingerprint=fp, revision=fp)
    return out


def validate(x, now):
    k = x.get("kind")
    check(
        k in FIELDS and set(COMMON) <= set(x) <= set(COMMON + FIELDS[k].split()),
        "engineering shape",
    )
    check(
        all(nonempty(x[t]) and len(x[t]) <= 512 for t in COMMON)
        and not x["id"].startswith("@"),
        "record identity",
    )
    check(stamp(x["at"]) <= now, "future technical observation")
    for name, v in x.items():
        if name in ("skills", "imports", "actions", "fields", "options"):
            check(
                type(v) is list and all(nonempty(s) and len(s) <= 512 for s in v),
                "metadata list",
            )
        elif name in ("limit", "demand", "count", "duration", "status"):
            check(type(v) is int and v >= 0, "integer measure")
        elif name in ("robots", "sitemap"):
            check(type(v) is bool or v is None, "tri-state")
        elif name in ("observed", "expected"):
            check(type(v) in (str, bool, int), "scalar test")
        else:
            check(
                nonempty(v) and len(v) <= (200000 if name == "html" else 1024),
                "scalar metadata",
            )
        check(
            not re.search(
                r"(?i)(?:-----BEGIN [A-Z ]*PRIVATE KEY|bearer\s+\S+|(?:password|api[_-]?key|access_token)\s*[:=])",
                str(v),
            ),
            "credential-like material",
        )
    required = {
        "dependency": "source target relation",
        "deployment": "component build revision slot",
        "build": "component revision artifact",
        "integration": "source target",
        "authority": "property purpose dataset",
        "flow": "source target",
        "run": "capability",
        "receipt": "run",
        "test": "capability observed expected",
        "page": "url status html",
        "recovery": "action capability",
        "permission": "principal operation",
    }
    check(
        set(required.get(k, "").split()) <= x.keys(), "missing technical evidence field"
    )
    if "expires" in x:
        stamp(x["expires"])
    if k == "page":
        check(
            re.fullmatch(r"https?://[\w.-]+(?::\d+)?/[^?#\s]*", x["url"])
            and 100 <= x["status"] <= 599,
            "response",
        )


def ingest(c, r, units, b, gap):
    f = c["engineering"]
    now = stamp(c["as_of"])
    env = f["environment"]
    check(
        f["sources"]
        and env in c["grant"].get("engineering_environments", [])
        and type(f["ttl_days"]) is int
        and f["ttl_days"] >= 0,
        "technical mandate",
    )
    roots = {v["id"]: v for v in c["roots"] if v.get("engineering")}
    seen = set()
    bank = b["observations"]
    conflicts = set()
    for src in f["sources"]:
        loc = src["source"]
        z = roots[loc.split("/")[0]]
        check(
            loc not in seen
            and not {"finance", "presence", "reader", "operational"} & z.keys()
            and src["retain"] == "approved"
            and all(set(v) <= {"observation"} for v in z["allow"].values()),
            "technical root",
        )
        seen.add(loc)
        rows = units.get(loc, {})
        cov = r["coverage"].get(loc, {})
        ok = (
            bool(rows)
            and src["coverage"] == "complete"
            and src.get("expected", len(rows)) == len(rows)
        )
        b["coverage"][loc] = dict(
            rows=len(rows), complete=ok, status=cov.get("status", "missing")
        )
        if not ok:
            gap(loc, "partial technical coverage")
        mapping = digest(src)
        for at, x in rows.items():
            validate(x, now)
            key = x["id"]
            check(
                x["kind"] in src["kinds"]
                and x["environment"] in c["grant"]["engineering_environments"],
                "foreign technical scope",
            )
            w = dict(source=loc, at=at, digest=cov["digest"], mapping=mapping)
            if key in bank and bank[key]["record"] != x:
                conflicts.add(key)
                bank[key].setdefault("variants", []).append(dict(record=x, proof=w))
                gap(key, "conflicting identity")
                continue
            bank.setdefault(key, dict(record=x, proof=[]))["proof"].append(w)
    current = {}
    stat = defaultdict(int)
    for loc, v in r["coverage"].items():
        if "/" in loc and loc.split("/")[0] in roots:
            check(loc in seen and v["status"] == "read", "unreviewed technical file")
    for key, z in sorted(bank.items()):
        x = z["record"]
        k = x["kind"]
        stat[k] += 1
        z["current"] = (
            key not in conflicts
            and x["environment"] == env
            and (now - stamp(x["at"])).total_seconds() <= 86400 * f["ttl_days"]
            and ("expires" not in x or stamp(x["expires"]) > now)
        )
        if not z["current"]:
            continue
        current[key] = x
        if k in VIEWS:
            b[VIEWS[k]].append(key)
    b["inventory"] = dict(stat)
    return current
