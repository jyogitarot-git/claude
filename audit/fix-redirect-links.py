#!/usr/bin/env python3
"""
Removes the internal .html -> extensionless redirect hop across the jyogi.in site
(audit findings H1 and H2), and repairs the two language/theme scripts that the
extensionless URLs silently broke.

Run from the site root (the folder containing blog/, crystals/, live-darshan/):

    python3 fix-redirect-links.py            # preview, writes nothing
    python3 fix-redirect-links.py --apply    # write the changes

What it changes
  1. Absolute https://jyogi.in/<path>.html  -> served form.
     Covers rel=canonical, og:url, hreflang and every JSON-LD url / @id / item.
  2. <a href="..."> pointing at a .html file -> root-absolute extensionless path.
  3. Root-relative "/path/to/page.html" string literals in inline JS, and the
     CRYSTAL_SLUGS table in crystals_data.js.
  4. The two language-switcher / theme scripts, so they stop depending on ".html"
     being in the URL.

What it deliberately leaves alone
  - Anything under /admin/ (not a search concern, and breaking login is not worth it).
  - Any target whose file does not exist on disk. Those are reported, not rewritten,
    so a broken link stays visibly broken instead of being quietly reshaped.
  - JavaScript property access that merely looks like a path, e.g. chart.html.
"""

import os, re, sys, posixpath, io, difflib

APPLY = "--apply" in sys.argv
ROOT = os.getcwd()
SKIP_DIRS = {".git", "node_modules", ".wrangler", "audit", ".vscode", "dist", "build"}

stats = {"files": 0, "abs": 0, "href": 0, "jsurl": 0, "script": 0, "slash": 0}
unresolved = []       # (file, raw href, resolved path) where the target is missing
skipped_admin = 0


# ── path helpers ────────────────────────────────────────────────────────────

def served(url_path):
    """/blog/x.html -> /blog/x ; /blog/index.html -> /blog/ ; /index.html -> /"""
    if url_path == "/index.html":
        return "/"
    if url_path.endswith("/index.html"):
        return url_path[: -len("index.html")]
    if url_path.endswith(".html"):
        return url_path[:-5]
    return url_path


def exists(url_path):
    rel = url_path.lstrip("/")
    return bool(rel) and os.path.isfile(os.path.join(ROOT, rel))


def file_url_dir(rel_file):
    """Directory the browser resolves relative links against, for this file."""
    return "/" + posixpath.dirname(rel_file.replace(os.sep, "/")) .lstrip("/") + "/" \
        if posixpath.dirname(rel_file.replace(os.sep, "/")) else "/"


def split_suffix(v):
    """Split 'a/b.html#frag?q' into ('a/b.html', '#frag?q')."""
    m = re.search(r"[#?]", v)
    return (v[: m.start()], v[m.start():]) if m else (v, "")


# ── rewriters ───────────────────────────────────────────────────────────────

def rewrite_absolute(text, rel_file):
    """https://jyogi.in/x.html -> https://jyogi.in/x  (canonical, og:url, hreflang, JSON-LD)"""
    global skipped_admin

    def sub(m):
        global skipped_admin
        path = m.group(1)
        if path.startswith("/admin/"):
            skipped_admin += 1
            return m.group(0)
        if not exists(path):
            unresolved.append((rel_file, "https://jyogi.in" + path, path))
            return m.group(0)
        stats["abs"] += 1
        return "https://jyogi.in" + served(path)

    return re.sub(r"https://jyogi\.in(/[^\s\"'<>)\]]*?\.html)(?=[\"'\s<>)\]#?]|$)", sub, text)


