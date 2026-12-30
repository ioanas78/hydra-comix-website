#!/usr/bin/env python3
"""HydraComix site builder.

Reads Website-multilanguage-translations.xlsx and generates every page of the site, in every
language whose 'Site status' is Live, plus sitemap.xml.

    python build.py            # build, then print a report of anything missing

Standard library only — no pip installs needed. Nothing is written if a hard error is found.
"""
import datetime
import html
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORKBOOK = ROOT / "Website-multilanguage-translations.xlsx"
BASE_URL = "https://www.hydra-comix.com/"
AUTHOR = "David Alexandru"
VIDEO_UPLOAD_DATE = "2026-04-28"
SEE_EDITIONS = "→ see Editions sheet"
OG_LOCALE = {"en": "en_GB", "it": "it_IT", "es": "es_ES", "fr": "fr_FR", "de": "de_DE",
             "da": "da_DK", "no": "nb_NO", "fi": "fi_FI", "sv": "sv_SE"}
PAGES = {"home": "index.html", "golden-era": "golden-era.html", "about": "about.html"}
BADGE_CLASS = {"books.featuredBadge": "featured", "books.newBadge": "is-new"}
CATEGORIES = [("Colouring", "colouring"), ("Comic", "comics")]     # (Books sheet value, section id / key prefix)

ERRORS = []                 # hard errors: nothing is written
WARNINGS = []               # reported, build still succeeds
MISSING = {}                # lang -> set of untranslated Site Text keys


# ════════════════════════════ Reading the workbook ════════════════════════════

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def _col_index(ref):
    letters = re.match(r"[A-Z]+", ref).group()
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(path):
    """Return {sheet name: [row, ...]} where each row is a list of stripped strings."""
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
                parts = si.findall("m:t", NS) + si.findall("m:r/m:t", NS)
                shared.append("".join(t.text or "" for t in parts))
        rels = {r.get("Id"): r.get("Target") for r in
                ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).iter(REL_NS + "Relationship")}
        sheets = {}
        for sh in ET.fromstring(z.read("xl/workbook.xml")).findall("m:sheets/m:sheet", NS):
            target = rels[sh.get("{%s}id" % NS["r"])].lstrip("/")
            target = target if target.startswith("xl/") else "xl/" + target
            rows = []
            for row in ET.fromstring(z.read(target)).findall("m:sheetData/m:row", NS):
                values = {}
                for c in row.findall("m:c", NS):
                    kind, v = c.get("t"), c.find("m:v", NS)
                    if kind == "s":
                        val = shared[int(v.text)]
                    elif kind == "inlineStr":
                        val = "".join(t.text or "" for t in c.iter("{%s}t" % NS["m"]))
                    else:
                        val = v.text if v is not None else ""
                        if kind in (None, "n") and re.fullmatch(r"-?\d+\.0", val or ""):
                            val = val[:-2]
                    values[_col_index(c.get("r"))] = (val or "").strip()
                idx = int(row.get("r")) - 1
                while len(rows) < idx:
                    rows.append([])
                rows.append([values.get(i, "") for i in range(max(values) + 1)] if values else [])
            sheets[sh.get("name")] = rows
    return sheets


def records(sheets, name, key_col):
    """Sheet -> list of {header: value} dicts, skipping rows with an empty key column."""
    if name not in sheets:
        ERRORS.append(f"Sheet '{name}' is missing from the workbook.")
        return []
    header, *body = sheets[name]
    if key_col not in header:
        ERRORS.append(f"Sheet '{name}' has no '{key_col}' column (header row changed?).")
        return []
    out = []
    for row in body:
        rec = {h: (row[i] if i < len(row) else "") for i, h in enumerate(header) if h}
        if rec.get(key_col):
            out.append(rec)
    return out


def lang_columns(rec, codes):
    """Pick the per-language columns ('EN English', 'IT Italiano', ...) out of a record."""
    out = {}
    for h, v in rec.items():
        code = h.split(" ")[0].lower()
        if code in codes:
            out[code] = v
    return out


# ════════════════════════════ Helpers ════════════════════════════

def h(s):
    return html.escape(s or "", quote=True)


def rich(s):
    """Escape, then turn **bold** into <strong>."""
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", h(s))


def plain(s):
    return (s or "").replace("**", "")


def image_size(rel_path):
    """(width, height) of a JPG/PNG in the repo, or None."""
    p = ROOT / rel_path
    if not p.is_file():
        return None
    data = p.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0x01, 0xFF) or 0xD0 <= marker <= 0xD7:
            i += 1 if marker == 0xFF else 2
            continue
        seg_len = struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            height, width = struct.unpack(">HH", data[i + 5:i + 9])
            return width, height
        i += 2 + seg_len
    return None


def is_link(s):
    return (s or "").startswith("http")


def flag_img(ctx, lang, size=15):
    """<img> for a language's flag (assets/images/flags/<cc>.svg, cc taken from the Flag emoji on the
    Languages sheet) — emoji flags show as plain letters on Windows. Falls back to the emoji."""
    cc = "".join(chr(ord(c) - 0x1F1E6 + 97) for c in lang.get("Flag", "") if 0x1F1E6 <= ord(c) <= 0x1F1FF)
    path = f"assets/images/flags/{cc}.svg"
    if not cc or not (ROOT / path).is_file():
        return h(lang.get("Flag", ""))
    return f'<img class="flag" src="{ctx.asset(path)}" alt="" height="{size}" />'


