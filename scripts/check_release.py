# Copyright (c) 2026 JG Systems Consulting Ltd. See LICENSE.
# SPDX-License-Identifier: CC0-1.0
"""Release gate for Awesome MBSE (Base + list files + landing truth)."""
import hashlib
import pathlib
import re
import subprocess
import sys

fails: list[str] = []

REQUIRED = [
    "LICENSE", "NOTICE", "README.md", "CHANGELOG.md",
    "RELEASE-INFO.txt", "SECURITY.md", ".gitignore",
    "CONTRIBUTING.md", "CODE_OF_CONDUCT.md", "internal/DISTRIBUTION.md",
    "docs/index.html", "scripts/check_release.py",
    "DESIGN.md", "DESIGN_BRIEF.md",
    "COPYRIGHT", "CITATION.cff",
]
for f in REQUIRED:
    if not pathlib.Path(f).is_file():
        fails.append(f"required file missing: {f}")

CFF_FIELDS = ["cff-version", "message", "title", "authors", "license", "repository-code"]
_cff_path = pathlib.Path("CITATION.cff")
if _cff_path.is_file():
    _cff = _cff_path.read_text(encoding="utf-8")
    _cff_missing = [f for f in CFF_FIELDS if f"{f}:" not in _cff]
    if _cff_missing:
        fails.append(f"CITATION.cff missing fields: {_cff_missing}")
else:
    fails.append("required file missing: CITATION.cff")

tracked = subprocess.run(
    ["git", "ls-files"], capture_output=True, text=True, check=True
).stdout.splitlines()
FORBIDDEN_PATH_PARTS = [
    "__pycache__", ".venv", ".worktrees", ".pytest_cache", ".ruff_cache", ".bak",
]
for f in tracked:
    if any(part in f for part in FORBIDDEN_PATH_PARTS):
        fails.append(f"forbidden tracked path: {f}")

# --- RR-B-37 internal-artifact escape guard: session state and workflow
# batches stay out of origin/main. docs/superpowers tracked history is frozen
# at this baseline; a deliberate add or prune updates the hash below.
NEVER_TRACK = (".zcode/", ".superpowers/")
SUPERPOWERS_BASELINE = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
for f in tracked:
    if f.startswith(NEVER_TRACK):
        fails.append(f"internal artifact tracked (RR-B-37): {f}")
_sp = sorted(f for f in tracked if f.startswith("docs/superpowers/"))
if hashlib.sha256("\n".join(_sp).encode()).hexdigest() != SUPERPOWERS_BASELINE:
    fails.append(
        f"docs/superpowers tracked set changed (RR-B-37): {len(_sp)} files vs "
        "frozen baseline; if deliberate, update SUPERPOWERS_BASELINE"
    )
_gitignore = pathlib.Path(".gitignore").read_text(encoding="utf-8")
for rule in NEVER_TRACK + ("docs/superpowers/",):
    if rule not in _gitignore:
        fails.append(f".gitignore lost the RR-B-37 rule: {rule}")

FORBIDDEN_CONTENT = [
    re.compile(r"BEGIN [A-Z ]*PRIVATE KEY"),
]
SCAN_GLOBS = ["scripts/*.py", "*.md", "*.txt", "*.cff", "docs/**/*.md", "docs/**/*.html"]
scanned = 0
for g in SCAN_GLOBS:
    for path in pathlib.Path(".").glob(g):
        if not path.is_file():
            continue
        scanned += 1
        text = path.read_text(encoding="utf-8", errors="ignore")
        for rx in FORBIDDEN_CONTENT:
            if rx.search(text):
                fails.append(f"forbidden content in {path}: {rx.pattern}")

HEADER_SENTINEL = "Copyright (c) 2026 JG Systems Consulting Ltd"
for path in pathlib.Path("scripts").glob("*.py"):
    head = path.read_text(encoding="utf-8", errors="ignore")[:400]
    if HEADER_SENTINEL not in head:
        fails.append(f"header missing: {path}")
    if "SPDX-License-Identifier: CC0-1.0" not in head:
        fails.append(f"SPDX missing: {path}")

# --- landing truth gate: landing chips, README contents, and site nav vs sources ---


def read_source(path):
    try:
        return pathlib.Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        fails.append(f"unreadable source file: {path}")
        return None


def landing_chip(html, name):
    hits = re.findall(rf"<dt>{re.escape(name)}</dt>\s*<dd>([^<]*)</dd>", html)
    if len(hits) != 1:
        fails.append(f"landing chip missing or ambiguous: {name}")
        return None
    return hits[0].strip()