def rewrite_anchors(text, rel_file):
    """<a href="...html"> -> root-absolute extensionless"""
    global skipped_admin
    base_dir = file_url_dir(rel_file)

    def sub(m):
        global skipped_admin
        pre, quote, raw, post = m.group(1), m.group(2), m.group(3), m.group(4)
        if re.match(r"^(mailto:|tel:|javascript:|data:|#)", raw, re.I):
            return m.group(0)
        if re.match(r"^https?://", raw, re.I):
            return m.group(0)          # handled by rewrite_absolute
        path, suffix = split_suffix(raw)
        if not path.lower().endswith(".html"):
            # /blog -> /blog/ : a directory index linked without its trailing slash
            cand = path if path.startswith("/") else posixpath.normpath(posixpath.join(base_dir, path))
            if needs_slash(cand):
                stats["slash"] += 1
                return f"{pre}{quote}{cand}/{suffix}{quote}{post}"
            return m.group(0)
        target = path if path.startswith("/") else posixpath.normpath(posixpath.join(base_dir, path))
        if not target.startswith("/"):
            target = "/" + target
        if target.startswith("/admin/"):
            skipped_admin += 1
            return m.group(0)
        if not exists(target):
            unresolved.append((rel_file, raw, target))
            return m.group(0)
        stats["href"] += 1
        return f"{pre}{quote}{served(target)}{suffix}{quote}{post}"

    return re.sub(r"(<a\b[^>]*?\bhref\s*=\s*)([\"'])(.*?)\2([^>]*>)", sub, text, flags=re.I | re.S)


def rewrite_js_urls(text, rel_file):
    """Root-relative "/x/y.html" string literals in inline JS (e.g. the kundli crystal table)."""
    global skipped_admin

    def sub(m):
        global skipped_admin
        quote, path = m.group(1), m.group(2)
        if path.startswith("/admin/"):
            skipped_admin += 1
            return m.group(0)
        if not exists(path):
            unresolved.append((rel_file, path, path))
            return m.group(0)
        stats["jsurl"] += 1
        return f"{quote}{served(path)}{quote}"

    return re.sub(r"([\"'])(/[A-Za-z0-9_\-./]+\.html)\1", sub, text)


def needs_slash(url_path):
    """True for /blog -> /blog/ : a directory index linked without its trailing slash."""
    if not url_path.startswith("/") or url_path.endswith("/"):
        return False
    if re.search(r"\.[A-Za-z0-9]{2,5}$", url_path):
        return False
    rel = url_path.lstrip("/")
    return os.path.isfile(os.path.join(ROOT, rel, "index.html")) \
        and not os.path.isfile(os.path.join(ROOT, rel + ".html"))


def rewrite_dir_slashes(text, rel_file):
    """https://jyogi.in/blog -> https://jyogi.in/blog/  (a redirect hop that is not a .html one)"""
    def sub(m):
        path = m.group(1)
        if path.startswith("/admin/") or not needs_slash(path):
            return m.group(0)
        stats["slash"] += 1
        return "https://jyogi.in" + path + "/"
    return re.sub(r"https://jyogi\.in(/[A-Za-z0-9_\-/.]*[A-Za-z0-9_\-])(?=[\"'\s<>)\]#?]|$)", sub, text)


LANG_SCRIPT_B_OLD = """  if (!file || file.indexOf('.html') === -1) return;

  var base = file.replace(/-hi\\.html$/,'').replace(/-or\\.html$/,'').replace(/\\.html$/,'');
  var currentLang = file.indexOf('-hi.html') > -1 ? 'hi' : (file.indexOf('-or.html') > -1 ? 'or' : 'en');
  var targets = {
    en: base + '.html',
    hi: base + '-hi.html',
    or: base + '-or.html'
  };"""

LANG_SCRIPT_B_NEW = """  if (!file) return;

  var stem = file.replace(/\\.html$/,'');
  var base = stem.replace(/-hi$/,'').replace(/-or$/,'');
  var currentLang = /-hi$/.test(stem) ? 'hi' : (/-or$/.test(stem) ? 'or' : 'en');
  var targets = {
    en: base,
    hi: base + '-hi',
    or: base + '-or'
  };"""

LANG_SCRIPT_A_OLD = """  var currentLang = file.indexOf('-hi.html') > -1 ? 'hi' : (file.indexOf('-or.html') > -1 ? 'or' : 'en');"""