def jsonld(obj):
    text = json.dumps(obj, ensure_ascii=False, indent=2).replace("</", "<\\/")
    text = "\n".join("  " + line for line in text.splitlines())
    return f'  <script type="application/ld+json">\n{text}\n  </script>'


AMAZON_SVG = ('<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="M.045 18.02c.072-.116.187-.124.348-.022 3.636 2.11 7.594 3.166 11.87 3.166 2.852 0 5.668-.533 8.447-1.595l.315-.14c.138-.06.234-.1.293-.13.226-.088.39.025.293.226-.236.506-1.136 1.308-2.693 2.406-1.555 1.1-3.3 1.65-5.234 1.65-2.007 0-3.87-.527-5.585-1.583-1.715-1.055-2.955-2.345-3.72-3.873-.08-.156-.056-.28.052-.388zM12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S18.627 0 12 0zm0 21.6C6.48 21.6 2.4 17.52 2.4 12S6.48 2.4 12 2.4 21.6 6.48 21.6 12 17.52 21.6 12 21.6z"/></svg>')
AMAZON_SVG_LARGE = ('<svg class="amazon-icon-large" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">\n'
                    '        <path d="M.045 18.02c.072-.116.187-.124.348-.022 3.636 2.11 7.594 3.166 11.87 3.166 2.852 0 5.668-.533 8.447-1.595l.315-.14c.138-.06.234-.1.293-.13.226-.088.39.025.293.226-.236.506-1.136 1.308-2.693 2.406-1.555 1.1-3.3 1.65-5.234 1.65-2.007 0-3.87-.527-5.585-1.583-1.715-1.055-2.955-2.345-3.72-3.873-.08-.156-.056-.28.052-.388.108-.108.228-.176.614-.716zM6.523 11.19c0 .87.23 1.568.687 2.088.457.52 1.063.78 1.816.78.758 0 1.387-.267 1.89-.804.503-.536.755-1.25.755-2.138 0-.886-.248-1.596-.745-2.13-.497-.534-1.117-.8-1.86-.8-.736 0-1.352.27-1.848.806-.496.537-.695 1.233-.695 2.198zm4.888 5.97c-.09-.27-.027-.508.138-.555 1.37-.363 2.562-1.017 3.578-1.96 1.016-.944 1.74-2.057 2.173-3.34.147-.434.384-.522.714-.266l2.093 1.585c.28.21.322.453.127.727-1.188 1.674-2.723 2.946-4.608 3.816-1.886.87-3.9 1.307-6.046 1.307-.296 0-.522-.088-.676-.265-.155-.176-.16-.367-.014-.57.28-.396.615-.77 1.003-1.123a9.82 9.82 0 0 0 1.518-1.356zM12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S18.627 0 12 0zm0 21.6C6.48 21.6 2.4 17.52 2.4 12S6.48 2.4 12 2.4 21.6 6.48 21.6 12 17.52 21.6 12 21.6z"/>\n'
                    '      </svg>')


# ════════════════════════════ Site data ════════════════════════════

