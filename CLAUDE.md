# CLAUDE.md — HydraComix Website

## What this project is

A static website for **HydraComix** — a children's comic book series by David Alexandru (ages 7–17). Six comic books in the *Country Balls* series (English) plus the *Colour the World* colouring book (English + translated editions), sold on Amazon. No backend; the HTML is generated locally by `build.py` and committed, so GitHub Pages serves plain static files.

## How the site is built — read this first

**`Website-multilanguage-translations.xlsx` is the single source of truth** for books, editions, Amazon links per language, covers, and every visible string (one column per language). **`build.py`** (Python stdlib only) reads it and writes `index.html`, `golden-era.html`, `about.html` for every language whose *Site status* is `Live` (English at the root, others in `/<code>/` folders) plus `sitemap.xml` with hreflang alternates.

- **Never hand-edit the generated HTML or `sitemap.xml`** — change the workbook (or the templates inside `build.py`) and run `python build.py`.
- The build prints a report (books left out and why, untranslated keys per language, edition covers still to convert). A Site Text key used by the templates but missing from the sheet is a hard error; nothing is written.
- Blank translation → English is used. `**bold**` in a cell → `<strong>`. `{n}` → a number.
- Numbered keys (`faq.q1`/`faq.a1`…, `about.story.p1`…, `about.why.p1`…) are picked up automatically; rows with Status `New` are drafts and are **not** published until set to `Live`.
- A book is shown only if Status = `Live`, it has a cover file and an Amazon link.
- Books sheet *Collected in (Book ID)* → pink "Also in {title} ➜" ribbon on the cover linking to that collection (the first 3 comics → Golden Era; `{title}` = `book.<id>.shortTitle`).
- Rows with *Translate?* = `No` (book titles) are never reported as untranslated.
- Edit the workbook with Excel closed before building (the user edits it too — never regenerate/overwrite it without diffing against a fresh copy first).
- `site.js` only handles the language menu and mobile menu.

Delivery plan (Oct 2026): Phase 1 build system ✓ · Phase 2 Colouring / Comic sections (`#colouring`, `#comics`), edition flag row, "English edition" tag, NEW badge ✓ — *Country Balls Titans* waits only for its cover (Golden Era tab kept; Golden Era stays the home hero for now) · Phase 3 publish IT, ES, FR, DE, DA, NO, FI, SV — all 8 translated (Oct 21), mobile language switcher done; remaining step is setting *Site status* = `Live` · Phase 4 QA + publish.

Verify layout with headless Edge (`msedge --headless=new --screenshot=… --window-size=…`); it can't go narrower than ~500px, so check phone width by screenshotting a page that embeds the site in a 390px `<iframe>`. Windows shows flag emoji as two letters (GB, IT…) — expected.

Live URL: https://www.hydra-comix.com
GitHub: https://github.com/ioanas78/hydra-comix-website
Amazon Author Central: https://www.amazon.co.uk/stores/David-Alexandru/author/B0F5HLY1M5

## Running locally

Run `python build.py` after any workbook change. Open `index.html` directly in a browser for most work. For video playback, use a local server (browsers block `<video>` on `file://`):

```bash
cd "c:\DanaOracle\Tech-Claude\hydra-comix-website"
python build.py
python -m http.server 8080
# then open http://localhost:8080
```

## File structure

