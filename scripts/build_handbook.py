"""Build the Growler handbook, diagrams and kneeboard from curated sources."""
import argparse
import io
import re
import shutil
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import markdown
import pypdfium2 as pdfium
import reportlab
import yaml
from bs4 import BeautifulSoup
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
BOOK = ROOT / "handbook"
ART = BOOK / "images"
OUT = BOOK / "downloads"
NAV = yaml.safe_load((ROOT / "mkdocs.yml").read_text(encoding="utf-8"))["nav"]
for face, file in (("Book", "Vera"), ("Bold", "VeraBd")):
    pdfmetrics.registerFont(TTFont(face, str(Path(reportlab.__file__).parent / "fonts" / (file + ".ttf"))))
pdfmetrics.registerFontFamily("Book", normal="Book", bold="Bold")
NAVY, PANEL, MINT, CYAN, GOLD, WHITE = "#0B1725", "#152D40", "#71F2BD", "#78D9FF", "#FFD081", "#F2F7FC"
INK, TEAL = "#182F42", "#00695D"

DIAGRAMS = {
    "sortie": ("PILOT WORKFLOW", "Right HSD keeps the selected radar in view", [
        ("01   BUILD", "ESM  /  PB7", "Check grade"),
        ("02   ASSIGN", "JAM  /  PB8", "Confirm ID, start TX"),
        ("03   MAINTAIN", "MON  /  PB9", "Check heat and effect")]),
    "cooperation": ("TDOA SLOT LIFECYCLE", "Release frees the matching borrowed slot", [
        ("REQUEST", "Choose TD1 or TD2", "Capture goal"),
        ("ACCEPT", "Free partner slot", "Shared by…"),
        ("CONFIRM", "Stable for 6 s", "Hold or release")]),
    "channel": ("GRADE CHECK", "A current, eligible estimate is still required", [
        ("Q2   LOCATION", "One waypoint", "Age ≤ 15 s"),
        ("Q3   BARRAGE", "ATTACK channel", "Check pod band"),
        ("Q4   DECEPTION", "ATTACK channel", "Check pod role")]),
    "mission": ("MISSION LIFECYCLE", "A loose script update cannot refresh a saved mission", [
        ("01   EDITOR", "Unique Unit Name", "DO SCRIPT FILE"),
        ("02   SERVER", "Update hook + .miz", "Retain backups"),
        ("03   VERIFY", "Read dcs.log", "Check pilot READY")]),
    "architecture": ("COMMAND PATH", "Confirmed state returns through the same session", [
        ("PILOT PC", "Panel + local relay", "Cockpit optional"),
        ("DCS SESSION", "Bound player", "Server hook"),
        ("MISSION", "Validate request", "Apply and report")]),
    "isolation": ("PILOT ISOLATION", "Sharing transfers observations, never aircraft control", [
        ("CLIENT A", "[EA-18G]1-1", "Context A"),
        ("SERVER", "Validate each slot", "Separate requests"),
        ("CLIENT B", "[EA-18G]1-2", "Context B")]),
    "timeout": ("UNKNOWN SET OUTCOME", "No automatic replay of a dispatched change", [
        ("01   SEND", "SET with context", "One outstanding"),
        ("02   TIMEOUT", "Result unknown", "Read STATUS"),
        ("03   RECONCILE", "Compare state", "Decide next action")]),
}