class Site:
    def __init__(self, sheets):
        langs = records(sheets, "Languages", "Code")
        self.langs = [l for l in langs if l.get("Site status") != "Hidden"]
        self.codes = [l["Code"] for l in langs]
        self.live = [l for l in self.langs if l.get("Site status") == "Live"]
        if not any(l["Code"] == "en" for l in self.live):
            ERRORS.append("English must be Live on the Languages sheet.")
        for l in self.langs:
            l["folder"] = "" if l["Code"] == "en" else l["Web folder"].strip("/") + "/"
            l["hreflang"] = l.get("Google language code (hreflang)") or l["Code"]

        self.text, self.text_status, self.no_translate = {}, {}, set()
        for rec in records(sheets, "Site Text", "Key"):
            self.text[rec["Key"]] = lang_columns(rec, self.codes)
            self.text_status[rec["Key"]] = rec.get("Status", "")
            if rec.get("Translate?") == "No":
                self.no_translate.add(rec["Key"])

        self.books = []
        for rec in records(sheets, "Books", "Book ID"):
            try:
                order = float(rec.get("Display order (within category)") or 999)
            except ValueError:
                order = 999
            self.books.append({
                "id": rec["Book ID"], "category": rec.get("Category", ""), "order": order,
                "badge": rec.get("Badge (Site Text key)", ""), "page": rec.get("Own page", ""),
                "hero": rec.get("Home hero", "") == "Yes", "status": rec.get("Status", ""),
                "collected_in": rec.get("Collected in (Book ID)", ""),
            })
        cat_rank = {"Colouring": 0, "Comic": 1}
        self.books.sort(key=lambda b: (cat_rank.get(b["category"], 9), b["order"]))

        self.editions = {}
        for rec in records(sheets, "Editions", "Book ID"):
            self.editions[(rec["Book ID"], rec.get("Language", "").lower())] = {
                "title": rec.get("Edition title (exactly as on Amazon)", ""),
                "link": rec.get("Amazon link", ""),
                "source": rec.get("Cover — original file name in 'front covers/'", ""),
                "cover": rec.get("Website cover path (Claude fills in)", ""),
                "status": rec.get("Status", ""),
            }
        self.edition_books = {bid for bid, _ in self.editions}
        self.links = {r["Book ID"]: lang_columns(r, self.codes) for r in records(sheets, "Amazon Links", "Book ID")}
        self.covers = {r["Book ID"]: lang_columns(r, self.codes) for r in records(sheets, "Covers", "Book ID")}
        self.assets = {r["Asset ID"]: r.get("Path", "") for r in records(sheets, "Other Assets", "Asset ID")}

    # ── text ──
    def t(self, key, lang, **fmt):
        if key not in self.text:
            ERRORS.append(f"Site Text key '{key}' is used by the website but missing from the sheet.")
            return key
        vals = self.text[key]
        val = vals.get(lang, "")
        if not val and lang != "en" and key not in self.no_translate:
            MISSING.setdefault(lang, set()).add(key)
        val = val or vals.get("en", "")
        for k, v in fmt.items():
            val = val.replace("{" + k + "}", str(v))
        return val

    def numbered(self, prefix, lang, suffix=""):
        """Keys prefix1, prefix2, ... that exist and are not 'New' drafts (in order)."""
        n, out = 1, []
        while f"{prefix}{n}{suffix}" in self.text:
            key = f"{prefix}{n}{suffix}"
            if self.text_status.get(key) != "New":
                out.append(n)
            n += 1
        return out

    # ── books ──
    def edition(self, book_id, lang):
        ed = self.editions.get((book_id, lang))
        if ed and ed["status"] == "Live" and is_link(ed["link"]):
            return lang, ed
        return "en", self.editions.get((book_id, "en"), {})

    def other_editions(self, book_id, shown_lang):
        """[(language record, edition or None if coming soon)] for every edition except the one shown."""
        out = []
        for l in self.langs:
            ed = self.editions.get((book_id, l["Code"]))
            if not ed or l["Code"] == shown_lang or ed["status"] == "Hidden":
                continue
            live = ed["status"] == "Live" and is_link(ed["link"])
            out.append((l, ed if live else None))
        return out

    def book_view(self, b, lang):
        """Everything needed to show a book on a page in `lang`."""
        bid = b["id"]
        if bid in self.edition_books:
            ed_lang, ed = self.edition(bid, lang)
            en_ed = self.editions.get((bid, "en"), {})
            title = ed.get("title") or en_ed.get("title") or self.t(f"book.{bid}.title", lang)
            link = ed.get("link", "")
            cover = ed.get("cover") if image_size(ed.get("cover", "")) else en_ed.get("cover", "")
            if ed_lang == lang and ed.get("cover") and not image_size(ed["cover"]):
                WARNINGS.append(f"{bid} [{lang}]: edition cover '{ed['cover']}' not found — using the English cover.")
            book_lang = ed_lang
        else:
            title = self.t(f"book.{bid}.title", lang)
            links = self.links.get(bid, {})
            link = links.get(lang) if is_link(links.get(lang)) else links.get("en", "")
            covers = self.covers.get(bid, {})
            cover = covers.get(lang) if image_size(covers.get(lang, "")) else covers.get("en", "")
            book_lang = "en"
        size = image_size(cover or "")
        return {"id": bid, "title": title, "link": link, "cover": cover, "size": size, "lang": book_lang,
                "desc": self.t(f"book.{bid}.desc", lang), "alt": self.t(f"book.{bid}.coverAlt", lang),
                "genre": self.t("books.genre.colouring" if b["category"] == "Colouring" else "books.genre.comic", lang),
                "badge": self.t(b["badge"], lang) if b["badge"] else "", "book": b}

    def shown_books(self, lang):
        out = []
        for b in self.books:
            if b["status"] != "Live":
                continue
            v = self.book_view(b, lang)
            if not v["size"]:
                if lang == "en":
                    WARNINGS.append(f"{b['id']}: not shown — no cover image yet (Covers/Editions sheet).")
                continue
            if not is_link(v["link"]):
                if lang == "en":
                    WARNINGS.append(f"{b['id']}: not shown — no Amazon link yet.")
                continue
            out.append(v)
        return out


# ════════════════════════════ Page parts ════════════════════════════

class Ctx:
    """One language being rendered."""
    def __init__(self, site, lang):
        self.site, self.lang = site, lang
        self.code = lang["Code"]
        self.root = "../" * lang["folder"].count("/")

    def t(self, key, **fmt):
        return self.site.t(key, self.code, **fmt)

    def asset(self, path):
        return self.root + path

    def url(self, page_file, lang=None):
        lang = lang or self.lang
        return BASE_URL + lang["folder"] + ("" if page_file == "index.html" else page_file)

    def href(self, page_file, lang=None):
        lang = lang or self.lang
        return self.root + lang["folder"] + page_file


