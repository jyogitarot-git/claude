#!/usr/bin/env python3
"""
Finds stale page copies sitting in the site folder (audit finding H10).

Run from the site root (the folder containing blog/, crystals/, live-darshan/):

    python3 fix-stray-copies.py                  # report only, writes nothing
    python3 fix-stray-copies.py --apply          # add noindex,nofollow to each stray
    python3 fix-stray-copies.py --move ../strays # lift them out of the folder entirely

Why this exists
  https://jyogi.in/blog/guru-purnima_en copy returns 200, carries
  robots="index,follow" and the same <title> as the real article, and every one
  of its five images is a 404. Nothing links to it and it is not in the sitemap,
  so no crawl could find it -- only a listing of the folder shows it up.

How a file is judged a stray
  Its name matches a backup pattern (copy, backup, bkp, trial, old, "index 2"),
  or it sits under a backup folder (archive/, _reference/). A page listed in
  sitemap.xml is NEVER treated as a stray, whatever it is called.

What --apply changes
  One thing only: the robots meta in <head> becomes noindex,nofollow. An existing
  robots tag is rewritten; otherwise one is inserted after <head>. Nothing else in
  the file is touched, so reverting means putting that one line back.

What --move does instead
  Moves the file out of the site folder, keeping its relative path, so the deploy
  stops carrying it at all. Search engines drop a 404 faster than a noindex page.
  A stray that something still links to is reported and skipped, so --move cannot
  silently break a working link. Pass --force to move those too.
"""

import io, os, re, shutil, sys, posixpath
from xml.etree import ElementTree

APPLY = "--apply" in sys.argv
FORCE = "--force" in sys.argv
MOVE  = None
for i, a in enumerate(sys.argv):
    if a == "--move" and i + 1 < len(sys.argv):
        MOVE = os.path.abspath(sys.argv[i + 1])
    elif a.startswith("--move="):
        MOVE = os.path.abspath(a.split("=", 1)[1])
ROOT = os.getcwd()

NAME_PAT = re.compile(
    r"(?:^|[-_. ])(?:copy|copies|backup|bkp|bak|old|orig|original|draft|"
    r"trial|pre-trial|test|tmp|temp|wip|new\d*|final\d*)(?:[-_. \d]|$)"
    r"|\bcopy\s*\d*\b"
    r"|[-_ ]\d+(?:st|nd|rd|th)?[-_ ]?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)",
    re.I)
DIR_PAT = re.compile(r"^(?:archive|_reference|backup|old|bak|_old|drafts?)(?:/|$)", re.I)

def head_attr(body, name):
    m = re.search(rf'<meta\s+[^>]*name\s*=\s*(["\']){name}\1[^>]*>', body, re.I)
    if not m:
        return None, None
    c = re.search(r'content\s*=\s*(["\'])(.*?)\1', m.group(0), re.I | re.S)
    return m.group(0), (c.group(2) if c else "")

def title_of(body):
    m = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""

def canonical_of(body):
    m = re.search(r'<link\s+[^>]*rel\s*=\s*(["\'])canonical\1[^>]*>', body, re.I)
    if not m:
        return ""
    h = re.search(r'href\s*=\s*(["\'])(.*?)\1', m.group(0), re.I | re.S)
    return h.group(2) if h else ""

# ── what the sitemap claims, so a real page is never mistaken for a copy ────

sitemap_paths = set()
for sm in ("sitemap.xml", "sitemap_index.xml"):
    if os.path.isfile(os.path.join(ROOT, sm)):
        try:
            for el in ElementTree.parse(os.path.join(ROOT, sm)).iter():
                if el.tag.endswith("loc") and el.text:
                    p = re.sub(r"^https?://[^/]+", "", el.text.strip())
                    for c in {p, p + ".html", p.rstrip("/") + "/index.html",
                              (p.rstrip("/") or "") + ".html"}:
                        sitemap_paths.add(c.lstrip("/"))
        except Exception as e:
            print(f"  (could not parse {sm}: {e})")

# ── collect every html file, then split strays from real pages ──────────────

pages = {}
for dp, dn, fn in os.walk(ROOT):
    dn[:] = [d for d in dn if d not in {".git", "node_modules", "audit"} and not d.startswith(".")]
    for f in sorted(fn):
        if not f.lower().endswith(".html"):
            continue
        rel = os.path.relpath(os.path.join(dp, f), ROOT).replace(os.sep, "/")
        try:
            pages[rel] = io.open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()
        except Exception as e:
            print(f"  (could not read {rel}: {e})")

strays, real = [], {}
for rel, body in pages.items():
    in_sitemap = rel in sitemap_paths
    hit_dir  = bool(DIR_PAT.match(rel))
    hit_name = bool(NAME_PAT.search(os.path.basename(rel)[:-5]))
    if not in_sitemap and (hit_dir or hit_name):
        strays.append(rel)
    else:
        real[rel] = body

