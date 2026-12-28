"""Package reviewed business documents only. No network, dependencies or data discovery."""

import argparse, html, os, re, unicodedata, zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from posixpath import normpath, join, dirname
from tempfile import TemporaryDirectory
from shutil import copyfileobj

allowed = set(
    "md txt csv tsv pdf doc docx xls xlsx ppt pptx odt ods odp rtf jpg jpeg heic tif tiff png gif webp mp3 mp4 mov wav m4a webm avi mkv flac vtt srt eml msg epub pages numbers keynotes".split()
)
link = re.compile(r"\[([^\]\n]+)\]\(([^)\n]+)\)")
opaque = re.compile(
    r"(?i)[0-9a-f]{24,}|\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b"
)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def valid(name):
    for part in name.split("/"):
        require(
            re.fullmatch(r"[\w][\w .()-]{0,109}", part)
            and not part.endswith((" ", "."))
            and not opaque.search(part)
            and part.lower().split(".")[0]
            not in {"aux", "prn", "nul", "con", "com1", "lpt1", "workers"},
            "Use a safe descriptive name: " + part,
        )
    require(len(name) < 200, "Shorten this path: " + name)


def resolve(name, to):
    require(
        not to.startswith("/") and "\\" not in to and ":" not in to,
        "Relative links only",
    )
    return normpath(join(dirname(name), to))


def display(text):
    return html.escape(text, quote=True)


def publish(root, slug, out):
    require(re.fullmatch("[a-z0-9][a-z0-9-]{0,54}", slug), "Business name")
    valid(slug)
    require(
        root.is_dir()
        and not root.is_symlink()
        and not out.exists()
        and not out.is_symlink()
        and out.suffix == ".zip"
        and root.resolve() not in out.resolve().parents,
        "Choose a fresh ZIP outside the reviewed folder",
    )
    files = {}
    docs = {}
    seen = {}
    edges = {}

    def walk(folder):
        for p in sorted(folder.iterdir()):
            rel = p.relative_to(root).as_posix()
            valid(rel)
            require(
                not p.is_symlink()
                and not (getattr(p.lstat(), "st_file_attributes", 0) & 1024),
                "No links",
            )
            key = unicodedata.normalize("NFC", rel).casefold()
            require(key not in seen, "Duplicate name")
            seen[key] = rel
            if p.is_dir():
                walk(p)
                continue
            require(
                p.is_file()
                and p.stat().st_nlink == 1
                and p.suffix[1:].lower() in allowed
                and p.stat().st_size > 0,
                "Review file: " + rel,
            )
            files[rel] = p
            if rel.endswith(".md"):
                s = p.read_text(encoding="utf-8-sig")
                require(
                    s.startswith("# ")
                    and not opaque.search(s)
                    and not re.search(r'(?i)\.json\b|^\s*[\[{]"|<[/!a-z]|!\[', s, re.M),
                    "Use readable notes and local links only: " + rel,
                )
                docs[rel] = s

    walk(root)
    require(
        "Start-Here.md" in docs and len(docs) > 1,
        "Write the overview and supporting records",
    )
    for name, s in docs.items():
        edges[name] = {resolve(name, t) for label, t in link.findall(s)}
        require(edges[name] <= files.keys(), "Broken link in " + name)
    reached = set()
    pending = ["Start-Here.md"]
    while pending:
        k = pending.pop()
        if k in reached:
            continue
        reached.add(k)
        pending.extend(edges.get(k, ()))
    require(
        reached == files.keys(), "Unlinked documents: " + str(files.keys() - reached)
    )
    prefix = "venture/" + slug + "/"
    ids = {n: "page" + str(i) for i, n in enumerate(docs)}

    def line(n, s):
        parts = []
        i = 0
        for m in link.finditer(s):
            k = resolve(n, m[2])
            url = "#" + ids[k] if k in ids else quote(prefix + k)
            parts.extend(
                [
                    display(s[i : m.start()]),
                    '<a href="' + url + '">' + display(m[1]) + "</a>",
                ]
            )
            i = m.end()
        return "".join(parts) + display(s[i:])

    body = []
    for n in ["Start-Here.md"] + [k for k in docs if k != "Start-Here.md"]:
        body.append('<article id="' + ids[n] + '">')
        if n != "Start-Here.md":
            body.append('<a href="#' + ids["Start-Here.md"] + '">Back to overview</a>')
        for s in docs[n].splitlines():
            if not s.strip():
                continue
            tag = "h1" if s.startswith("# ") else "h2" if s.startswith("## ") else "p"
            body.append(
                "<"
                + tag
                + ">"
                + line(n, s.lstrip("# ").removeprefix("- "))
                + "</"
                + tag
                + ">"
            )
        body.append("</article>")
    title = display(docs["Start-Here.md"].splitlines()[0][2:])
    page = (
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>"""
        + title
        + """</title><style>body{max-width:46em;margin:0 auto;padding:0 6% 25vh;color:#172f34;background:#fcfaf4;font:18px/1.57 system-ui}article{border-top:4px solid #17685e;margin:2em 0;padding-top:1.5em;overflow-wrap:anywhere}h1{font: bold 2.1em/1.1 Georgia}h2{font-size:1.15em;margin:1.55em 0 .35em}p{margin:.55em 0}a{color:#075f61;text-underline-offset:.2em}article:first-child a{font-weight:650}article:target{border-color:#c55b2d}@media print{article{break-before:page}}</style>"""
        + "".join(body)
        + "</html>"
    )
    with TemporaryDirectory(dir=out.parent) as td:
        tmp = Path(td) / "archive"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("Start-Here.html", page)
            for n, p in files.items():
                z.write(p, prefix + n)
        with zipfile.ZipFile(tmp) as z:
            require(
                z.testzip() is None and len(z.namelist()) == len(files) + 1,
                "Archive integrity",
            )
            for n, p in files.items():
                with p.open("rb") as f, z.open(prefix + n) as g:
                    while True:
                        b = f.read(1048576)
                        require(b == g.read(1048576), "Source changed")
                        if not b:
                            break
                if n in docs:
                    require(
                        p.read_text(encoding="utf-8-sig") == docs[n],
                        "Review changed notes",
                    )
        with out.open("xb") as dst, tmp.open("rb") as src:
            copyfileobj(src, dst)
    return len(files)


if __name__ == "__main__":
    os.umask(0o077)
    a = argparse.ArgumentParser()
    a.add_argument("folder", type=Path)
    a.add_argument("business")
    a.add_argument("archive", type=Path)
    x = a.parse_args()
    print(publish(x.folder, x.business, x.archive), "linked files verified")