def head(ctx, page_file, title, desc, og_type, og_alt, blocks):
    s = ctx.site
    og_image = BASE_URL + s.assets.get("og-image", "")
    og_size = image_size(s.assets.get("og-image", "")) or (1200, 630)
    alternates = "\n".join(
        f'  <link rel="alternate" hreflang="{l["hreflang"]}" href="{ctx.url(page_file, l)}" />' for l in s.live)
    en = next(l for l in s.live if l["Code"] == "en")
    return f"""<!DOCTYPE html>
<html lang="{ctx.lang['hreflang']}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{h(title)}</title>
  <meta name="description" content="{h(desc)}" />
  <link rel="canonical" href="{ctx.url(page_file)}" />
{alternates}
  <link rel="alternate" hreflang="x-default" href="{ctx.url(page_file, en)}" />
  <!-- Open Graph -->
  <meta property="og:type" content="{og_type}" />
  <meta property="og:site_name" content="HydraComix" />
  <meta property="og:locale" content="{OG_LOCALE.get(ctx.code, 'en_GB')}" />
  <meta property="og:title" content="{h(title)}" />
  <meta property="og:description" content="{h(desc)}" />
  <meta property="og:url" content="{ctx.url(page_file)}" />
  <meta property="og:image" content="{og_image}" />
  <meta property="og:image:alt" content="{h(og_alt)}" />
  <meta property="og:image:width" content="{og_size[0]}" />
  <meta property="og:image:height" content="{og_size[1]}" />
  <!-- Twitter Card -->
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{h(title)}" />
  <meta name="twitter:description" content="{h(desc)}" />
  <meta name="twitter:image" content="{og_image}" />
{chr(10).join(blocks)}
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link rel="stylesheet" href="{ctx.asset('styles.css')}" />
</head>
<body>
"""


def navbar(ctx, active, page_file):
    s = ctx.site
    items = [("colouring", "index.html#colouring", "nav.colouring"), ("comics", "index.html#comics", "nav.comics"),
             ("golden-era", "golden-era.html", "nav.goldenEra"), ("about", "about.html", "nav.about")]
    links = "\n".join(
        f'      <li><a href="{ctx.href(f)}"{" class=\"active\"" if pid == active else ""}>{h(ctx.t(key))}</a></li>'
        for pid, f, key in items)
    options = []
    for l in s.langs:
        label = f'{flag_img(ctx, l)} {h(l["Language (native name)"])}'
        if l in s.live:
            current = l["Code"] == ctx.code
            options.append(
                f'        <a class="lang-option{" active" if current else ""}" href="{ctx.href(page_file, l)}" '
                f'hreflang="{l["hreflang"]}" lang="{l["hreflang"]}" role="option" aria-selected="{str(current).lower()}">{label}</a>')
        else:
            options.append(
                f'        <button class="lang-option coming-soon" type="button" role="option" aria-selected="false" disabled>'
                f'{label} <span class="coming-soon-tag">{h(ctx.t("lang.comingSoon"))}</span></button>')
    current_label = (f'<span class="lang-flag">{flag_img(ctx, ctx.lang)}</span> '
                     f'<span class="lang-name">{h(ctx.lang["Language (native name)"])}</span>')
    return f"""
  <!-- ── Navbar ── -->
  <nav class="navbar">
    <a class="nav-brand" href="{ctx.href('index.html')}">
      <img src="{ctx.asset(s.assets.get('logo', ''))}" alt="{h(ctx.t('nav.logoAlt'))}" class="nav-brand-logo" />
      Hydra<span>Comix</span>
    </a>

    <ul class="nav-links" id="nav-links">
{links}
    </ul>

    <!-- Language dropdown -->
    <div class="lang-dropdown">
      <button class="lang-btn" type="button" aria-label="{h(ctx.t('nav.languageLabel'))}" aria-haspopup="listbox" aria-expanded="false" aria-controls="lang-menu">
        <span id="lang-btn-label">{current_label}</span>
        <span class="chevron">▼</span>
      </button>
      <div class="lang-menu" id="lang-menu" role="listbox" aria-label="{h(ctx.t('nav.languageLabel'))}">
{chr(10).join(options)}
      </div>
    </div>

    <!-- Hamburger (mobile) -->
    <button class="hamburger" type="button" aria-label="{h(ctx.t('nav.menuLabel'))}" aria-expanded="false" aria-controls="nav-links">
      <span></span><span></span><span></span>
    </button>
  </nav>
"""


def footer(ctx):
    return f"""
  <!-- ── Footer ── -->
  <footer class="footer">
    <div class="footer-logo-text">HydraComix</div>
    <p class="footer-tagline">{h(ctx.t('footer.tagline'))}</p>
    <p class="footer-copy">{h(ctx.t('footer.copyright'))}</p>
  </footer>

  <script src="{ctx.asset('site.js')}"></script>
</body>
</html>
"""


def book_jsonld(v, position=None):
    item = {
        "@type": "Book", "name": v["title"], "author": {"@type": "Person", "name": AUTHOR},
        "genre": v["genre"], "inLanguage": v["lang"],
        "audience": {"@type": "Audience", "audienceType": "Children"},
        "url": v["link"], "image": BASE_URL + v["cover"],
        "offers": {"@type": "Offer", "url": v["link"], "availability": "https://schema.org/InStock"},
    }
    return {"@type": "ListItem", "position": position, "item": item} if position else item


