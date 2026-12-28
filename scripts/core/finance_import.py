"""Pure, bounded statement projections. No network or credential storage."""

import csv, io, json, re
from datetime import datetime
from xml.etree import ElementTree as ET
from sources import check, parse, digest
from finance_sources import minor, mapped


def tabular(data, fmt, columns, defaults, scales):
    check(len(data) <= 16000000, "import budget")
    if fmt == "xlsx":
        import openpyxl, zipfile

        with zipfile.ZipFile(io.BytesIO(data)) as z:
            check(sum(i.file_size for i in z.infolist()) <= 64000000, "expanded size")
        wb = openpyxl.load_workbook(
            io.BytesIO(data), read_only=True, data_only=False, keep_links=False
        )
        try:
            check(len(wb.sheetnames) == 1, "select one sheet")
            rows = []
            for line in wb.active:
                check(
                    len(rows) < 50001
                    and len(line) < 256
                    and all(c.data_type != "f" for c in line),
                    "unresolved formula or size",
                )
                rows.append(["" if c.value is None else str(c.value) for c in line])
        finally:
            wb.close()
    else:
        check(fmt in ("csv", "tsv"), "tabular format")
        rows = list(
            csv.reader(
                io.StringIO(data.decode("utf-8-sig")),
                delimiter="," if fmt == "csv" else "\t",
                strict=True,
            )
        )
    check(
        rows
        and len(rows) <= 50001
        and all(rows[0])
        and len(set(rows[0])) == len(rows[0])
        and set(columns.values()) <= set(rows[0]),
        "headers",
    )
    out = []
    for line in rows[1:]:
        check(len(line) == len(rows[0]), "ragged")
        out.append(mapped(dict(zip(rows[0], line)), columns, defaults, scales))
    return out


def statement(text, fmt, ctx):
    """Single account. Caller confirms statement identity, currency and period before retention."""
    check(len(text) < 8000000 and ctx.get("verified") is True, "statement binding")
    out = []
    cc = ctx["currency"]
    account = ctx["account"]

    def emit(ref, at, amount, pending=False, kind=None):
        check(ref and at and amount is not None, "incomplete movement")
        out.append(
            dict(
                id=digest([ctx["entity"], account, ref]),
                date=at,
                minor=minor(amount, ctx["scale"]),
                kind=kind or ("pending" if pending else "posting"),
                account=account,
                currency=cc,
                entity=ctx["entity"],
            )
        )

    if fmt in ("camt.052", "camt.053", "camt.054"):
        check(not re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.I), "unsafe statement")
        root = ET.fromstring(text)
        for node in root.iter():
            node.tag = node.tag.split("}")[-1]
        check(len(root.findall(".//Acct")) == 1, "split statements by account")
        for node in root.iter("Ntry"):
            amount = node.find("Amt")
            side = node.findtext("CdtDbtInd")
            status = node.findtext("Sts/Cd") or node.findtext("Sts")
            check(
                amount.get("Ccy") == cc
                and side in ("CRDT", "DBIT")
                and status in ("BOOK", "PDNG")
                and not amount.text.startswith("-"),
                "entry",
            )
            day = node.findtext("BookgDt/Dt") or node.findtext("BookgDt/DtTm")
            ref = node.findtext("AcctSvcrRef") or node.findtext("NtryRef")
            check(ref not in (None, "NOTPROVIDED"), "statement reference")
            emit(
                ref,
                day[:10],
                ("-" if side == "DBIT" else "") + amount.text,
                status == "PDNG",
            )
    elif fmt in ("ofx", "qfx"):

        def tag(block, key):
            v = re.search("<" + key + r">\s*([^<\r\n]+)", block, re.I)
            check(v, "missing " + key)
            return v.group(1).strip()

        check(
            tag(text, "CURDEF") == cc and len(re.findall("<CURDEF>", text, re.I)) == 1,
            "currency or account",
        )
        for m in re.finditer(r"<STMTTRN>(.*?)</STMTTRN>", text, re.I | re.S):
            part = m.group(1)
            check("<CORRECT" not in part.upper(), "resolve OFX correction")
            emit(
                tag(part, "FITID"),
                datetime.strptime(tag(part, "DTPOSTED")[:8], "%Y%m%d")
                .date()
                .isoformat(),
                tag(part, "TRNAMT"),
            )
    elif fmt == "mt940":
        check(len(re.findall("(?m)^:25:", text)) == 1, "account boundary")
        for line in text.splitlines():
            if line.startswith(":61:"):
                m = re.fullmatch(
                    r":61:(\d{6})(?:\d{4})?([CD])([0-9]+,[0-9]*)[A-Z][A-Z0-9]{3}.*?//(.+)",
                    line,
                )
                check(m, "unsupported MT940 variant")
                d, side, n, ref = m.groups()
                emit(
                    ref,
                    datetime.strptime(d, "%y%m%d").date().isoformat(),
                    ("-" if side == "D" else "") + n.replace(",", ".").rstrip("."),
                )
    elif fmt == "qif":
        check(text.strip().endswith("^"), "truncated QIF")
        for part in text.split("^"):
            fields = [l for l in part.splitlines() if l and not l.startswith("!")]
            if not fields:
                continue
            q = {l[0]: l[1:] for l in fields}
            check(
                len(fields) == len(q) and "S" not in q, "split or duplicate QIF fields"
            )
            emit(
                q["N"],
                datetime.strptime(q["D"], ctx["date_format"]).date().isoformat(),
                q["T"],
            )
    else:
        raise ValueError("statement dialect")
    check(
        out and len(out) <= 50000 and len({v["id"] for v in out}) == len(out),
        "missing or duplicate entries",
    )
    return out


def processor(rows, ctx):
    """Reviewed balance transaction exports. Separate gross, fee and net, preserve payout membership."""
    out = []
    for row in rows:
        gross, fee, net = (row[k] for k in ("amount", "fee", "net"))
        check(
            all(type(v) is int for v in (gross, fee, net))
            and gross - fee == net
            and fee >= 0,
            "net mismatch",
        )
        kind = {
            "charge": "payment",
            "refund": "refund",
            "dispute": "dispute",
            "payout": "payout",
        }[row["type"]]
        check((gross > 0) == (kind == "payment") and gross != 0, "direction")
        x = dict(
            id=row["id"],
            currency=row["currency"].upper(),
            account=ctx["account"],
            date=row["date"],
            entity=ctx["entity"],
            batch=row["batch"],
        )
        if fee:
            out.append(dict(x, kind="fee", minor=fee, id=x["id"] + "/fee"))
        if kind != "payout":
            x.update(side="in", party=row["party"], ref=row["invoice"])
        out.append(dict(x, minor=abs(gross), kind=kind))
    return out
