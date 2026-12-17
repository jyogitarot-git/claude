# jyogi.in — handoff to a local Claude Code session

Paste this whole file as your first message in a local session started in
`/Users/jyotirmoygiri/AI_JyogiSystems/JyogiWebsite/jyogi-website-dec17copy`.

## What happened so far

A cloud session audited the live jyogi.in on 17 Dec 2026 by crawling all 49
sitemap URLs plus 135 assets and rendering pages in headless Chromium. It found
29 issues. The full report is at `audit/index.html` on branch
`claude/confident-curie-nv11fg` of `github.com/jyogitarot-git/claude`, and lives
online at https://claude.ai/artifact/4kzxEY7o5t9WWy1RWEvUeS

That session could never reach the site files — Remote Control listed this
folder but the Mac would not serve it to a cloud session, and
`yogikrishna1008/jyogi-website` was not reachable with the connected GitHub
account. So everything was delivered as scripts to run locally.

## State

- This folder: the canonical / hreflang / redirect / broken-link fixes have been
  applied. Image weight has not.
- Live jyogi.in: **none of the fixes are deployed.** It still serves the
  original HTML.
- `github.com/jyogitarot-git/claude`, branch `claude/confident-curie-nv11fg`:
  holds the audit and the four scripts only, no site files.

## Scripts, in order

Each previews by default and writes only with `--apply`. All are idempotent.

1. `fix-canonical-hreflang.sh` — **already run here.** Canonicals and `og:url`
   naming the wrong article on two posts; the self-conflicting seven-tag hreflang
   set on the Manglik cluster; a missing `x-default`; an `en-IN` alternate
   pointing at a 404.
2. `fix-broken-links.py` — `/blog-index.html` and `shani-mantras.html` (never
   published) and four 404 images on the Odia Mesha Sankranti post.
3. `fix-redirect-links.py` — every internal `.html` link, canonical, `og:url`,
   hreflang and JSON-LD URL that goes through a 308; plus a repair to two
   language-switcher scripts (see below).
4. `fix-image-weight.py` — **not yet run.** Builds WebP variants and rewrites
   `<img>` tags with `srcset`, `sizes`, `width`, `height`, `loading` and
   `decoding`. Needs Pillow, cwebp or ImageMagick.

## First jobs for the local session

1. **Put this folder under version control** before anything else. Three rounds
   of scripted edits have been applied and there is no way to undo them.
   If `yogikrishna1008/jyogi-website` is the real remote, check whether this
   folder is a stale copy of it and reconcile before committing.
2. **Deploy what is already fixed.** The live site still has the bad canonicals.
3. **Run `fix-image-weight.py`.** Preview first. It is the largest remaining win:
   `/blog/sade-sati` currently ships 9.1 MB of images to a phone, including a
   single 6.6 MB PNG displayed at 352 px.

## Verified facts worth not re-deriving

- Measured display widths: blog article images 676 px desktop / 650 tablet /
  358 phone. Crystal and card images 369 / 376 / 348. `/live-darshan/` images are
  already correctly sized WebP — leave them alone.
- 46 of 136 `<img>` tags use relative `src` (`../image/blog/...`), the rest are
  root-absolute. A few have an empty `src` and are filled in by JS.
- `/crystals` and the homepage shop grid render their cards client-side from
  `crystals_data.js`. Crawlers see 103 words and no product links, and 14 of 15
  product pages are in no sitemap. This is audit finding C2 and is still open.
- Two language-switcher scripts assumed `.html` was in the URL. On nine blog
  pages that made the theme-toggle button inert; elsewhere the active language
  pill always resolved to English. `fix-redirect-links.py` repairs both.
- `YOUR_FACEBOOK_PAGE_URL` on `/privacy` and `your-logo.svg` on `/numerology`
  look like broken links but sit inside HTML comments. Nothing to fix.

## Still open, in rough priority order

- C2  14 of 15 crystal product pages have no crawl path and no sitemap entry
- C3  sitemap lists two 404s, 27 redirects, and misses 16 live pages
- H5  `/live-darshan/omkareshwar/` and `/iskcon-juhu/` return 200 but their API
      records 404, so live status can never work
- H6  homepage is 731 KB of HTML for 1,525 words — 503 KB of it inline script,
      426 KB of that a single star-field block
- H8  `/nakshatra_explorer_v2` is titled "Nakshatra Explorer" but serves the
      homepage hero, and is the only page with no analytics tag
- M1  `/sessions` meta description is the five characters "Jyogi"
- M3  invalid JSON-LD on `/blog/sade-sati` kills its FAQ rich result
- M9  no HSTS; the CSP is still report-only

## Added 17 Dec, after the image pass ran

**H10 — a broken duplicate is live.** `https://jyogi.in/blog/guru-purnima_en copy`
returns 200, carries `robots="index,follow"`, has the same `<title>` as the real
Guru Purnima article, canonicalises to `guru-purnima.html` (itself a 308), and all
five of its images 404. The crawl could not find it: nothing links to it and it is
not in the sitemap. It surfaced from a listing of the local folder. Added to the
report as H10, so the report now holds 30 findings, 10 of them High.

**Two new scripts.**

- `verify-images.py` — read-only. Confirms every `src` and `srcset` entry resolves
  to a file, no `<img>` lost its `alt`, every `srcset` carries `width`/`height`.
  Skips runtime-built URLs. Expect it to keep reporting the 19 `archive/` and
  `_reference/` refs; those folders 404 on the live site and no script touches them.
- `fix-stray-copies.py` — finds stale page copies by name and folder pattern, and
  never flags a page listed in `sitemap.xml`. Preview by default; `--apply` sets
  `noindex,nofollow`; `--move ../strays` lifts them out of the deploy and refuses
  to move a file something still links to unless `--force`.

**Run order that is tested and works** (the image pass must come last, because the
renames in `fix-broken-links.py` give it four more images to optimise):

    python3 fix-redirect-links.py --apply
    python3 fix-broken-links.py --apply
    python3 fix-image-weight.py --apply
    python3 fix-stray-copies.py          # then --apply or --move
    python3 verify-images.py

**Confirmed done on the user's folder:** `fix-canonical-hreflang.sh` (all 17 edits
were already present) and `fix-image-weight.py` (28 sources, 80 variants, 14 files,
18,640 KB -> 3,823 KB). `fix-redirect-links.py` and `fix-broken-links.py` have NOT
been run there — the four broken Mesha Sankranti images are still referenced.

**Still not deployed.** Everything above lives only in the local folder. jyogi.in
serves the original HTML, and the folder is not in git, so there is no rollback.