def edition_flags(ctx, v):
    """'Also available in:' row of flags linking to the book's other language editions."""
    others = ctx.site.other_editions(v["id"], v["lang"])
    if not others:
        return ""
    chips = []
    for l, ed in others:
        name = l["Language (native name)"]
        chip = f'{flag_img(ctx, l)}<span class="edition-code">{h(l["Code"].upper())}</span>'
        if ed:
            label = f'{name} — {ed["title"]}' if ed["title"] else name
            chips.append(f'<a class="edition-flag" href="{h(ed["link"])}" target="_blank" rel="noopener" '
                         f'lang="{l["hreflang"]}" title="{h(label)}" aria-label="{h(label)}">{chip}</a>')
        else:
            label = f'{name} — {ctx.t("books.comingSoon")}'
            chips.append(f'<span class="edition-flag soon" title="{h(label)}" aria-label="{h(label)}">{chip}</span>')
    return f"""
          <div class="edition-flags">
            <span class="edition-flags-label">{h(ctx.t('books.alsoAvailableIn'))}</span>
            {' '.join(chips)}
          </div>"""


def collected_ribbon(ctx, v):
    """'Also in Golden Era' ribbon on books that are also part of a collection (Books sheet 'Collected in')."""
    cid = v["book"]["collected_in"]
    coll = next((b for b in ctx.site.books if b["id"] == cid), None)
    if not coll or coll["status"] != "Live":
        return ""
    short = f"book.{cid}.shortTitle"
    title = ctx.t(short) if short in ctx.site.text else ctx.t(f"book.{cid}.title")
    text = h(ctx.t("books.collectedIn", title=title))
    if coll["page"]:
        return f'\n          <a class="collected-ribbon" href="{ctx.href(coll["page"])}">{text}</a>'
    return f'\n          <a class="collected-ribbon" href="#{h(cid)}">{text}</a>'


def collected_books(ctx, v):
    """Views of the Live books whose 'Collected in' (Books sheet) points at this book."""
    members = [ctx.site.book_view(b, ctx.code) for b in ctx.site.books
               if b["collected_in"] == v["id"] and b["status"] == "Live"]
    return [m for m in members if m["size"]]


def collection_ribbon(ctx, v, members):
    """'3 books in 1' ribbon on the cover of a collection."""
    if not members:
        return ""
    text = h(ctx.t("books.collectionRibbon", n=len(members)))
    page = v["book"]["page"]
    if page:
        return f'\n          <a class="collected-ribbon" href="{ctx.href(page)}">{text}</a>'
    return f'\n          <span class="collected-ribbon">{text}</span>'


def collection_covers(ctx, members):
    """'Includes:' row of mini covers linking to the cards of the collected books."""
    if not members:
        return ""
    items = "".join(f"""
              <a href="#{h(m['id'])}" title="{h(m['title'])}" lang="{m['lang']}"><img src="{ctx.asset(m['cover'])}" alt="{h(m['title'])}" width="{m['size'][0]}" height="{m['size'][1]}" loading="lazy" decoding="async" /></a>"""
                    for m in members)
    return f"""
          <div class="collection-books">
            <span class="collection-books-label">{h(ctx.t('books.collectionIncludes'))}</span>
            <div class="collection-books-row">{items}
            </div>
          </div>"""


def book_card(ctx, v):
    w, hgt = v["size"]
    members = collected_books(ctx, v)
    badge_key = v["book"]["badge"]
    card_class = BADGE_CLASS.get(badge_key, "featured") if badge_key else "featured" if members else ""
    badge = f'\n          <span class="featured-badge">{h(v["badge"])}</span>' if v["badge"] else ""
    badge += collected_ribbon(ctx, v) + collection_ribbon(ctx, v, members)
    tag = (f'\n          <span class="edition-tag">{h(ctx.t("books.englishEdition"))}</span>'
           if v["lang"] != ctx.code and v["id"] not in ctx.site.edition_books else "")
    return f"""
      <!-- {h(v['title'])} -->
      <article class="book-card{' ' + card_class if card_class else ''}" id="{h(v['id'])}">
        <div class="book-cover">
          <img src="{ctx.asset(v['cover'])}" alt="{h(v['alt'])}" width="{w}" height="{hgt}" loading="lazy" decoding="async" />{badge}
        </div>
        <div class="book-body">{tag}
          <h3 class="book-title" lang="{v['lang']}">{h(v['title'])}</h3>
          <p class="book-desc">{rich(v['desc'])}</p>{collection_covers(ctx, members)}{edition_flags(ctx, v)}
          <a class="btn-amazon"
             href="{h(v['link'])}"
             target="_blank" rel="noopener">
            {AMAZON_SVG}
            <span>{h(ctx.t('books.buyButton'))}</span>
          </a>
        </div>
      </article>
"""


def book_category(ctx, books, category, section_id):
    shown = [v for v in books if v["book"]["category"] == category]
    if not shown:
        return ""
    count = f'\n        <span class="books-count">{len(shown)} {h(ctx.t("books.countLabel"))}</span>' if len(shown) > 1 else ""
    return f"""
    <div class="books-category" id="{section_id}">
      <div class="books-header">
        <h2 class="books-title">{h(ctx.t(section_id + '.sectionTitle'))}</h2>{count}
      </div>
      <p class="books-intro">{rich(ctx.t(section_id + '.sectionIntro'))}</p>

      <div class="books-grid{' single' if len(shown) == 1 else ''}">
{''.join(book_card(ctx, v) for v in shown)}
      </div><!-- /books-grid -->
    </div>
"""


# ════════════════════════════ Pages ════════════════════════════

