#!/usr/bin/env python3
"""
Gets the site folder ready for git. Looks, reports, and writes nothing but a
proposed .gitignore -- it does not init, add, commit or push.

Run from the site root (the folder containing blog/, crystals/, live-darshan/):

    python3 prep-git.py

It answers the five questions worth answering before the first commit:
  1. Is this already a git repo, and does it have a remote?
  2. How big is it, and is any single file too big for GitHub?
  3. Does anything here look like a credential?
  4. What should be ignored?
  5. What are the exact next commands?

Secret scanning prints the file and line and the kind of match. It never prints
the matched value.
"""

import io, os, re, subprocess, sys

ROOT  = os.getcwd()
SKIPD = {".git", "node_modules", "audit", ".next", "dist", "build", "__pycache__"}

TEXT_EXT   = {".html", ".htm", ".js", ".mjs", ".cjs", ".json", ".css", ".txt", ".md",
              ".xml", ".yml", ".yaml", ".toml", ".sh", ".py", ".env", ".ini", ".cfg"}
SECRET_FILE = re.compile(
    r"(^|/)(\.env(\..*)?|id_rsa|id_dsa|id_ecdsa|id_ed25519|.*\.pem|.*\.key|.*\.p12|"
    r".*\.pfx|.*\.keystore|credentials\.json|service-account.*\.json|"
    r"serviceaccount.*\.json|secrets?\.(json|ya?ml|js|txt))$", re.I)