CARDS = {
    "01-engagement": ("Normal engagement", [
        ("01   ACQUIRE", "SCS Right • inspect with TDC", "Verify ID on the left display"),
        ("02   BUILD    /    PB7", "PB20 FOCUS • PB4 F1 or PB2 F2", "PB17 goal • Q3 barrage / Q4 deception"),
        ("03   ASSIGN    /    PB8", "PB4 pod • PB3 band • PB2 method", "PB20 CH1 / PB17 CH2 • confirm ID"),
        ("04   TRANSMIT", "PB13 TX • wait for MON", "Check effect and pod heat"),
        ("05   RECOVER    /    PB9", "PB19 ESM for a quality alert", "Rebuild, then return to MON"),
        ("06   FINISH", "PB13 STOP • confirm TX OFF", "Leaving EW keeps TX active")]),
    "02-controls": ("HOTAS and display entry", [
        ("LEFT HSI    /    NAV OR A/G", "SUPT > HSI > PB1 EW", "ACL present? Use PB7"),
        ("ACL + UPDT", "Hold PB7 about 0.8 seconds", "Short press activates UPDT"),
        ("RIGHT RADAR", "Select RDR ATTK main", "Left PB6 opens HSD"),
        ("SCS RIGHT", "Slew continuously on the plot", "TDC depress inspects"),
        ("SCS LEFT", "Right/down next • left/up back", "Centre stick • depress to activate"),
        ("RESTORE", "Left PB18 returns to HSI", "Right PB6 or PB18 restores radar")]),
    "03-hsd": ("HSD quick look", [
        ("CONTACTS", "?   Bearing only • range unknown", "+   Estimated centre on native plot"),
        ("UNCERTAINTY", "Amber ellipse • estimated extent", "Check track age and quality"),
        ("RIGHT RANGE", "PB3 IN • PB2 OUT • PB7 FIT", "PB8 expand • PB9 centre / offset"),
        ("RIGHT CONTACTS", "PB12 NEXT • PB13 PREV", "PB10 changes detail • PB17 refresh"),
        ("PEERS", "PB20 FLIGHT / GLOBAL / OFF", "PB4 info • PB19 ESM guide"),
        ("PICTURE LIMIT", "F/ labels identify Growler peers", "Use native SA for Link 16 and MSI")]),
    "04-pods": ("Pods and channels", [
        ("ALQ-99 LOW", "VHF/UHF • L/S", "2 barrage / 1 deception"),
        ("ALQ-99 HIGH", "C • X • Ku", "2 barrage / 1 deception"),
        ("ALQ-249 MID", "L/S • C • X", "2 barrage / 2 deception"),
        ("ATTACK", "Barrage Q3 • deception Q4", "Match band and current grade"),
        ("PROTECT", "Automatic channels", "Check readiness or recharge"),
        ("CLEAR    /    JAM", "PB19 CLR • select within 6 s", "PB19 again cancels the clear")]),
    "05-tdoa": ("Cooperative timing", [
        ("PARTNERS", "Same coalition and numbered flight", "FLIGHT sharing on both aircraft"),
        ("CAPACITY", "Two slots per aircraft", "Borrowed jobs use the same slots"),
        ("REQUEST    /    ESM", "Set objective before assigning", "PB12 TD1 • PB14 TD2"),
        ("ACCEPTANCE", "Partner checks Shared by", "Full partner? Wait for a free slot"),
        ("STABILITY", "Hold captured goal for 6 s", "Observations at most 6 s old"),
        ("OBJECTIVE MET", "Release or hold to original expiry", "Recheck the live estimate")]),
    "06-faults": ("Fault indications", [
        ("RELAY OFFLINE", "Check task and installed checkout", "Verify client profile"),
        ("NO GROWLER SLOT", "Verify Unit Name and active slot", "Check server adapter in dcs.log"),
        ("CHECK BAND", "Verify band on the selected pod", "Inspect fresh track ID"),
        ("REACQ", "Normal reacquisition window", "Check again after the interval"),
        ("QUALITY ALERT", "Read MON rebuild ID • PB19 ESM", "Keep binding while rebuilding"),
        ("TIMEOUT", "Outcome unknown • refresh first", "Never repeat SET automatically")]),
    "07-mission": ("Mission Editor setup", [
        ("01   PREPARE", "Work on a mission copy", "Set supported multiplayer Client slots"),
        ("02   UNIT NAME", "[EA-18G]1-1   /   [EA-18G]1-2", "Use members 1 through 4 per flight"),
        ("03   EMBED ONCE", "Mission start • DO SCRIPT FILE", "Growler_AEA_Script.lua"),
        ("04   UPDATE", "Close server • confirm mission path", "Run autoinstall-server.bat"),
        ("05   CHECK LOADED VERSION", "Start updated mission • read dcs.log", "Adapter 1.24 • protocol v1"),
        ("06   VERIFY", "Ctrl+Shift+J • READY on both clients", "Check independent assignments")]),
}


def label(c, x, y, msg, size, colour, width, font="Bold"):
    if pdfmetrics.stringWidth(msg, font, size) > width:
        raise ValueError(f"Label exceeds {width} points: {msg}")
    c.setFillColor(colors.HexColor(colour))
    c.setFont(font, size)
    c.drawString(x, y, msg)


def box(c, x, y, w, h, fill, r=0):
    c.setFillColor(colors.HexColor(fill))
    c.roundRect(x, y, w, h, r, stroke=0, fill=1)


def pngs(data, paths):
    with pdfium.PdfDocument(data) as doc:
        if len(doc) != len(paths):
            raise ValueError("Unexpected PDF page count")
        for page, path in zip(doc, paths):
            bitmap = page.render(scale=3)
            bitmap.to_pil().save(path)
            bitmap.close()
            page.close()


