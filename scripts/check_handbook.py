"""Validate the rendered site and downloadable handbook without contacting DCS."""
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile

import pypdfium2 as pdfium
from bs4 import BeautifulSoup
from PIL import Image

from build_handbook import CARDS, NAV, ROOT, sections

site = ROOT / "build/manual-site"
downloads = site / "downloads"
pages = dict(sections(NAV))
index = json.loads((site / "search/search_index.json").read_text(encoding="utf-8"))
indexed = {row["location"].split("#")[0] for row in index["docs"]}
for source in pages.values():
    name = Path(source).with_suffix(".html")
    page = site / name
    if name.name != "index.html" and name.name not in indexed:
        raise ValueError(f"{name} missing from search results")
    soup = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")
    for tag in soup.select("a[href], img[src], script[src], link[href]"):
        ref = urlsplit(tag.get("href") or tag["src"])
        if ref.scheme or ref.netloc or not ref.path:
            continue
        path = (page.parent / unquote(ref.path)).resolve()
        if not path.is_relative_to(site) or not path.exists():
            raise ValueError(f"{name}: missing local resource {ref.path}")
    for img in soup.select("article img"):
        if not img.get("alt"):
            raise ValueError(f"{name}: image needs an accessible description")

with ZipFile(downloads / "kneeboard.zip") as archive:
    if sorted(archive.namelist()) != sorted(f"{key}.png" for key in CARDS):
        raise ValueError("Missing or unexpected kneeboard image")
    for file in archive.namelist():
        if archive.read(file) != (downloads / file).read_bytes():
            raise ValueError(f"Stale card {file}")
        with Image.open(downloads / file) as card:
            if card.size != (1260, 1680):
                raise ValueError(f"Incorrect card dimensions {file}")

for file, length in (("growler-manual.pdf", len(pages)-1), ("kneeboard.pdf", len(CARDS))):
    with pdfium.PdfDocument(downloads / file) as document:
        if len(document) != length:
            raise ValueError(f"{file}: expected {length} pages")
        for i, page in enumerate(document):
            text = page.get_textpage()
            if not text.count_chars():
                raise ValueError(f"{file}: empty page {i+1}")
            for j in range(text.count_chars()):
                x, y, right, top = text.get_charbox(j)
                if min(x, y) < -1 or right > page.get_width()+1 or top > page.get_height()+1:
                    raise ValueError(f"{file}: text outside page {i+1}")
            text.close()
            page.close()
print(f"Verified {len(pages)} searchable pages, both PDFs and {len(CARDS)} cards")
