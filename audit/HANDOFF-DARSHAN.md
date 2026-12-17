# Handoff — Live Darshan camera playback, root cause found

Written by a Claude Code **cloud** session on 17 Dec 2026. That session could reach
`jyogi.in` over HTTPS but **not** the user's Mac and **not** the repo
(`yogikrishna1008/jyogi-website` — different GitHub account from the connected one).
So everything below is black-box evidence from production, gathered with `curl`.
Nothing here was inferred from the repository.

The preview host `4769967a.jyogi-afc.pages.dev` was **blocked** by that session's
network policy, so no preview testing was possible. Treat preview as unverified.

---

## TL;DR

The production resolver **is working**. 9 of 11 resolver-backed temples return fresh,
valid, embeddable data right now. The "cameras not working" report has **three
separate causes**, none of which is the resolver being broken:

1. **`www.jyogi.in` 301-redirects every path to `https://jyogi.in/`**, discarding the
   path. On `www`, `/api/darshan/live?temple=X` returns the 731 KB homepage, so
   `r.json()` throws. **Cameras cannot work on `www` at all.** The user was testing
   `www.jyogi.in`.
2. **`iskcon-juhu` and `omkareshwar` return `status:"not_found"`** with HTTP 200 and no
   `channelId` / `checkedAt`, yet both are listed in `auto-live.js` `SLUGS`, so the
   frontend requests them and the validator throws `check_failed`.
3. **localhost and preview have no `/api/*` route**, so the fetch fails there by design.
   Expected, not a bug.

---

## Evidence 1 — the resolver is healthy

`GET https://jyogi.in/api/darshan/live?temple=dwarkadhish` → `200 application/json`:

    status      = 'offline'
    checkedAt   = '2026-12-17T10:45:12.658Z'
    channelId   = 'UCBAvMHZO3BIfMMhOK9LMOYQ'
    keys        = activeSearchIntervalSeconds, channelId, checkedAt,
                  discoveryIntervalSeconds, endedIds, live, recording,
                  refreshAfterSeconds, source, status, upcoming

All fields the validator requires are present and fresh.

## Evidence 2 — camera-by-camera audit (production, 17 Dec ~10:45 UTC)

    temple                http  status     live  rec  embeddable  checkedAt age  channelId
    --------------------------------------------------------------------------------------
    tirumala-balaji       200   live       1     0    True        3.0 min        yes
    mahakaleshwar-ujjain  200   live       1     1    True        3.0 min        yes
    somnath               200   live       1     1    True        3.0 min        yes
    trimbakeshwar         200   offline    0     1    True        3.0 min        yes
    siddhivinayak         200   live       1     1    True        3.0 min        yes
    dwarkadhish           200   offline    0     1    True        3.0 min        yes
    iskcon-mayapur        200   live       1     1    True        3.0 min        yes
    iskcon-vrindavan      200   live       1     1    True        3.0 min        yes
    iskcon-bangalore      200   live       1     1    True        3.0 min        yes
    iskcon-juhu           200   not_found  0     0    -           (none)         MISSING
    omkareshwar           200   not_found  0     0    -           (none)         MISSING
    hare-krishna          200   live       4     4    True        3.0 min        pool

`hare-krishna` pool is live with 4 streams, e.g. Vrindavan Chandrodaya Mandir
(`KH9-7Wn_Afs`, `embeddable: true`, channel `UCFi2lv2x3yo8Ha2jciDzD2w`).

## Evidence 3 — the `www` redirect, the main user-visible fault

    https://www.jyogi.in/                                    301 -> https://jyogi.in/
    https://www.jyogi.in/live-darshan/                       301 -> https://jyogi.in/
    https://www.jyogi.in/blog/sade-sati                      301 -> https://jyogi.in/
    https://www.jyogi.in/sessions.html                       301 -> https://jyogi.in/
    https://www.jyogi.in/api/darshan/live?temple=dwarkadhish  301 -> https://jyogi.in/
    https://www.jyogi.in/crystals_data.js                    301 -> https://jyogi.in/

Every path collapses to the apex **homepage**. The apex sends **no**
`Access-Control-Allow-Origin` (checked with `Origin: https://www.jyogi.in`), so even
if the path survived, a cross-origin fetch from `www` would be blocked.

This is not only a darshan bug. Any shared `www.jyogi.in/blog/...` link lands on the
homepage. Fix it with a Cloudflare redirect rule that **preserves path and query**
(`https://jyogi.in${uri.path}${uri.query}` rather than a static target), or serve
`www` as an alias instead of redirecting.