LANG_SCRIPT_A_NEW = """  var stem = file.replace(/\\.html$/,'');
  var currentLang = /-hi$/.test(stem) ? 'hi' : (/-or$/.test(stem) ? 'or' : 'en');"""


def rewrite_lang_scripts(text, rel_file):
    """Make the language switcher and theme toggle work on extensionless URLs."""
    out = text
    if LANG_SCRIPT_B_OLD in out:
        out = out.replace(LANG_SCRIPT_B_OLD, LANG_SCRIPT_B_NEW)
        stats["script"] += 1
    if LANG_SCRIPT_A_OLD in out:
        out = out.replace(LANG_SCRIPT_A_OLD, LANG_SCRIPT_A_NEW)
        stats["script"] += 1
    return out


def rewrite_crystal_slugs(text):
    """CRYSTAL_SLUGS: 'crystals/x.html' -> '/crystals/x'"""
    def sub(m):
        quote, path = m.group(1), m.group(2)
        if not exists("/" + path):
            unresolved.append(("crystals_data.js", path, "/" + path))
            return m.group(0)
        stats["jsurl"] += 1
        return f"{quote}{served('/' + path)}{quote}"
    return re.sub(r"([\"'])(crystals/[A-Za-z0-9_\-]+\.html)\1", sub, text)


# ── walk ────────────────────────────────────────────────────────────────────

def process(rel_file):
    full = os.path.join(ROOT, rel_file)
    try:
        original = io.open(full, encoding="utf-8").read()
    except (UnicodeDecodeError, OSError):
        return
    out = original
    if rel_file.endswith(".html"):
        out = rewrite_lang_scripts(out, rel_file)
        out = rewrite_absolute(out, rel_file)
        out = rewrite_dir_slashes(out, rel_file)
        out = rewrite_anchors(out, rel_file)
        out = rewrite_js_urls(out, rel_file)
    elif rel_file.replace(os.sep, "/") == "crystals_data.js":
        out = rewrite_crystal_slugs(out)
        out = rewrite_js_urls(out, rel_file)
    if out == original:
        return
    stats["files"] += 1
    n = sum(1 for _ in difflib.unified_diff(original.split("\n"), out.split("\n"), n=0)
            if _.startswith("+") and not _.startswith("+++"))
    print(f"  {'wrote  ' if APPLY else 'would change'}  {rel_file}  ({n} line(s))")
    if APPLY:
        io.open(full, "w", encoding="utf-8").write(out)


targets = []
for dirpath, dirnames, filenames in os.walk(ROOT):
    dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
    for fn in filenames:
        rel = os.path.relpath(os.path.join(dirpath, fn), ROOT)
        if fn.endswith(".html") or rel.replace(os.sep, "/") == "crystals_data.js":
            targets.append(rel)

if not os.path.isfile(os.path.join(ROOT, "index.html")):
    print("No index.html here. Run this from the site root.")
    sys.exit(1)

print(f"Scanning {len(targets)} file(s) under {ROOT}\n")
for rel in sorted(targets):
    process(rel)

print("\n" + "─" * 62)
print(f"  absolute jyogi.in URLs rewritten : {stats['abs']}")
print(f"  <a href> links rewritten         : {stats['href']}")
print(f"  JS URL strings rewritten         : {stats['jsurl']}")
print(f"  directory links given a slash    : {stats['slash']}")
print(f"  language/theme scripts repaired  : {stats['script']}")
print(f"  files touched                    : {stats['files']}")
if skipped_admin:
    print(f"  /admin/ references left alone    : {skipped_admin}")

if unresolved:
    print(f"\n  LEFT UNCHANGED — target file does not exist ({len(unresolved)}):")
    seen = set()
    for f, raw, target in unresolved:
        k = (raw, target)
        if k in seen:
            continue
        seen.add(k)
        src = sorted({a for a, b, c in unresolved if (b, c) == k})
        print(f"    {raw}  ->  {target}")
        print(f"        in: {', '.join(src[:4])}{' …' if len(src) > 4 else ''}")

print()
print("Applied." if APPLY else "Nothing written. Re-run with --apply to write these changes.")