release_info = read_source("RELEASE-INFO.txt")
readme = read_source("README.md")
html = read_source("docs/index.html")

if release_info is not None:
    # Allow variable spacing after the label (hub RELEASE-INFO uses padded columns).
    version_hits = re.findall(r"(?m)^Version:\s*(\S+)\s*$", release_info)
    if len(version_hits) != 1:
        fails.append(
            f"RELEASE-INFO Version field missing or ambiguous: {len(version_hits)} matches"
        )
    else:
        chip_version = landing_chip(html, "version") if html is not None else None
        if chip_version is not None and chip_version != version_hits[0]:
            fails.append(
                f"landing version chip {chip_version} != RELEASE-INFO Version {version_hits[0]}"
            )

if readme is not None:
    sweep_hits = re.findall(r"!\[Last full sweep: (\d{4}-\d{2})\]", readme)
    if len(sweep_hits) != 1:
        fails.append(f"README sweep badge missing or ambiguous: {len(sweep_hits)} matches")
    else:
        chip_sweep = landing_chip(html, "sweep") if html is not None else None
        if chip_sweep is not None and chip_sweep != sweep_hits[0]:
            fails.append(
                f"landing sweep chip {chip_sweep} != README sweep badge {sweep_hits[0]}"
            )

# Product sections whose grammar-valid bullets count toward the entries chip.
# Model Gallery is a pointer table, not entry bullets. Contents/meta sections excluded.
CURATED_SECTIONS = (
    "Magic Grid & Cameo / CATIA Magic",
    "Broader SysML / MBSE Context",
    "External awesome lists",
)

# Section-index order matches the README Contents product anchors (eight links).
SECTION_INDEX = (
    "List family",
    "Magic Grid & Cameo / CATIA Magic",
    "Model Gallery",
    "Broader SysML / MBSE Context",
    "External awesome lists",
    "Install",
    "Usage",
    "Support & security",
)

# Landing site nav (light template, b1e6c54) is the per-section navigation
# surface; it must list every landing section anchor, in document order.
LANDING_NAV = (
    "status",
    "family",
    "magic-grid",
    "gallery",
    "ecosystem",
    "external",
    "contribute",
    "support",
)

ENTRY_RX = re.compile(r"^- \[[^\]]+\]\(https?://[^)\s]+\)\s+-\s+.+\(\d{4}\)\.?$")


def curated_walk(readme_text):
    """Count grammar-valid bullets under curated headings and tally exact ## hits."""
    count = 0
    heading_hits = {title: 0 for title in CURATED_SECTIONS}
    current = None
    in_fence = False
    for raw in readme_text.splitlines():
        line = raw.strip()
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        stripped = line.strip()
        if stripped.startswith("## ") and not stripped.startswith("###"):
            current = stripped[3:].strip()
            if current in heading_hits:
                heading_hits[current] += 1
            continue
        if current in heading_hits and line and re.match(r"^[-*] \[", line):
            probe = "- " + line[2:] if line.startswith("* ") else line
            if ENTRY_RX.match(probe):
                count += 1
            else:
                fails.append(f"curated entry malformed in {current}: {line[:60]}")
    return count, heading_hits


curated_count = None
heading_hits = {}
if readme is not None:
    curated_count, heading_hits = curated_walk(readme)

chip_entries = landing_chip(html, "entries") if html is not None else None
if chip_entries is not None:
    if not re.fullmatch(r"[0-9]+", chip_entries):
        fails.append(f"landing entries chip not an integer: {chip_entries}")
    elif curated_count is not None and int(chip_entries) != curated_count:
        fails.append(f"landing entries chip {chip_entries} != curated count {curated_count}")


def github_slug(title):
    return re.sub(r"[^\w\s-]", "", title.lower()).strip().replace(" ", "-")


for title, hits in heading_hits.items():
    if hits == 0:
        fails.append(f"curated heading missing from README: {title}")
    elif hits > 1:
        fails.append(f"curated heading duplicated in README ({hits}x): {title}")