def render_home(ctx):
    s, f = ctx.site, PAGES["home"]
    books = s.shown_books(ctx.code)
    faqs = s.numbered("faq.q", ctx.code)
    blocks = [
        jsonld({"@context": "https://schema.org", "@type": "Organization", "name": "HydraComix",
                "url": BASE_URL, "logo": BASE_URL + s.assets.get("logo", ""),
                "sameAs": ["https://github.com/ioanas78/hydra-comix-website"]}),
        jsonld({"@context": "https://schema.org", "@type": "ItemList",
                "name": ctx.t("home.jsonld.listName"), "description": ctx.t("home.jsonld.listDescription"),
                "itemListElement": [book_jsonld(v, i) for i, v in enumerate(books, 1)]}),
        jsonld({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": plain(ctx.t(f"faq.q{n}")),
             "acceptedAnswer": {"@type": "Answer", "text": plain(ctx.t(f"faq.a{n}"))}} for n in faqs]}),
    ]
    hero_book = next((b for b in s.books if b["hero"]), None)
    hero_img = s.assets.get("hero-cover", "")
    hw, hh = image_size(hero_img) or (707, 1000)
    golden = next((b for b in s.books if b["page"] == "golden-era.html"), None)
    out = head(ctx, f, ctx.t("home.meta.title"), ctx.t("home.meta.description"), "website",
               ctx.t("home.meta.ogImageAlt"), blocks)
    out += navbar(ctx, "home", f)
    hero_right = "" if not hero_book else f"""
    <div class="hero-right">
      <img src="{ctx.asset(hero_img)}" alt="{h(ctx.t('hero.coverAlt'))}" width="{hw}" height="{hh}" fetchpriority="high" decoding="async" />
      <div class="hero-right-badge">{h(ctx.t('hero.badge'))}</div>
    </div>"""
    golden_cta = f'\n        <a class="btn btn-secondary" href="{ctx.href("golden-era.html")}">{h(ctx.t("hero.ctaGoldenEra"))}</a>' if golden else ""
    out += f"""
  <!-- ── Hero ── -->
  <section class="hero">
    <div class="hero-left">
      <div class="hero-eyebrow">{h(ctx.t('hero.eyebrow'))}</div>
      <h1 class="hero-title">
        HYDRA<br/><span class="pink">COMIX</span>
      </h1>
      <p class="hero-sub">{h(ctx.t('hero.subtitle'))}</p>
      <div class="hero-cta-row">
        <a class="btn btn-primary" href="#books">{h(ctx.t('hero.ctaAllBooks'))}</a>{golden_cta}
      </div>
    </div>{hero_right}
  </section>

  <!-- ── Dot strip decoration ── -->
  <div class="dot-strip"></div>

  <!-- ── Gift Callout ── -->
  <section class="gift-callout">
    <h2>{h(ctx.t('gift.title'))}</h2>
    <p>{rich(ctx.t('gift.text'))}</p>
  </section>

  <section class="series-intro" aria-labelledby="series-intro-title">
    <h2 id="series-intro-title">{h(ctx.t('seriesIntro.title'))}</h2>
    <p>{rich(ctx.t('seriesIntro.text'))}</p>
  </section>

  <!-- ── Books Section ── -->
  <section class="books-section" id="books">
{''.join(book_category(ctx, books, cat, sid) for cat, sid in CATEGORIES)}
  </section>

  <section class="faq-section" aria-labelledby="faq-title">
    <h2 id="faq-title" class="section-title">{h(ctx.t('faq.title'))}</h2>
    <div class="section-divider"></div>
    <div class="faq-list">
{''.join(f'''      <article class="faq-item">
        <h3>{rich(ctx.t(f"faq.q{n}"))}</h3>
        <p>{rich(ctx.t(f"faq.a{n}"))}</p>
      </article>
''' for n in faqs)}    </div>
  </section>
"""
    return out + footer(ctx)


