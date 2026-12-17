#!/usr/bin/env python3
"""Checks the result of fix-image-weight.py. Run from the site root. Reads only."""
import io, os, re, sys, posixpath

ROOT = os.getcwd()
IMG  = re.compile(r"<img\b[^>]*?>", re.I)
def attr(tag, n):
    m = re.search(rf'\b{n}\s*=\s*(["\'])(.*?)\1', tag, re.I | re.S)
    return m.group(2) if m else None

missing, noalt, nodim, checked, pages = [], [], [], 0, 0
for dp, dn, fn in os.walk(ROOT):
    dn[:] = [d for d in dn if d not in {".git", "node_modules", "audit"} and not d.startswith(".")]
    for f in sorted(fn):
        if not f.endswith(".html"):
            continue
        rel  = os.path.relpath(os.path.join(dp, f), ROOT)
        body = re.sub(r"<!--[\s\S]*?-->", "", io.open(os.path.join(dp, f), encoding="utf-8", errors="replace").read())
        hits = 0
        for tag in IMG.findall(body):
            src = attr(tag, "src") or ""
            # skip URLs a script builds at runtime, and off-site/inline sources
            if (not src or "${" in src or "+" in src or "'" in src or '"' in src
                    or src.startswith(("http://", "https://", "//", "data:"))):
                continue
            hits += 1
            base = "/" + posixpath.dirname(rel.replace(os.sep, "/"))
            cand = [src] + [p.strip().split()[0] for p in (attr(tag, "srcset") or "").split(",") if p.strip()]
            for u in cand:
                full = u if u.startswith("/") else posixpath.normpath(posixpath.join(base, u))
                checked += 1
                if not os.path.isfile(os.path.join(ROOT, full.lstrip("/"))):
                    missing.append((rel, full))
            if attr(tag, "alt") is None:
                noalt.append((rel, src))
            if attr(tag, "srcset") and not (attr(tag, "width") and attr(tag, "height")):
                nodim.append((rel, src))
        if hits:
            pages += 1

def show(title, items):
    print(f"\n{title}: {len(items)}")
    for a, b in items[:25]:
        print(f"    {a}  ->  {b}")
    if len(items) > 25:
        print(f"    ... and {len(items) - 25} more")

print(f"Pages with images : {pages}")
print(f"File references   : {checked}")
show("Missing files (must be 0)", missing)
show("No alt attribute", noalt)
show("srcset without width/height (causes layout shift)", nodim)
print("\nOK" if not missing else "\nFAILED: files above are referenced but not on disk")
sys.exit(1 if missing else 0)