# Section-index headings must exist once each in README (index set, not only curated).
if readme is not None:
    index_hits = {title: 0 for title in SECTION_INDEX}
    in_fence = False
    for raw in readme.splitlines():
        line = raw.strip()
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.startswith("## ") and not line.startswith("###"):
            title = line[3:].strip()
            if title in index_hits:
                index_hits[title] += 1
    for title, hits in index_hits.items():
        if hits == 0:
            fails.append(f"section-index heading missing from README: {title}")
        elif hits > 1:
            fails.append(f"section-index heading duplicated in README ({hits}x): {title}")

    # Contents bullets must list SECTION_INDEX in order with valid GitHub slugs;
    # catches a stale or short Contents list (the silent six-vs-eight drift).
    toc = re.findall(r"(?m)^- \[([^\]]+)\]\(#([^)]+)\)\s*$", readme)
    if toc != [(t, github_slug(t)) for t in SECTION_INDEX]:
        fails.append(f"README Contents bullets != SECTION_INDEX: {toc}")

if html is not None:
    nav_blocks = re.findall(r'<nav class="site"[^>]*>(.*?)</nav>', html, re.DOTALL)
    if len(nav_blocks) != 1:
        fails.append(f"landing site nav missing or ambiguous: {len(nav_blocks)} found")
    else:
        nav_frags = re.findall(r'href="#([^"]+)"', nav_blocks[0])
        if nav_frags != list(LANDING_NAV):
            fails.append(f"landing site-nav anchors != expected: {nav_frags}")
    section_ids = re.findall(r'<section id="([^"]+)"', html)
    if section_ids != list(LANDING_NAV):
        fails.append(f"landing section ids != expected: {section_ids}")

# Section landings. One registration list. Missing file or missing element fails closed.
SECTION_LANDINGS = (
    ("magic-grid", "Magic Grid & Cameo / CATIA Magic", "magic-grid", "curated"),
    ("model-gallery", "Model Gallery", "gallery", "table"),
    ("sysml-mbse", "Broader SysML / MBSE Context", "ecosystem", "curated"),
    ("list-family", "List family", "family", "family-table"),
)
HUB_URL = "https://jgsystemsconsulting.github.io/awesome-mbse/"
CARD_URL = "https://jgsystemsconsulting.github.io/awesome-mbse/social-card.png"
REPO_README = "https://github.com/jgsystemsconsulting/awesome-mbse/blob/main/README.md"
DATE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def page_chip(page_html, name, label):
    hits = re.findall(rf"<dt>{re.escape(name)}</dt>\s*<dd>([^<]*)</dd>", page_html)
    if len(hits) != 1:
        fails.append(f"{label} chip missing or ambiguous: {name}")
        return None
    return hits[0].strip()


def masthead_value(page_html, label_text):
    hits = re.findall(
        rf"{re.escape(label_text)}:\s*<b>([^<]*)</b>", page_html
    )
    if label_text == "REV":
        hits = re.findall(r"REV\s*<b>([^<]*)</b>", page_html)
    if len(hits) != 1:
        return None
    return hits[0].strip()


def section_body(readme_text, heading):
    """Lines under one ## heading, fences excluded, until the next ## heading."""
    lines = []
    current = None
    in_fence = False
    for raw in readme_text.splitlines():
        line = raw.strip()
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.startswith("## ") and not line.startswith("###"):
            current = line[3:].strip()
            continue
        if current == heading:
            lines.append(line)
    return lines


def section_count(readme_text, heading, kind):
    body = section_body(readme_text, heading)
    if kind == "curated":
        n = 0
        for line in body:
            if line and re.match(r"^[-*] \[", line):
                probe = "- " + line[2:] if line.startswith("* ") else line
                if ENTRY_RX.match(probe):
                    n += 1
                else:
                    fails.append(f"curated entry malformed in {heading}: {line[:60]}")
        return n
    if kind in ("table", "family-table"):
        n = 0
        for line in body:
            if not line.startswith("|"):
                continue
            cells = [c.strip() for c in line.strip("|").split("|")]
            if not cells or re.match(r"^:?-+:?$", cells[0]):
                continue
            if re.search(r"\[[^\]]+\]\([^)]+\)", cells[0]):
                n += 1
        return n
    fails.append(f"unknown count_kind: {kind}")
    return None


