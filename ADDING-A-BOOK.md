# How to Add a New Book to the Website

Since October 2026 the site is generated from **`Website-multilanguage-translations.xlsx`** by
**`build.py`**. Never edit `index.html`, `golden-era.html`, `about.html` or `sitemap.xml` by hand —
they are overwritten on every build. Add the book to the workbook, make the cover, rebuild.

## 0. Collect these inputs first
- **Display title** — exact wording. English text uses **British spelling** ("Colour", "colouring").
- **Front cover** — a PNG/JPG dropped into `front covers/` (any size; may be RGBA).
- **Amazon link(s)** — clean form only: `https://www.amazon.<store>/dp/<ASIN>/` (strip `?ref=...`).
- **Short description** (1–2 sentences).
- **Category** — `Colouring` or `Comic` — and position within it.
- **English-only, or translated editions?** (The comics are English-only; the colouring book has an
  edition per language with its own title, link and cover.)

## 1. Workbook rows (close Excel before running the build)
1. **Books** sheet: ONE row — Book ID (lowercase-hyphenated, e.g. `country-balls-titans`), Category,
   Display order, Badge key (optional, e.g. `books.newBadge`), Status `Live`, UK ASIN.
2. Links and covers:
   - **English-only book:** a row on **Amazon Links** (UK link in EN; other columns = that store's
     link for the same ASIN, or blank to fall back to UK) and on **Covers** (EN path).
   - **Translated editions:** one row per language on **Editions** (title, link, original cover file
     name, website cover path, status), and `→ see Editions sheet` on its Amazon Links / Covers rows.
3. **Site Text** sheet: `book.<id>.title`, `book.<id>.desc`, `book.<id>.coverAlt` (English at least).

A book is only shown when its Status is `Live` **and** it has a cover file **and** an Amazon link —
otherwise `build.py` lists it in its report and leaves it out.

## 2. Make the cover image
Produce a JPG for `assets/images/covers/<kebab-title>-cover.jpg` (edition covers:
`<kebab-title>-<lang>-cover.jpg`), JPEG quality ~85, ideally < 100 KB, then put that path in the
Covers / Editions sheet. `build.py` reads the real pixel size for the `width`/`height` attributes.

The grid cards use the covers' real **A-format shape** (`.book-cover { aspect-ratio: 424/600 }`,
`object-fit: cover`). Comics are **424×600**, colouring book editions **600×849** — both ≈0.707, so
nothing is cropped. If an original has another ratio (e.g. Titans was 2:3), fit its full height
into 424×600 and fill the thin side margins by **edge-replication** (script below, `$cw=424`).

**Tooling:** no ImageMagick/Pillow on this machine — use PowerShell + System.Drawing (built in):

```powershell
Add-Type -AssemblyName System.Drawing
$src = "c:\DanaOracle\Tech-Claude\hydra-comix-website\front covers\<SOURCE>.png"
$dst = "c:\DanaOracle\Tech-Claude\hydra-comix-website\assets\images\covers\<kebab-title>-cover.jpg"
$art = New-Object System.Drawing.Bitmap $src
$cw = 424; $ch = 600                                   # A-format canvas (same as the other comics)
$bmp = New-Object System.Drawing.Bitmap $cw, $ch
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode='HighQuality'; $g.InterpolationMode='HighQualityBicubic'; $g.PixelOffsetMode='HighQuality'
$artW = [int][math]::Round($art.Width * ($ch / $art.Height))
$x = [int][math]::Floor(($cw - $artW) / 2)
$g.DrawImage($art,(New-Object System.Drawing.Rectangle $x,0,$artW,$ch),(New-Object System.Drawing.Rectangle 0,0,$art.Width,$art.Height),[System.Drawing.GraphicsUnit]::Pixel)
# edge-replicate the side margins so they blend invisibly
$g.DrawImage($art,(New-Object System.Drawing.Rectangle 0,0,($x+1),$ch),(New-Object System.Drawing.Rectangle 0,0,1,$art.Height),[System.Drawing.GraphicsUnit]::Pixel)
$rx=$x+$artW
$g.DrawImage($art,(New-Object System.Drawing.Rectangle ($rx-1),0,($cw-$rx+1),$ch),(New-Object System.Drawing.Rectangle ($art.Width-1),0,1,$art.Height),[System.Drawing.GraphicsUnit]::Pixel)
$g.Dispose()
$codec=[System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders()|?{$_.MimeType -eq 'image/jpeg'}
$pp=New-Object System.Drawing.Imaging.EncoderParameters 1
$pp.Param[0]=New-Object System.Drawing.Imaging.EncoderParameter([System.Drawing.Imaging.Encoder]::Quality,[long]85)
$bmp.Save($dst,$codec,$pp); $bmp.Dispose(); $art.Dispose()
```

## 3. Build and check the report
```bash
python build.py
```
It regenerates every page in every Live language plus `sitemap.xml` (with image entries and
hreflang alternates), then lists: books left out and why, untranslated texts per language, edition
covers still to convert. A missing Site Text key or sheet is a hard error — nothing is written.

## 4. Update docs
Add the book to the **Book series — Amazon UK links** table in `CLAUDE.md`. Also check the Site Text
rows marked "Update needed" (texts that mention the number of books).

## 5. Preview
```bash
python -m http.server 8080 --bind 127.0.0.1
# open http://127.0.0.1:8080/index.html#books   — hard-refresh (Ctrl+F5); reused image names get cached
```

## 6. Commit & push (after the user approves the preview)
```bash
git add -A
git commit -m "Add <Title> to the books grid"
git push        # updates the live site via GitHub Pages
```

## Quick reference
| Thing | Value |
|---|---|
| Source of truth | `Website-multilanguage-translations.xlsx` |
| Generator | `python build.py` (stdlib only) |
| Cover output folder | `assets/images/covers/` |
| Amazon link form | `https://www.amazon.<store>/dp/<ASIN>/` (no tracking params) |
| Generated files (don't hand-edit) | `index.html`, `golden-era.html`, `about.html`, `<lang>/…`, `sitemap.xml` |
| Spelling | British (colour, colouring, travellers) |