def artwork():
    for name, (title, footer, stages) in DIAGRAMS.items():
        data = io.BytesIO()
        c = Canvas(data, pagesize=(600, 174), invariant=1)
        box(c, 0, 0, 600, 174, NAVY)
        label(c, 18, 147, title, 12, WHITE, 560)
        for i, (head, a, b) in enumerate(stages):
            x = 18 + 196*i
            box(c, x, 42, 172, 89, PANEL, 5)
            label(c, x+10, 106, head, 12, (MINT, CYAN, GOLD)[i], 154)
            label(c, x+10, 81, a, 11, WHITE, 154, "Book")
            label(c, x+10, 61, b, 11, WHITE, 154, "Book")
            if i < 2 and name != "channel":
                arrow = "<" if name == "isolation" and i else ">"
                label(c, x+177, 80, arrow, 16, CYAN, 16)
        label(c, 18, 16, footer, 11, MINT, 560)
        c.save()
        pngs(data.getvalue(), [ART / (name + ".png")])

    data = io.BytesIO()
    c = Canvas(data, pagesize=(420, 560), invariant=1)
    c.setTitle("Growler EW | Kneeboard")
    paths = []
    for key, (title, rows) in CARDS.items():
        box(c, 0, 0, 420, 560, NAVY)
        label(c, 20, 531, "EA-18G    /    DCS WORLD                       QRC   " + key[:2], 12, MINT, 380)
        label(c, 20, 497, title, 23, WHITE, 380)
        for i, (heading, a, b) in enumerate(rows):
            y = 412 - i*75
            box(c, 18, y, 384, 69, PANEL, 5)
            label(c, 29, y+50, heading, 12, CYAN if i < 5 else GOLD, 362)
            label(c, 29, y+29, a, 15, WHITE, 362, "Book")
            label(c, 29, y+10, b, 15, WHITE, 362, "Book")
        label(c, 20, 14, "GROWLER EW     /     SIMULATION     •     DDI r24", 10, MINT, 380)
        c.showPage()
        paths.append(OUT / (key + ".png"))
    c.save()
    (OUT / "kneeboard.pdf").write_bytes(data.getvalue())
    pngs(data.getvalue(), paths)
    with zipfile.ZipFile(OUT / "kneeboard.zip", "w") as archive:
        for path in paths:
            archive.writestr(zipfile.ZipInfo(path.name), path.read_bytes())

def sections(nav):
    for entry in nav:
        for title, target in entry.items():
            if isinstance(target, str):
                yield title, target
            else:
                yield from sections(target)


def para(text, size=10, colour=INK, bold=False):
    style = ParagraphStyle("body", fontName="Bold" if bold else "Book",
                           fontSize=size, leading=size*1.35, textColor=colors.HexColor(colour))
    return Paragraph(text, style)


def inline(element):
    return "".join(("<b>" + escape(t.get_text()) + "</b>") if t.name in ("strong", "code")
                   else escape(t.get_text()) for t in element.children).replace("\n", " ")


W, H = A4
LEFT = 38
COL = W - 2*LEFT