if html is not None and readme is not None:
    hub_version = page_chip(html, "version", "hub")
    hub_sweep = page_chip(html, "sweep", "hub")
    hub_class = masthead_value(html, "CLASSIFICATION")
    hub_licence = masthead_value(html, "LICENCE")
    hub_doc = masthead_value(html, "DOC-ID")
    hub_rev = masthead_value(html, "REV")
    for slug, heading, anchor, kind in SECTION_LANDINGS:
        path = pathlib.Path("docs") / slug / "index.html"
        page = read_source(str(path))
        if page is None:
            fails.append(f"section landing missing: {path}")
            continue
        label = f"landing {slug}"
        if HEADER_SENTINEL not in page[:400]:
            fails.append(f"{label} copyright sentinel missing")
        if "SPDX-License-Identifier: CC0-1.0" not in page[:400]:
            fails.append(f"{label} SPDX missing")
        if len(re.findall(r"<title>", page)) != 1:
            fails.append(f"{label} title missing or ambiguous")
        canonicals = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
        og_urls = re.findall(r'<meta property="og:url" content="([^"]+)"', page)
        want = f"{HUB_URL}{slug}/"
        if canonicals != [want]:
            fails.append(f"{label} canonical != {want}: {canonicals}")
        if og_urls != [want]:
            fails.append(f"{label} og:url != {want}: {og_urls}")
        og_images = re.findall(r'<meta property="og:image" content="([^"]+)"', page)
        tw_images = re.findall(r'<meta name="twitter:image" content="([^"]+)"', page)
        if og_images != [CARD_URL]:
            fails.append(f"{label} og:image != hub card: {og_images}")
        if tw_images != [CARD_URL]:
            fails.append(f"{label} twitter:image != hub card: {tw_images}")
        for meta_tag in ("og:title", "og:description", "twitter:title", "twitter:description"):
            if len(re.findall(rf'<meta (?:property|name)="{meta_tag}" content="[^"]+"', page)) != 1:
                fails.append(f"{label} {meta_tag} missing or duplicated")
        if page_chip(page, "version", label) != hub_version:
            fails.append(f"{label} version chip != hub")
        if page_chip(page, "sweep", label) != hub_sweep:
            fails.append(f"{label} sweep chip != hub")
        if masthead_value(page, "CLASSIFICATION") != hub_class:
            fails.append(f"{label} CLASSIFICATION != hub")
        if masthead_value(page, "LICENCE") != hub_licence:
            fails.append(f"{label} LICENCE != hub")
        if masthead_value(page, "DOC-ID") != hub_doc:
            fails.append(f"{label} DOC-ID != hub")
        if masthead_value(page, "REV") != hub_rev:
            fails.append(f"{label} REV != hub")
        got = page_chip(page, "entries", label)
        expect = section_count(readme, heading, kind)
        if got is None or expect is None or not re.fullmatch(r"[0-9]+", got) or int(got) != expect:
            fails.append(f"{label} entries chip {got} != {kind} count {expect} under {heading}")
        readme_link = f"{REPO_README}#{github_slug(heading)}"
        hub_link = f"../index.html#{anchor}"
        if readme_link not in page:
            fails.append(f"{label} missing README link {readme_link}")
        if hub_link not in page:
            fails.append(f"{label} missing hub link {hub_link}")
        for href in re.findall(r'<a [^>]*href="(https://[^"]+)"', page):
            if href == readme_link or href.split("#")[0] == REPO_README:
                continue
            if href.rstrip("/") == HUB_URL.rstrip("/"):
                continue
            if href in readme:
                continue
            # Site assets and licence links that are not highlights.
            if href.startswith(HUB_URL) or "blob/main/LICENSE" in href:
                continue
            if "labs.jgsystemsconsulting.com" in href:
                continue
            fails.append(f"{label} highlight URL not in README: {href}")
        if f'href="{slug}/"' not in html:
            fails.append(f"hub missing section-page link href=\"{slug}/\"")

    sitemap_path = pathlib.Path("docs/sitemap.xml")
    sitemap = read_source(str(sitemap_path))
    if sitemap is None:
        fails.append("sitemap missing: docs/sitemap.xml")
    else:
        locs = re.findall(r"<loc>([^<]+)</loc>", sitemap)
        want_locs = {HUB_URL} | {f"{HUB_URL}{slug}/" for slug, _, _, _ in SECTION_LANDINGS}
        if set(locs) != want_locs or len(locs) != len(want_locs):
            fails.append(f"sitemap locs != registered pages: {locs}")
        for lastmod in re.findall(r"<lastmod>([^<]+)</lastmod>", sitemap):
            if not DATE_RX.fullmatch(lastmod.strip()):
                fails.append(f"sitemap lastmod not YYYY-MM-DD: {lastmod}")
        if len(re.findall(r"<lastmod>", sitemap)) != len(locs):
            fails.append("sitemap lastmod count != loc count")

if scanned < 1:
    fails.append("SCAN_GLOBS matched zero files")

if fails:
    print("RELEASE GATE FAILED:")
    for f in fails:
        print(f"  - {f}")
    sys.exit(1)
print(f"release gate: PASS (scanned {scanned} files)")
