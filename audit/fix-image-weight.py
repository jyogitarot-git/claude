#!/usr/bin/env python3
"""
Cuts image weight on jyogi.in (audit findings C4 and H7).

Run from the site root (the folder containing blog/, crystals/, live-darshan/):

    python3 fix-image-weight.py            # preview: what it would build, and the saving
    python3 fix-image-weight.py --apply    # build the WebPs and rewrite the <img> tags

What it does
  - Re-exports each oversized image to WebP at the widths the page actually uses,
    measured in a browser at 1440 / 820 / 390 px:
        blog article images   shown at most  676 px  ->  400, 700, 1400
        product + card images shown at most  382 px  ->  400, 800
  - Rewrites each <img> to carry srcset, sizes, width, height, decoding="async",
    and loading="lazy" on everything below the first image. The first image in the
    document gets fetchpriority="high" instead, since it is usually the LCP element.
  - Never shrinks an image below its original width, and never enlarges one.

Safety
  - Originals are never modified or deleted. New files sit beside them as
    <name>-<width>.webp, so reverting means restoring the HTML alone.
  - Re-running skips WebPs that already exist and are newer than their source.
  - Leaves /live-darshan/ alone: those are already WebP at sensible widths.
  - Leaves the logo, favicons and anything under 60 KB alone.

Needs one WebP encoder: Pillow (pip3 install pillow), cwebp (brew install webp),
or ImageMagick (brew install imagemagick). Nothing else -- pixel dimensions are
read straight out of the file headers, so ImageMagick's `identify` is not required.
"""

import io, os, re, sys, shutil, subprocess, posixpath

APPLY   = "--apply" in sys.argv
QUALITY = 82
for a in sys.argv:
    if a.startswith("--quality="):
        QUALITY = int(a.split("=", 1)[1])
ROOT = os.getcwd()
MIN_BYTES = 60 * 1024          # leave small images alone

# page family -> (widths to generate, sizes attribute), chosen from measured display widths
BLOG  = ([400, 700, 1400], "(max-width: 600px) 92vw, (max-width: 1000px) 80vw, 676px")
CARD  = ([400, 800],       "(max-width: 600px) 90vw, 380px")

def family(html_rel):
    p = html_rel.replace(os.sep, "/")
    if p.startswith("blog/"):
        return BLOG
    if p == "index.html" or p == "crystals.html" or p.startswith("crystals/"):
        return CARD
    return None

SKIP_SRC = re.compile(r"^/(live-darshan/|favicon|apple-touch-icon|logo-mark)", re.I)


# ── encoder ────────────────────────────────────────────────────────────────

ENCODER = None
try:
    from PIL import Image, features
    if features.check("webp"):
        ENCODER = "pillow"
except Exception:
    pass
if ENCODER is None:
    for exe, name in (("cwebp", "cwebp"), ("magick", "magick"), ("convert", "convert")):
        if shutil.which(exe):
            ENCODER = name
            break