def render_golden_era(ctx):
    s, f = ctx.site, PAGES["golden-era"]
    b = next((b for b in s.books if b["page"] == f), None)
    if not b:
        return None
    v = s.book_view(b, ctx.code)
    cw, ch = v["size"] or (424, 600)
    poster = s.assets.get("golden-era-poster", "")
    video = s.assets.get("golden-era-trailer", "")
    pattern = s.assets.get("golden-era-chapters", "")
    chapters = []
    n = 1
    while pattern and image_size(pattern.replace("{n}", f"{n:02d}")):
        chapters.append((n, pattern.replace("{n}", f"{n:02d}")))
        n += 1
    page_title = ctx.t("goldenEra.title")
    blocks = [
        jsonld({"@context": "https://schema.org", **book_jsonld(v), "publisher": {"@type": "Organization", "name": "HydraComix"}}),
        jsonld({"@context": "https://schema.org", "@type": "VideoObject",
                "name": ctx.t("goldenEra.jsonld.videoName"), "description": ctx.t("goldenEra.jsonld.videoDescription"),
                "thumbnailUrl": BASE_URL + v["cover"], "contentUrl": BASE_URL + video, "uploadDate": VIDEO_UPLOAD_DATE}),
        jsonld({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "HydraComix", "item": ctx.url("index.html")},
            {"@type": "ListItem", "position": 2, "name": page_title, "item": ctx.url(f)}]}),
    ]
    buy = f"""<a class="btn-amazon btn-amazon-large{{extra}}"
       href="{h(v['link'])}"
       target="_blank" rel="noopener">
      {AMAZON_SVG_LARGE}
      <span>{h(ctx.t('goldenEra.buyButton'))}</span>
    </a>"""
    images = "\n".join(
        f'      <img src="{ctx.asset(p)}" alt="{h(ctx.t("goldenEra.chapterAlt", n=n))}" '
        f'width="{image_size(p)[0]}" height="{image_size(p)[1]}" loading="lazy" decoding="async" />'
        for n, p in chapters)
    out = head(ctx, f, ctx.t("goldenEra.meta.title"), ctx.t("goldenEra.meta.description"), "book",
               ctx.t("goldenEra.meta.ogImageAlt"), blocks)
    out += navbar(ctx, "golden-era", f)
    out += f"""
  <!-- ── Golden Era Hero ── -->
  <section class="golden-hero">
    <div class="golden-hero-inner">
      <img class="golden-cover"
           src="{ctx.asset(v['cover'])}"
           alt="{h(ctx.t('goldenEra.coverAlt'))}"
           width="{cw}"
           height="{ch}"
           fetchpriority="high"
           decoding="async" />
      <div class="golden-hero-text">
        <h1 class="page-title">{h(page_title)}</h1>
        <p class="golden-tagline">{h(ctx.t('goldenEra.tagline'))}</p>
        <p class="golden-meta">{h(ctx.t('goldenEra.meta'))}</p>

        <p class="golden-desc">{rich(ctx.t('goldenEra.desc'))}</p>
      </div>
    </div>

    <!-- Buy button in hero -->
    {buy.replace('{extra}', '')}
  </section>

  <!-- ── Video Section ── -->
  <section class="video-section">
    <div class="video-inner">
      <h2 class="section-title">{h(ctx.t('goldenEra.videoTitle'))}</h2>
      <div class="section-divider"></div>

      <div class="video-wrap">
        <video
          controls
          preload="metadata"
          poster="{ctx.asset(poster)}"
          aria-label="{h(ctx.t('goldenEra.videoLabel'))}">
          <source src="{ctx.asset(video)}" type="video/mp4" />
          {h(ctx.t('goldenEra.videoFallback'))}
        </video>
      </div>
    </div>
  </section>

  <!-- ── Chapter Gallery ── -->
  <section class="chapters-section">
    <h2 class="section-title">{h(ctx.t('goldenEra.chaptersTitle'))}</h2>
    <div class="section-divider"></div>

    <div class="peek-stack">
{images}
    </div><!-- /peek-stack -->

    <!-- Buy again at bottom -->
    <div class="centered-cta">
      {buy.replace('{extra}', ' btn-amazon-inline')}
    </div>
  </section>
"""
    return out + footer(ctx)


def render_about(ctx):
    s, f = ctx.site, PAGES["about"]
    author_links = s.links.get("author-page", {})
    author = author_links.get(ctx.code) if is_link(author_links.get(ctx.code)) else author_links.get("en", "")
    blocks = [
        jsonld({"@context": "https://schema.org", "@type": "Person", "name": AUTHOR,
                "jobTitle": ctx.t("about.jsonld.jobTitle"),
                "worksFor": {"@type": "Organization", "name": "HydraComix"},
                "description": ctx.t("about.jsonld.description"), "url": ctx.url(f),
                "sameAs": [author_links.get("en", "")]}),
        jsonld({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "HydraComix", "item": ctx.url("index.html")},
            {"@type": "ListItem", "position": 2, "name": ctx.t("about.breadcrumb"), "item": ctx.url(f)}]}),
    ]
    story = "\n\n".join(f"      <p>{rich(ctx.t(f'about.story.p{n}'))}</p>" for n in s.numbered("about.story.p", ctx.code))
    why = "\n\n".join(f"      <p>{rich(ctx.t(f'about.why.p{n}'))}</p>" for n in s.numbered("about.why.p", ctx.code))
    out = head(ctx, f, ctx.t("about.meta.title"), ctx.t("about.meta.description"), "profile",
               ctx.t("about.meta.ogImageAlt"), blocks)
    out += navbar(ctx, "about", f)
    out += f"""
  <!-- ── About Hero ── -->
  <section class="about-hero">
    <h1 class="page-title">{h(ctx.t('about.title'))}</h1>
    <p class="page-subtitle">{h(ctx.t('about.subtitle'))}</p>
  </section>

  <!-- ── Author Content ── -->
  <main class="about-content">

    <div class="about-text-box">

      <h2>{h(ctx.t('about.storyTitle'))}</h2>

{story}

      <h2>{h(ctx.t('about.whyTitle'))}</h2>

{why}

      <h2>{h(ctx.t('about.giftTitle'))}</h2>

      <p>{rich(ctx.t('about.giftText'))}</p>

    </div>

    <!-- Back to books -->
    <div class="about-cta">
      <a href="{ctx.href('index.html')}#books" class="btn btn-primary">{h(ctx.t('about.ctaBooks'))}</a>
      <a href="{h(author)}" class="btn btn-secondary" target="_blank" rel="noopener">{h(ctx.t('about.ctaAmazon'))}</a>
    </div>

  </main>
"""
    return out + footer(ctx)


