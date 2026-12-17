#!/usr/bin/env bash
# Fixes the critical canonical + hreflang errors found in the jyogi.in audit (C1, C5).
# Run from the site root (the folder containing blog/, crystals/, live-darshan/).
#
#   bash fix-canonical-hreflang.sh          # show what would change
#   bash fix-canonical-hreflang.sh --apply  # write the changes
#
# Every edit is an exact full-line string match, so re-running is safe and a line
# that has already been fixed (or never matched) is reported, not silently skipped.

set -uo pipefail
APPLY=0; [ "${1:-}" = "--apply" ] && APPLY=1
fail=0; changed=0; missed=0

edit() { # edit <file> <exact-old-line> <new-line>
  local f="$1" old="$2" new="$3"
  if [ ! -f "$f" ]; then echo "  MISSING FILE  $f"; fail=1; return; fi
  if ! grep -qxF -- "$old" "$f"; then
    if grep -qxF -- "$new" "$f"; then echo "  already fixed  $f  ${new:0:72}"
    else echo "  NO MATCH      $f  looking for: ${old:0:72}"; missed=1; fi
    return
  fi
  if [ "$APPLY" = 1 ]; then
    python3 - "$f" "$old" "$new" <<'PY'
import sys,io
p,old,new=sys.argv[1],sys.argv[2],sys.argv[3]
s=io.open(p,encoding='utf-8').read()
lines=s.split('\n')
io.open(p,'w',encoding='utf-8').write('\n'.join(new if l==old else l for l in lines))
PY
    echo "  fixed         $f  -> ${new:0:72}"
  else
    echo "  would fix     $f  -> ${new:0:72}"
  fi
  changed=$((changed+1))
}

drop() { # drop <file> <exact-line-to-delete>
  local f="$1" old="$2"
  if [ ! -f "$f" ]; then echo "  MISSING FILE  $f"; fail=1; return; fi
  if ! grep -qxF -- "$old" "$f"; then echo "  already gone   $f  ${old:0:72}"; return; fi
  if [ "$APPLY" = 1 ]; then
    python3 - "$f" "$old" <<'PY'
import sys,io
p,old=sys.argv[1],sys.argv[2]
s=io.open(p,encoding='utf-8').read().split('\n')
io.open(p,'w',encoding='utf-8').write('\n'.join(l for l in s if l!=old))
PY
    echo "  removed       $f  ${old:0:72}"
  else
    echo "  would remove  $f  ${old:0:72}"
  fi
  changed=$((changed+1))
}

echo "=== C1a  blog/mangal-dosha-manglik.html — canonical and og:url name the wrong article ==="
edit blog/mangal-dosha-manglik.html \
 '<link rel="canonical" href="https://jyogi.in/blog/free-kundli-online.html">' \
 '<link rel="canonical" href="https://jyogi.in/blog/mangal-dosha-manglik.html">'
edit blog/mangal-dosha-manglik.html \
 '<meta property="og:url" content="https://jyogi.in/blog/free-kundli-online.html">' \
 '<meta property="og:url" content="https://jyogi.in/blog/mangal-dosha-manglik.html">'

echo
echo "=== C5a  blog/mangal-dosha-manglik.html — 7 hreflang tags, 4 of them the wrong cluster ==="
echo "         replace the free-kundli set with the correct one, drop the duplicate bare codes"
edit blog/mangal-dosha-manglik.html \
 '<link rel="alternate" hreflang="en-IN" href="https://jyogi.in/blog/free-kundli-online.html">' \
 '<link rel="alternate" hreflang="en-IN" href="https://jyogi.in/blog/mangal-dosha-manglik.html">'
edit blog/mangal-dosha-manglik.html \
 '<link rel="alternate" hreflang="hi-IN" href="https://jyogi.in/blog/free-kundli-online-hi.html">' \
 '<link rel="alternate" hreflang="hi-IN" href="https://jyogi.in/blog/mangal-dosha-manglik-hi.html">'
edit blog/mangal-dosha-manglik.html \
 '<link rel="alternate" hreflang="or-IN" href="https://jyogi.in/blog/free-kundli-online-or.html">' \
 '<link rel="alternate" hreflang="or-IN" href="https://jyogi.in/blog/mangal-dosha-manglik-or.html">'
edit blog/mangal-dosha-manglik.html \
 '<link rel="alternate" hreflang="x-default" href="https://jyogi.in/blog/free-kundli-online.html">' \
 '<link rel="alternate" hreflang="x-default" href="https://jyogi.in/blog/mangal-dosha-manglik.html">'
drop blog/mangal-dosha-manglik.html \
 '<link rel="alternate" hreflang="en" href="https://jyogi.in/blog/mangal-dosha-manglik.html">'