# name -> (pattern, how sure we are)
SECRET_TEXT = [
    ("private key block",   re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "certain"),
    ("AWS access key id",   re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "certain"),
    ("Google API key",      re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"), "certain"),
    ("Slack token",         re.compile(r"\bxox[abprs]-[0-9A-Za-z-]{10,}"), "certain"),
    ("Stripe secret key",   re.compile(r"\bsk_(?:live|test)_[0-9A-Za-z]{16,}\b"), "certain"),
    ("GitHub token",        re.compile(r"\bgh[pousr]_[0-9A-Za-z]{30,}\b"), "certain"),
    ("OpenAI/Anthropic key",re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{20,}\b"), "certain"),
    ("JWT",                 re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\."), "likely"),
    ("hardcoded password",  re.compile(r"""(?i)\b(?:password|passwd|pwd|passphrase)\s*[:=]\s*["'][^"']{4,}["']"""), "check"),
    ("api key assignment",  re.compile(r"""(?i)\b(?:api[_-]?key|apikey|secret|client[_-]?secret|auth[_-]?token|access[_-]?token)\s*[:=]\s*["'][^"']{8,}["']"""), "check"),
]
# values that look like secrets but are placeholders
PLACEHOLDER = re.compile(
    r"^(?:your|my|xxx+|placeholder|changeme|example|test|demo|dummy|insert|todo|none|null|"
    r"sample|replace|<|\{\{|\$\{)|(?:here|goes_here|_key_here)$", re.I)

def walk():
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = [d for d in dn if d not in SKIPD and not d.startswith(".")]
        for f in fn:
            yield os.path.relpath(os.path.join(dp, f), ROOT).replace(os.sep, "/")

print("=" * 72)
print("  1. Git state")
print("=" * 72)
is_repo = os.path.isdir(os.path.join(ROOT, ".git"))
print(f"  .git present        : {'yes' if is_repo else 'NO -- not a repo yet'}")
if is_repo:
    for label, cmd in (("remotes", ["git", "remote", "-v"]),
                       ("branch", ["git", "rev-parse", "--abbrev-ref", "HEAD"]),
                       ("commits", ["git", "rev-list", "--count", "HEAD"]),
                       ("uncommitted", ["git", "status", "--porcelain"])):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
            v = out.stdout.strip()
            if label == "uncommitted":
                v = f"{len(v.splitlines())} changed file(s)" if v else "clean"
            print(f"  {label:<20}: {v if v else '(none)'}")
        except Exception as e:
            print(f"  {label:<20}: could not read ({e})")

print()
print("=" * 72)
print("  2. Size")
print("=" * 72)
files, total, big = 0, 0, []
by_ext = {}
for rel in walk():
    try:
        n = os.path.getsize(os.path.join(ROOT, rel.replace("/", os.sep)))
    except OSError:
        continue
    files += 1
    total += n
    ext = os.path.splitext(rel)[1].lower() or "(none)"
    e = by_ext.setdefault(ext, [0, 0])
    e[0] += 1
    e[1] += n
    if n > 40 * 1024 * 1024:
        big.append((rel, n))
print(f"  files               : {files}")
print(f"  total               : {total / 1048576:.1f} MB")
for ext, (c, n) in sorted(by_ext.items(), key=lambda kv: -kv[1][1])[:8]:
    print(f"      {ext:<8} {c:>5} files  {n / 1048576:>8.1f} MB")
if big:
    print("\n  Too big for comfort (GitHub warns over 50 MB, refuses over 100 MB):")
    for rel, n in sorted(big, key=lambda x: -x[1]):
        print(f"      {n / 1048576:>7.1f} MB  {rel}")
else:
    print("  No file over 40 MB. Nothing GitHub will object to.")

print()
print("=" * 72)
print("  3. Anything that looks like a credential")
print("=" * 72)
hits, scanned = [], 0
for rel in walk():
    if SECRET_FILE.search(rel):
        hits.append((rel, 0, "file name suggests a credential", "certain"))
        continue
    if os.path.splitext(rel)[1].lower() not in TEXT_EXT:
        continue
    path = os.path.join(ROOT, rel.replace("/", os.sep))
    try:
        if os.path.getsize(path) > 4 * 1024 * 1024:
            continue
        body = io.open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        continue
    scanned += 1
    for ln, line in enumerate(body.splitlines(), 1):
        if len(line) > 4000:
            continue
        for name, pat, sure in SECRET_TEXT:
            m = pat.search(line)
            if not m:
                continue
            tail = m.group(0)
            val = tail.split("=")[-1].split(":")[-1].strip().strip("'\"")
            if sure == "check" and (PLACEHOLDER.search(val) or len(val) < 8):
                continue
            hits.append((rel, ln, name, sure))
print(f"  text files scanned  : {scanned}")
if not hits:
    print("  Nothing found. Still read the admin folder yourself before you push.")
else:
    print(f"  possible findings   : {len(hits)}   (values are not printed)")
    for rel, ln, name, sure in sorted(hits)[:40]:
        where = f"{rel}:{ln}" if ln else rel
        print(f"      [{sure:<7}] {name:<24} {where}")
    if len(hits) > 40:
        print(f"      ... and {len(hits) - 40} more")
    print("\n  'certain' must be dealt with before the first commit -- git keeps it in")
    print("  history forever, even if you delete the file in a later commit.")

print()
print("=" * 72)
print("  4. Proposed .gitignore")
print("=" * 72)
lines = ["# OS and editor noise", ".DS_Store", "._*", "Thumbs.db", "*.swp", ".idea/", ".vscode/",
         "", "# dependencies and build output", "node_modules/", "dist/", "build/", ".next/",
         "__pycache__/", "*.pyc", "", "# never commit credentials", ".env", ".env.*",
         "*.pem", "*.key", "*.p12", "credentials.json", "service-account*.json"]
present = {rel.split("/")[0] for rel in walk()}
extra = [d for d in ("archive", "_reference") if d in present or
         any(r.startswith(d + "/") for r in walk())]
if extra:
    lines += ["", "# stale page copies -- 404 on the live site, no reason to version them",
              "# (drop these two lines if you would rather keep the history)"]
    lines += [d + "/" for d in extra]
proposed = "\n".join(lines) + "\n"
dst = os.path.join(ROOT, ".gitignore")
if os.path.isfile(dst):
    out = os.path.join(ROOT, ".gitignore.proposed")
    io.open(out, "w", encoding="utf-8").write(proposed)
    print("  A .gitignore already exists, so I wrote .gitignore.proposed beside it.")
    print("  Compare them with:  diff .gitignore .gitignore.proposed")
else:
    io.open(dst, "w", encoding="utf-8").write(proposed)
    print("  Written to .gitignore (there wasn't one).")
for l in lines:
    print("      " + l if l else "")

print()
print("=" * 72)
print("  5. Next commands")
print("=" * 72)
certain = [h for h in hits if h[3] == "certain"]
if certain:
    print("  STOP. Deal with the 'certain' findings above first.")
    print("  Once a secret is committed, removing it needs a history rewrite.")
    print()
if not is_repo:
    print("  git init")
    print("  git add -A")
    print("  git status            # read this list before committing")
    print('  git commit -m "Site as deployed, before the audit fixes"')
    print()
    print("  Commit the site as it is FIRST, with none of the audit fixes applied,")
    print("  so there is a commit to return to. Then apply the fixes and commit again.")
    print("  That first commit is the rollback you do not currently have.")
else:
    print("  git status            # read this before anything else")
    print("  git add -A && git commit -m \"...\"")
print()
print("  Pushing needs a remote. Create an EMPTY private repo on GitHub, then:")
print("      git remote add origin git@github.com:<you>/<repo>.git")
print("      git branch -M main")
print("      git push -u origin main")