def layout(soup, factor, c=None):
    """Measure before drawing. Never silently spill into the footer."""
    y = H-58
    def draw(item, gap=8):
        nonlocal y
        _, height = item.wrap(COL, H)
        y -= height
        if c:
            item.drawOn(c, LEFT, y)
        y -= gap*factor

    def picture(node):
        nonlocal y
        path = BOOK / node["src"]
        with Image.open(path) as im:
            w, h = im.size
        target = 610 if path.name == "mfd-test.png" else 330 if path.name == "mfd-detail.png" else 237
        ratio = min(COL / w, target*factor*factor / h)
        y -= h*ratio
        if c:
            c.drawImage(str(path), (W-w*ratio)/2, y, w*ratio, h*ratio)
        y -= 10*factor

    for element in soup.find_all(recursive=False):
        tag = element.name
        if tag in ("h1", "h2"):
            draw(para(inline(element), 21 if tag == "h1" else 13, TEAL, True))
        elif element.img:
            picture(element.img)
        elif tag in ("ol", "ul"):
            for i, li in enumerate(element.find_all("li")):
                prefix = str(i+1) + ". " if tag == "ol" else "• "
                draw(para(prefix + inline(li), 10.6*factor), 7)
        elif tag == "table":
            rows = [[para(inline(cell), 9.5*factor, WHITE if not i else INK, i == 0)
                     for cell in row.find_all(["th", "td"])] for i, row in enumerate(element.find_all("tr"))]
            widths = [COL*.36, COL*.64] if len(rows[0]) == 2 else [COL/len(rows[0])]*len(rows[0])
            draw(Table(rows, colWidths=widths, style=TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(PANEL)),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#E8F1F4"), colors.HexColor("#F4F8FA")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5)])))
        elif tag == "pre":
            for line in element.get_text().strip().splitlines():
                draw(para(escape(line), 8.6*factor, TEAL), 3)
            y -= 6
        elif tag == "blockquote":
            draw(para(inline(element.p), 10.5*factor, "#924111"))
        elif tag == "p":
            draw(para(inline(element), 10.6*factor))
        else:
            raise ValueError(f"Unknown Markdown structure {tag}")
    return y


def manual():
    chapters = [(title, path) for title, path in sections(NAV) if path not in ("index.md", "downloads.md")]
    c = Canvas(str(OUT / "growler-manual.pdf"), pagesize=A4, invariant=1)
    c.setTitle("Growler EW | Pilot and integration manual")
    box(c, 0, 0, W, H, NAVY)
    label(c, LEFT, 779, "DCS WORLD     /     EA-18G                                     EDITION    r24", 12, MINT, COL)
    label(c, LEFT, 707, "Growler EW", 44, WHITE, COL)
    label(c, LEFT, 675, "Pilot and integration manual", 21, CYAN, COL)
    c.drawImage(str(ART / "sortie.png"), LEFT, 490, COL, COL*174/600)
    label(c, LEFT, 455, "CONTENTS    /    SELECT A CHAPTER", 11, MINT, COL)
    for i, (name, path) in enumerate(chapters):
        x = LEFT + (i//12)*268
        y = 425 - (i%12)*28
        label(c, x, y, f"{i+2:02}", 10, CYAN, 21)
        label(c, x+25, y, name, 10.5, WHITE, 228, "Book")
        c.linkRect("", path, (x, y-4, x+247, y+13), relative=0, thickness=0)
    label(c, LEFT, 53, "Simulated instrument previews   •   Experimental DDI   •   Adapter 1.24", 10, GOLD, COL)
    c.showPage()
    for page, (title, path) in enumerate(chapters, 2):
        html = markdown.markdown((BOOK / path).read_text(encoding="utf-8"), extensions=["tables", "fenced_code"])
        soup = BeautifulSoup(html, "html.parser")
        c.bookmarkPage(path)
        c.addOutlineEntry(title, path)
        box(c, 0, H-36, W, 36, NAVY)
        label(c, LEFT, H-23, "GROWLER EW    /    DCS WORLD", 10, MINT, COL)
        label(c, W-104, H-23, f"r24    /    {page:02}", 10, WHITE, 85)
        for scale in (1, .97, .94, .91, .88, .85, .82):
            if layout(soup, scale) >= 38:
                break
        else:
            raise ValueError(f"Chapter exceeds one page: {path}")
        layout(soup, scale, c)
        label(c, LEFT, 22, "EA-18G    /    SIMULATION     •     GENERATED INSTRUMENT PREVIEWS", 8, TEAL, COL)
        c.showPage()
    c.save()
    print(f"Built {len(chapters)+1} pages and {len(CARDS)} cards")


def check_sources():
    for source, tokens in {
        "dcs/Growler_AEA_Script.lua": ['VR_MISSION_VERSION = "1.24"', 'NAME_PREFIX="[EA-18G]"',
                                       "barrageMinQuality=3", "#result.wingmen<4"],
        "dcs/Growler_AEA_Hook.lua": ["MAX_MISSION_PAYLOAD = 4096", "MISSION_REPLY_TIMEOUT = 3"],
        "dcs/mfd/page.lua": ["revision=24 left=HSI"],
        "dcs/mfd/device.lua": ["[3]=22,[2]=23", "[20]=28", 'control(4,"F1")'],
    }.items():
        code = (ROOT / source).read_text(encoding="utf-8")
        for token in tokens:
            if token not in code:
                raise ValueError(f"Review handbook against {source}: {token}")
    for title, version in (("Pair TDOA", "1.24"), ("Solo TDOA Test", "1.18"), ("HSD Test", "1.3")):
        with zipfile.ZipFile(ROOT / "missions" / f"Marianas Growler {title}.miz") as archive:
            script = archive.read("l10n/DEFAULT/Growler_AEA_Script.lua")
            if f'VR_MISSION_VERSION = "{version}"'.encode() not in script:
                raise ValueError(f"Review embedded adapter in {title}")
    for _, path in sections(NAV):
        md = (BOOK / path).read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^)]+)\)", md):
            if not link.startswith("https://") and not (BOOK / link).is_file():
                raise FileNotFoundError(f"{path}: {link}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Copy newly rendered previews from build/book")
    args = parser.parse_args()
    ART.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    if args.refresh:
        for preview in ["mfd/hsi-entry",
                        "mfd/mfd-test",
                        "mfd/mfd-detail",
                        "mfd/emit-waypoint",
                        "pods/02-three-pods",
                        "pods/03-channel-picker",
                        "base/18-esm-focus",
                        "base/26-esm-shared-by",
                        "base/36-hsd-cooperative-guide",
                        "base/47-bearing-only-transfer-disabled",
                        "base/33-esm-events",
                        "base/25-esm-offline",
                        "base/32-esm-tdoa-complete",
                        "base/34-esm-options"]:
            shutil.copyfile(ROOT / "build/book" / (preview + ".png"), ART / (Path(preview).name + ".png"))
    artwork()
    manual()
    check_sources()