def _dims_from_header(path):
    """Read pixel dimensions straight out of the file header. No dependencies."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(32)
            # PNG
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                return (int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big"))
            # GIF
            if head[:4] == b"GIF8":
                return (int.from_bytes(head[6:8], "little"), int.from_bytes(head[8:10], "little"))
            # WebP
            if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
                fh.seek(12)
                chunk = fh.read(8)
                tag = chunk[:4]
                data = fh.read(int.from_bytes(chunk[4:8], "little"))
                if tag == b"VP8X":
                    return (int.from_bytes(data[4:7], "little") + 1,
                            int.from_bytes(data[7:10], "little") + 1)
                if tag == b"VP8 ":
                    return (int.from_bytes(data[6:8], "little") & 0x3FFF,
                            int.from_bytes(data[8:10], "little") & 0x3FFF)
                if tag == b"VP8L":
                    b = int.from_bytes(data[1:5], "little")
                    return ((b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1)
                return None
            # JPEG
            if head[:2] == b"\xff\xd8":
                fh.seek(2)
                while True:
                    b = fh.read(1)
                    if not b:
                        return None
                    if b != b"\xff":
                        continue
                    while b == b"\xff":
                        b = fh.read(1)
                    marker = b[0]
                    if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                        continue
                    seg = fh.read(2)
                    if len(seg) < 2:
                        return None
                    length = int.from_bytes(seg, "big")
                    if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                                  0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                        d = fh.read(5)
                        return (int.from_bytes(d[3:5], "big"), int.from_bytes(d[1:3], "big"))
                    fh.seek(length - 2, 1)
    except Exception:
        return None
    return None


def dimensions(path):
    if ENCODER == "pillow":
        try:
            with Image.open(path) as im:
                return im.size
        except Exception:
            pass
    d = _dims_from_header(path)
    if d and d[0] and d[1]:
        return d
    # macOS built-in, then ImageMagick, if either happens to be there
    for cmd, parse in (
        (["sips", "-g", "pixelWidth", "-g", "pixelHeight", path],
         lambda o: (int(re.search(r"pixelWidth:\s*(\d+)", o).group(1)),
                    int(re.search(r"pixelHeight:\s*(\d+)", o).group(1)))),
        (["identify", "-format", "%w %h", path],
         lambda o: tuple(int(x) for x in o.split()[:2])),
    ):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True)
            if out.returncode == 0:
                return parse(out.stdout)
        except (FileNotFoundError, AttributeError, ValueError, IndexError):
            continue
    return None

def encode(src, dst, width):
    if ENCODER == "pillow":
        with Image.open(src) as im:
            im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
            if im.width > width:
                im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
            im.save(dst, "WEBP", quality=QUALITY, method=6)
        return True
    if ENCODER == "cwebp":
        return subprocess.run(["cwebp", "-quiet", "-q", str(QUALITY), "-resize", str(width), "0",
                               src, "-o", dst]).returncode == 0
    if ENCODER in ("magick", "convert"):
        cmd = ([ENCODER] if ENCODER == "convert" else [ENCODER]) + \
              [src, "-resize", f"{width}x>", "-quality", str(QUALITY), dst]
        return subprocess.run(cmd).returncode == 0
    return False


# ── collect the work ───────────────────────────────────────────────────────

if not os.path.isfile(os.path.join(ROOT, "index.html")):
    print("No index.html here. Run this from the site root.")
    sys.exit(1)
if ENCODER is None:
    print("No WebP encoder found. Install one of:")
    print("    pip3 install pillow         (simplest)")
    print("    brew install webp           (cwebp)")
    print("    brew install imagemagick")
    sys.exit(1)

IMG_TAG = re.compile(r"<img\b[^>]*?>", re.I)
ATTR    = lambda tag, name: (re.search(rf'\b{name}\s*=\s*(["\'])(.*?)\1', tag, re.I | re.S) or [None, None, None])[2]

already = 0      # <img> tags this script has already rewritten
jobs = {}        # source image path -> set of widths
pages = {}       # html rel -> list of (tag, src_abs, widths, sizes, is_first)

for dp, dn, fn in os.walk(ROOT):
    dn[:] = [d for d in dn if d not in {".git", "node_modules", "audit"} and not d.startswith(".")]
    for f in sorted(fn):
        if not f.endswith(".html"):
            continue
        rel = os.path.relpath(os.path.join(dp, f), ROOT)
        fam = family(rel)
        if not fam:
            continue
        widths, sizes = fam
        raw = io.open(os.path.join(dp, f), encoding="utf-8").read()
        body = re.sub(r"<!--[\s\S]*?-->", "", raw)
        seen_first = False
        d = posixpath.dirname(rel.replace(os.sep, "/"))
        base_dir = "/" + (d + "/" if d else "")
        for tag in IMG_TAG.findall(body):
            raw = (ATTR(tag, "src") or "").strip()
            if not raw or "${" in raw or re.match(r"^(https?:|data:)", raw, re.I):
                continue
            # already processed: a srcset, or a src that is one of our own outputs
            if ATTR(tag, "srcset") is not None or re.search(r"-\d+\.webp$", raw, re.I):
                already += 1
                continue
            # resolve relative src (../image/blog/x.png) against this file's directory
            src = raw if raw.startswith("/") else posixpath.normpath(posixpath.join(base_dir, raw))
            if not src.startswith("/"):
                src = "/" + src
            if SKIP_SRC.match(src):
                continue
            disk = os.path.join(ROOT, src.lstrip("/"))
            if not os.path.isfile(disk):
                continue
            if os.path.getsize(disk) < MIN_BYTES:
                continue
            dim = dimensions(disk)
            if not dim:
                continue
            usable = sorted({w for w in widths if w < dim[0]} | {min(max(widths), dim[0])})
            jobs.setdefault(disk, set()).update(usable)
            pages.setdefault(rel, []).append((tag, src, disk, usable, sizes, not seen_first))
            seen_first = True

if not jobs:
    print(f"Nothing to do: no oversized images left to convert."
          + (f"  ({already} <img> tag(s) already carry a srcset from an earlier run.)" if already else ""))
    sys.exit(0)


# ── build the WebPs ────────────────────────────────────────────────────────

print(f"Encoder: {ENCODER}   quality: {QUALITY}\n")
print("Images")
before = after = 0
built = skipped = 0
for disk in sorted(jobs):
    orig = os.path.getsize(disk)
    before += orig
    stem, _ = os.path.splitext(disk)
    produced = []
    for w in sorted(jobs[disk]):
        out = f"{stem}-{w}.webp"
        if os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(disk):
            produced.append((w, out, os.path.getsize(out)))
            skipped += 1
            continue
        if APPLY:
            if not encode(disk, out, w):
                print(f"  FAILED  {os.path.relpath(disk, ROOT)} at {w}px")
                continue
            produced.append((w, out, os.path.getsize(out)))
            built += 1
        else:
            produced.append((w, out, None))
    biggest = produced[-1][2] if produced and produced[-1][2] is not None else None
    after += biggest if biggest is not None else 0
    shown = ", ".join(f"{w}px" for w, _, _ in produced)
    note = f"  {orig//1024:>5} KB -> " + (f"{biggest//1024} KB" if biggest is not None else "(run --apply)")
    print(f"  {os.path.relpath(disk, ROOT):<52} {shown:<22}{note}")


# ── rewrite the <img> tags ─────────────────────────────────────────────────

def rebuild(tag, src, disk, usable, sizes, is_first):
    stem = os.path.splitext(src)[0]
    biggest = max(usable)
    dim = dimensions(disk)
    w = min(biggest, dim[0])
    h = round(dim[1] * w / dim[0])
    srcset = ", ".join(f"{stem}-{x}.webp {x}w" for x in usable)
    keep = {}
    for name in ("alt", "class", "style", "id", "title"):
        v = ATTR(tag, name)
        if v is not None:
            keep[name] = v
    parts = [f'src="{stem}-{biggest}.webp"', f'srcset="{srcset}"', f'sizes="{sizes}"',
             f'width="{w}"', f'height="{h}"']
    parts.append('alt="' + keep.pop("alt", "") + '"')
    for k, v in keep.items():
        parts.append(f'{k}="{v}"')
    parts.append('decoding="async"')
    parts.append('fetchpriority="high"' if is_first else 'loading="lazy"')
    return "<img " + " ".join(parts) + ">"

print("\nMarkup")
touched = 0
for rel, items in sorted(pages.items()):
    full = os.path.join(ROOT, rel)
    text = io.open(full, encoding="utf-8").read()
    n = 0
    for tag, src, disk, usable, sizes, is_first in items:
        if tag not in text:
            continue
        text = text.replace(tag, rebuild(tag, src, disk, usable, sizes, is_first), 1)
        n += 1
    if n:
        touched += 1
        print(f"  {'rewrote' if APPLY else 'would rewrite'}  {rel:<44} {n} <img> tag(s)")
        if APPLY:
            io.open(full, "w", encoding="utf-8").write(text)

print("\n" + "─" * 70)
print(f"  source images            : {len(jobs)}")
print(f"  WebP files {'built' if APPLY else 'to build'}        : {sum(len(v) for v in jobs.values()) - skipped}"
      + (f"  ({skipped} already current)" if skipped else ""))
print(f"  HTML files {'rewritten' if APPLY else 'to rewrite'}    : {touched}")
if already:
    print(f"  <img> left as already done: {already}")
if APPLY and after:
    print(f"  largest-variant weight   : {before//1024} KB -> {after//1024} KB"
          f"   ({100 - after * 100 // before}% smaller)")
    print("  Phones fetch the 400px variant, so the real saving there is larger still.")
print()
print("Applied. Originals left in place; revert by restoring the HTML."
      if APPLY else "Nothing written. Re-run with --apply to build and rewrite.")