## Evidence 4 — the frontend contract

`/live-darshan/auto-live.js` (12,799 bytes live), function `snapshot()`:

    fetch('/api/darshan/live?temple='+encodeURIComponent(slug)+(watched?'&video='+...))
    if(!r.ok||!['live','offline','upcoming'].includes(data.status)) throw Error(...)
    checked=Date.parse(data.checkedAt)
    if(!Finite(checked)||Date.now()-checked>10*60*1000||checked>Date.now()+60000) throw 'check_failed'
    if(slug==='hare-krishna'){ ...poolId/lives/recordings/poolVideo checks... }
    else if(data.channelId!==channel) throw Error('check_failed')

The URL is **relative**, so it is same-origin wherever it runs — correct design. The
validator is strict in the right ways: it rejects stale data (>10 min), future
timestamps, and a channel mismatch. `status:"not_found"` fails the `includes` test,
which is why Juhu and Omkareshwar throw rather than degrading quietly.

`SLUGS` in `auto-live.js` covers **11** temples:
tirumala-balaji, mahakaleshwar-ujjain, somnath, trimbakeshwar, siddhivinayak,
dwarkadhish, iskcon-mayapur, iskcon-vrindavan, iskcon-bangalore, iskcon-juhu,
omkareshwar.

The hub renders **16+**: the above plus baidyanath-deoghar, kamakhya,
kashi-vishwanath, shani-shingnapur, vaishno-devi. Those five are link-only by design
and never call the resolver — correct, no action needed.

Scripts on the hub, all at `?v=b9c2831ecb-darshan-resolver-generator-v2`:
`auto-live.js`, `darshan.js`, `hare-krishna.js`, `player.js`,
`vendor/hls-1.6.15.light.min.js`, plus `/js/analytics.js` and `/site_config.js`.

---

## What to fix, in order

1. **The `www` redirect rule.** Highest impact, smallest change, and it is a
   Cloudflare dashboard change, not code. Verify afterwards with:
   `curl -sI "https://www.jyogi.in/blog/sade-sati" | grep -i location`
2. **Juhu and Omkareshwar.** Either add their channels to the resolver, or drop the two
   slugs from `SLUGS` in `auto-live.js` so the cards render link-only like the other
   five. Do **not** overwrite the Worker with the staging-zip version — the earlier
   session established that version drops these two temples entirely.
3. **localhost.** A dev proxy is optional. It only affects local testing, not users.

## What could not be verified from the cloud session

- Real YouTube playback on a real device.
- The preview deployment (host blocked).
- Whether the Worker route is bound to the apex only, or to `www` as well. The 301
  makes this untestable from outside — the redirect fires before any Worker on `www`.
- GA4 actually receiving events.

---

## One thing the deploy plan now has to account for

`radha-krishna-akhand-darshan` no longer contains only the two homepage-trial commits.
The user has since committed SEO and image work from a separate audit on top of it:

    b12b89a  Restore bracelet product images, drop working files from the repo
    2d9689c  Apply audit fixes: WebP variants and srcset on blog and card images (C4, H7)
    90263ab  Homepage trial: consultation-first hero with in-card Darshan player
    54d3484  Radha Krishna Akhand Darshan page, hub link, resolver adapter
    036b8c9  (origin/master) Regenerate Live Darshan with all 16 temples

`2d9689c` is large: 180 files, ~1,582 insertions, ~145,214 deletions. It adds ~80 WebP
variants with `srcset`, deletes the whole `archive/` folder of stale page copies, and
deletes `blog/guru-purnima_en copy.html` — a live, indexable duplicate of the Guru
Purnima article whose five images all 404.

Consequence: **merging this branch no longer measures one change.** It ships the
homepage trial *and* the image/SEO work together. Either accept that and say so in the
trial notes, or split the branch before merging.

Also still open on that branch: `.DS_Store` is tracked and modified, git `user.name` /
`user.email` are unset so commits are attributed to
`jyotirmoygiri@SIPUNs-MacBook-Pro.local`, and `archive/` still holds five tracked
non-HTML backups (`api_bkup.py`, `files/api.py`, `files/vedic_engine.py`,
`index.html_backup1sep7thversion`, `vedic_engine_bkp.py`).

Full detail on the SEO audit: `audit/index.html` (30 findings) in
`github.com/jyogitarot-git/claude`, branch `claude/confident-curie-nv11fg`.