# ════════════════════════════ Sitemap ════════════════════════════

def render_sitemap(site, changed, old_lastmod):
    today = datetime.date.today().isoformat()
    en_ctx = Ctx(site, next(l for l in site.live if l["Code"] == "en"))
    og = [(BASE_URL + site.assets.get("og-image", ""), "HydraComix Country Balls comic books for kids")]
    home_images = {l["Code"]: og + [(BASE_URL + v["cover"], f"{v['title']} cover") for v in site.shown_books(l["Code"])]
                   for l in site.live}
    golden = next((b for b in site.books if b["page"] == "golden-era.html"), None)
    ge_images = []
    if golden:
        gv = site.book_view(golden, "en")
        ge_images.append((BASE_URL + gv["cover"], f"{gv['title']} cover"))
        pattern, n = site.assets.get("golden-era-chapters", ""), 1
        while pattern and image_size(pattern.replace("{n}", f"{n:02d}")):
            ge_images.append((BASE_URL + pattern.replace("{n}", f"{n:02d}"), f"{gv['title']} chapter {n} preview"))
            n += 1
    pages = [("index.html", "1.0", home_images),
             ("golden-era.html", "0.8", ge_images) if golden else None,
             ("about.html", "0.6", [(BASE_URL + site.assets.get("og-image", ""), "HydraComix Country Balls comic books by David Alexandru")])]
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"',
           '        xmlns:xhtml="http://www.w3.org/1999/xhtml"',
           '        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">']
    for entry in pages:
        if not entry:
            continue
        page_file, priority, images = entry
        for lang in site.live:
            loc = en_ctx.url(page_file, lang)
            out_path = lang["folder"] + page_file
            lastmod = today if out_path in changed or loc not in old_lastmod else old_lastmod[loc]
            out += ["  <url>", f"    <loc>{loc}</loc>"]
            for alt in site.live:
                out.append(f'    <xhtml:link rel="alternate" hreflang="{alt["hreflang"]}" href="{en_ctx.url(page_file, alt)}" />')
            out.append(f'    <xhtml:link rel="alternate" hreflang="x-default" href="{en_ctx.url(page_file)}" />')
            out += [f"    <lastmod>{lastmod}</lastmod>", "    <changefreq>monthly</changefreq>",
                    f"    <priority>{priority}</priority>"]
            for img, title in (images[lang["Code"]] if isinstance(images, dict) else images):
                out += ["    <image:image>", f"      <image:loc>{h(img)}</image:loc>",
                        f"      <image:title>{h(title)}</image:title>", "    </image:image>"]
            out.append("  </url>")
    out.append("</urlset>")
    return "\n".join(out) + "\n"


def read_old_lastmod():
    p = ROOT / "sitemap.xml"
    if not p.is_file():
        return {}
    text = p.read_text(encoding="utf-8")
    return dict(re.findall(r"<loc>(.*?)</loc>.*?<lastmod>(.*?)</lastmod>", text, re.S))


# ════════════════════════════ Report & main ════════════════════════════

def report(site):
    print()
    for l in site.live:
        if l["Code"] == "en":
            continue
        keys = sorted(MISSING.get(l["Code"], []))
        if keys:
            shown = ", ".join(keys[:8]) + (" …" if len(keys) > 8 else "")
            print(f"  [{l['Code']}] {len(keys)} text(s) not translated yet (English shown): {shown}")
    for bid, ed in site.editions.items():
        if ed["source"] and not ed["cover"]:
            print(f"  {bid[0]} [{bid[1]}]: cover '{ed['source']}' still needs a website version (ask Claude).")
    for w in dict.fromkeys(WARNINGS):
        print("  " + w)
    planned = [l["Code"] for l in site.langs if l not in site.live]
    if planned:
        print(f"  Languages not live yet (shown as 'soon' in the menu): {', '.join(planned)}")


def main():
    if not WORKBOOK.is_file():
        sys.exit(f"Workbook not found: {WORKBOOK}")
    site = Site(read_xlsx(WORKBOOK))
    outputs = {}
    if not ERRORS:
        for lang in site.live:
            ctx = Ctx(site, lang)
            for pid, render in (("home", render_home), ("golden-era", render_golden_era), ("about", render_about)):
                html_text = render(ctx)
                if html_text:
                    outputs[lang["folder"] + PAGES[pid]] = html_text
    if ERRORS:
        print("BUILD FAILED — nothing was written:")
        for e in dict.fromkeys(ERRORS):
            print("  ✗ " + e)
        sys.exit(1)
    changed = {p for p, text in outputs.items()
               if not (ROOT / p).is_file() or (ROOT / p).read_text(encoding="utf-8") != text}
    outputs["sitemap.xml"] = render_sitemap(site, changed, read_old_lastmod())
    for p, text in outputs.items():
        target = ROOT / p
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_file() or target.read_text(encoding="utf-8") != text:
            target.write_text(text, encoding="utf-8", newline="\n")
            changed.add(p)
    print(f"Built {len(outputs) - 1} pages in {len(site.live)} language(s): {', '.join(l['Code'] for l in site.live)}")
    print(f"Changed: {', '.join(sorted(changed)) if changed else 'nothing'}")
    report(site)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