drop blog/mangal-dosha-manglik.html \
 '<link rel="alternate" hreflang="hi" href="https://jyogi.in/blog/mangal-dosha-manglik-hi.html">'
drop blog/mangal-dosha-manglik.html \
 '<link rel="alternate" hreflang="or" href="https://jyogi.in/blog/mangal-dosha-manglik-or.html">'

echo
echo "=== C5b  the two Manglik siblings use bare en/hi/or and have no x-default ==="
for f in blog/mangal-dosha-manglik-hi.html blog/mangal-dosha-manglik-or.html; do
  edit "$f" \
   '<link rel="alternate" hreflang="en" href="https://jyogi.in/blog/mangal-dosha-manglik.html">' \
   '<link rel="alternate" hreflang="en-IN" href="https://jyogi.in/blog/mangal-dosha-manglik.html">
<link rel="alternate" hreflang="x-default" href="https://jyogi.in/blog/mangal-dosha-manglik.html">'
  edit "$f" \
   '<link rel="alternate" hreflang="hi" href="https://jyogi.in/blog/mangal-dosha-manglik-hi.html">' \
   '<link rel="alternate" hreflang="hi-IN" href="https://jyogi.in/blog/mangal-dosha-manglik-hi.html">'
  edit "$f" \
   '<link rel="alternate" hreflang="or" href="https://jyogi.in/blog/mangal-dosha-manglik-or.html">' \
   '<link rel="alternate" hreflang="or-IN" href="https://jyogi.in/blog/mangal-dosha-manglik-or.html">'
done

echo
echo "=== C1b  blog/mesha-sankranti-hi.html — canonical, og:url and description are the English page's ==="
edit blog/mesha-sankranti-hi.html \
 '<link rel="canonical" href="https://jyogi.in/blog/mesha-sankranti.html">' \
 '<link rel="canonical" href="https://jyogi.in/blog/mesha-sankranti-hi.html">'
edit blog/mesha-sankranti-hi.html \
 '<meta property="og:url" content="https://jyogi.in/blog/mesha-sankranti.html">' \
 '<meta property="og:url" content="https://jyogi.in/blog/mesha-sankranti-hi.html">'
edit blog/mesha-sankranti-hi.html \
 '<meta name="description" content="When the Sun enters Aries, the cosmic year resets. The astrological and spiritual significance of Mesha Sankranti — and why it matters more than your birthday.">' \
 '<meta name="description" content="जब सूर्य मेष राशि में प्रवेश करता है, तब सौर वर्ष का नया चक्र शुरू होता है। मेष संक्रांति का ज्योतिषीय और आध्यात्मिक महत्व — और यह आपके जन्मदिन से अधिक क्यों मायने रखता है।">'

echo
echo "=== C5c  blog/mesha-sankranti-or.html — bare en/hi/or, no x-default (siblings use en-IN set) ==="
echo "         note: this file is written with attributes in a different order and self-closing tags"
edit blog/mesha-sankranti-or.html \
 '<link href="https://jyogi.in/blog/mesha-sankranti.html" hreflang="en" rel="alternate"/>' \
 '<link href="https://jyogi.in/blog/mesha-sankranti.html" hreflang="en-IN" rel="alternate"/>
<link href="https://jyogi.in/blog/mesha-sankranti.html" hreflang="x-default" rel="alternate"/>'
edit blog/mesha-sankranti-or.html \
 '<link href="https://jyogi.in/blog/mesha-sankranti-hi.html" hreflang="hi" rel="alternate"/>' \
 '<link href="https://jyogi.in/blog/mesha-sankranti-hi.html" hreflang="hi-IN" rel="alternate"/>'
edit blog/mesha-sankranti-or.html \
 '<link href="https://jyogi.in/blog/mesha-sankranti-or.html" hreflang="or" rel="alternate"/>' \
 '<link href="https://jyogi.in/blog/mesha-sankranti-or.html" hreflang="or-IN" rel="alternate"/>'

echo
echo "=== C5d  blog/guru-purnima.html — en-IN points at guru-purnima-en.html, which 404s ==="
edit blog/guru-purnima.html \
 '<link rel="alternate" hreflang="en-IN" href="https://jyogi.in/blog/guru-purnima-en.html">' \
 '<link rel="alternate" hreflang="en-IN" href="https://jyogi.in/blog/guru-purnima.html">'

echo
echo "────────────────────────────────────────────────────────────"
[ "$APPLY" = 1 ] && echo "Applied $changed edit(s)." || echo "$changed edit(s) pending. Re-run with --apply to write them."
[ "$missed" = 1 ] && echo "Some lines did not match — the source may differ from the served HTML. Check those by hand."
[ "$fail" = 1 ] && echo "Some files were not found — are you in the site root?"
exit 0