# which real pages share a title with a stray, so we can name the original
by_title = {}
for rel, body in real.items():
    t = title_of(body)
    if t:
        by_title.setdefault(t, []).append(rel)

# does anything still link to a stray?
def served(p):
    if p == "index.html":
        return "/"
    if p.endswith("/index.html"):
        return "/" + p[: -len("index.html")]
    return "/" + p[:-5] if p.endswith(".html") else "/" + p

linked = {s: [] for s in strays}
all_text = {rel: body for rel, body in pages.items()}
for rel, body in all_text.items():
    if rel in linked:
        continue                      # a stray linking to a stray does not count
    for href in re.findall(r'href\s*=\s*(["\'])(.*?)\1', body, re.I | re.S):
        u = href[1].split("#")[0].split("?")[0].strip()
        if not u or u.startswith(("http", "//", "mailto:", "tel:", "javascript:", "data:")):
            continue
        base = "/" + posixpath.dirname(rel)
        full = u if u.startswith("/") else posixpath.normpath(posixpath.join(base, u))
        for s in strays:
            if full in (served(s), "/" + s):
                linked[s].append(rel)

# ── report ──────────────────────────────────────────────────────────────────

print(f"HTML files        : {len(pages)}")
print(f"In sitemap.xml    : {len(sitemap_paths & set(pages))}" if sitemap_paths
      else "In sitemap.xml    : no sitemap found, name and folder patterns only")
print(f"Stray copies       : {len(strays)}")
if not strays:
    print("\nNothing to do.")
    sys.exit(0)

indexable, folders = [], {}
for s in sorted(strays):
    body = pages[s]
    _, robots = head_attr(body, "robots")
    t   = title_of(body)
    dup = [r for r in by_title.get(t, []) if r != s]
    top = s.split("/")[0] if "/" in s else "(root)"
    folders[top] = folders.get(top, 0) + 1
    flag = robots is None or "noindex" not in (robots or "").lower()
    if flag:
        indexable.append(s)
    print(f"\n  {s}")
    print(f"      robots      : {robots if robots is not None else '(none -> indexable)'}"
          f"{'   <-- INDEXABLE' if flag else ''}")
    if t:
        print(f"      title       : {t[:88]}")
    if dup:
        print(f"      same title  : {', '.join(dup)}")
    c = canonical_of(body)
    if c:
        print(f"      canonical   : {c}")
    if linked[s]:
        print(f"      linked from : {', '.join(sorted(set(linked[s]))[:4])}")

print("\n" + "─" * 70)
print("  by folder  : " + ", ".join(f"{k} {v}" for k, v in sorted(folders.items())))
print(f"  indexable  : {len(indexable)} of {len(strays)}")

# ── act ─────────────────────────────────────────────────────────────────────

if MOVE:
    moved = skipped = 0
    for s in sorted(strays):
        if linked[s] and not FORCE:
            print(f"  skipped (still linked)  {s}")
            skipped += 1
            continue
        dst = os.path.join(MOVE, s.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.move(os.path.join(ROOT, s.replace("/", os.sep)), dst)
        print(f"  moved  {s}")
        moved += 1
    print(f"\n  moved   : {moved}\n  skipped : {skipped}")
    print(f"  Files now in {MOVE}. Put one back by moving it in again.")
    if skipped:
        print("  Skipped files are still linked from a live page. Fix the link, or pass --force.")
elif APPLY:
    changed = 0
    for s in sorted(strays):
        body = pages[s]
        tag, robots = head_attr(body, "robots")
        if robots is not None and "noindex" in robots.lower():
            continue
        if tag:
            new = re.sub(r'content\s*=\s*(["\']).*?\1', 'content="noindex,nofollow"', tag,
                         count=1, flags=re.I | re.S)
            body = body.replace(tag, new, 1)
        else:
            m = re.search(r"<head[^>]*>", body, re.I)
            if not m:
                print(f"  no <head>, skipped  {s}")
                continue
            body = (body[: m.end()]
                    + '\n  <meta name="robots" content="noindex,nofollow">'
                    + body[m.end():])
        io.open(os.path.join(ROOT, s.replace("/", os.sep)), "w", encoding="utf-8").write(body)
        print(f"  noindex  {s}")
        changed += 1
    print(f"\n  files changed : {changed}")
    print("  Removing these from the deploy clears the index faster than noindex does;")
    print("  --move ../strays does that.")
else:
    print("\n  Nothing written.")
    print("    --apply            mark every stray noindex,nofollow")
    print("    --move ../strays   lift them out of the site folder instead")