```
hydra-comix-website/
├── Website-multilanguage-translations.xlsx   # SOURCE OF TRUTH: books, links, covers, all text × 9 languages
├── build.py                # Generates the pages + sitemap from the workbook (stdlib only)
├── index.html              # GENERATED — Home: hero, gift callout, series intro, books grid, FAQ, footer
├── golden-era.html         # GENERATED — Golden Era: hero, video trailer, 15-chapter gallery
├── about.html              # GENERATED — Author bio + Author Central link
├── <lang>/                 # GENERATED — same three pages per extra Live language (it/, es/, …)
├── sitemap.xml             # GENERATED — all pages × languages, hreflang + image entries
├── styles.css              # Shared dark comic-book stylesheet (hand-edited)
├── site.js                 # Language menu + mobile menu behaviour
├── robots.txt              # Allows all crawlers; sitemap pointer
├── CNAME                   # Custom domain: www.hydra-comix.com
├── HydraComix-logo.jpg     # Legacy root logo (not used by HTML pages)
├── assets/
│   └── images/
│       ├── hydracomix-logo.jpg                          # Navbar logo
│       ├── social/hydracomix-og.jpg                     # OG/Twitter Card image (1200×630)
│       ├── covers/                                      # 6 book cover JPGs
│       └── previews/country-balls-golden-era-chapter-[01-15].jpg
├── CountryBallsGoldenEra/  # Original large assets
│   ├── Country_Balls__Golden_Era_(brief1).mp4           # 16 MB video trailer
│   ├── CountryBalls Golden Era - codex.pptx             # 31 MB
│   ├── CountryBallsGoldenEra-Interior.pdf               # 135 MB — excluded from git
│   └── CountryBallsGoldenEra-[1-15].png                # Original chapter PNGs
├── front covers/           # Original cover PNGs — drop new originals here; website JPGs go in assets/images/covers/
├── amazon-books-links.txt  # Reference: Amazon UK ASINs and links
├── about-the-author.txt    # Source copy for about.html
├── all-about-country-balls.txt  # EMPTY — content not yet written
├── todo.md                 # Outstanding action items
├── SEO-plan.md             # SEO implementation log
└── WEBSITE-PLAN.md         # Full design and structure spec
```

## Design system

**Colours** (defined in `styles.css`):
- Background: `#1a1008` (dark brown)
- Gold accent: `#ffd700`, `#f5a623`
- Red accent: `#cc2200`
- Card borders use gold/red throughout

**Typography:** *Bangers* (Google Fonts) for headings, *Nunito* for body.

**Key CSS patterns:**
- Halftone background via CSS radial-gradient
- Starburst clip-paths on callout elements
- Sticky navbar with hamburger menu for mobile
- Responsive book grid

## Languages

Nine languages: EN (root), IT, ES, FR, DE, DA, NO, FI, SV — listed on the workbook's *Languages* sheet. Each language is a set of static pages in its own folder (good for Google, unlike runtime JS translation). The navbar language menu links to the same page in each Live language; non-Live languages show as disabled "soon".

**To publish a language:** fill its column on the *Site Text* sheet (blanks fall back to English), set its *Site status* to `Live`, run `python build.py`. Denmark, Norway and Finland have no Amazon store, and the user chose amazon.de for DA/NO/FI and also SV (VAT reasons).

On mobile (≤768px) the language button shows the flag only (`.lang-name` hidden) next to the hamburger.

## SEO implementation

All pages include (generated by `build.py`):
- Canonical URLs pointing to `https://www.hydra-comix.com`, plus `hreflang` alternates for every Live language and `x-default` → English
- Open Graph (with `og:locale`) and Twitter Card meta tags
- JSON-LD structured data:
  - `index.html`: `Organization`, `ItemList` (books shown), `FAQPage`
  - `golden-era.html`: `Book`, `VideoObject`, `BreadcrumbList`
  - `about.html`: `Person` (with `sameAs` → Author Central), `BreadcrumbList`
- `robots.txt` and `sitemap.xml` live at the domain root
- Google Search Console: site submitted, sitemap submitted

## Book series — Amazon UK links

English pages use `https://www.amazon.co.uk/dp/<ASIN>/`; other languages use the store from the *Languages* sheet (full per-language links live in the workbook). Colouring book translated editions have their own ASINs (*Editions* sheet).

| Title | UK ASIN |
|---|---|
| Colour the World: A Countryball Adventure (colouring book) | B0H75TLTLW |
| Country Balls | B0DRYSM7GJ |
| Country Balls Return | B0DSSZMV83 |
| Country Balls Heroes | B0DWKBCD7X |
| Country Balls Golden Era | B0DZVQ4DCX |
| Country Balls Mania | B0GJPTJBG5 |
| Country Balls Titans | B0HMVY8Y69 |

## Known placeholders / open tasks

See `todo.md` for the full action list. Summary:
- No author portrait on `about.html` yet (optional)
- `all-about-country-balls.txt` is empty — content not yet written
- Workbook yellow cells: Titans cover + description, colouring book edition titles/links/covers, translations

## Git notes

- `CountryBallsGoldenEra-Interior.pdf` (135 MB) is excluded via `.gitignore` — do not stage or commit it
- `.claude/` tooling folder, `*.zip` files and Excel lock files (`~$*`) are also excluded via `.gitignore`
- Everything committed is publicly downloadable via GitHub Pages — including the workbook and `build.py`
- Large binary assets (PNGs, mp4, pptx) are tracked in git; keep additions minimal
