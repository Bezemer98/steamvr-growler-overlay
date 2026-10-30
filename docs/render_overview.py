"""Render the reviewed architecture as a deterministic, shareable PNG."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).parent
W, H = 2400, 1760
im = Image.new("RGB", (W, H), "#0c1422")
d = ImageDraw.Draw(im)
WHITE, MUTED = "#edf3fc", "#a8b8cd"
GREEN, AMBER, RED, BLUE = "#69ddbc", "#f2c46c", "#ff8c91", "#83bbff"

def font(size, bold=False):
    return ImageFont.truetype("C:/Windows/Fonts/" + ("seguisb.ttf" if bold else "segoeui.ttf"), size)

def text(x, y, value, size=28, fill=WHITE, bold=False):
    d.text((x, y), value, font=font(size, bold), fill=fill)

def wrap(x, y, value, width, size=28, fill=MUTED, gap=9):
    words = value.split()
    line = ""
    for word in words:
        trial = (line + " " + word).strip()
        if d.textlength(trial, font=font(size)) > width and line:
            text(x, y, line, size, fill)
            y += size + gap
            line = word
        else:
            line = trial
    if line:
        text(x, y, line, size, fill)
    return y + size + gap

def box(rect, fill="#162236", outline="#30435f", radius=24):
    d.rounded_rectangle(rect, radius=radius, fill=fill, outline=outline, width=2)

def arrow(x1, y, x2, fill=BLUE, dashed=False):
    if dashed:
        for x in range(x1, x2 - 12, 22):
            d.line((x, y, min(x + 12, x2), y), fill=fill, width=4)
    else:
        d.line((x1, y, x2 - 12, y), fill=fill, width=4)
    d.polygon([(x2, y), (x2 - 17, y - 10), (x2 - 17, y + 10)], fill=fill)

text(72, 46, "GROWLER VR", 30, GREEN, True)
text(72, 94, "How the system connects — and where testing stopped", 51, WHITE, True)
text(72, 164, "Review of current files and last night's DCS logs  |  30 October 2026", 28, MUTED)

box((72, 236, 608, 690), "#112a38", "#27566b")
box((678, 236, 2328, 690), "#121e31", "#354964")
text(98, 255, "VR PC  /  192.168.1.75", 29, BLUE, True)
text(706, 255, "DCS SERVER  /  192.168.1.76", 29, BLUE, True)

nodes = [
    (98, 331, 580, 644, "01", "VR overlay", ["Large controls + live status", "SteamVR / OpenVR", "Connection profile checks TLS"], "Built; live VR validation pending", AMBER),
    (707, 331, 1175, 644, "02", "TLS bridge", ["Encrypted client connection", "TCP 44321", "Server private key stays here"], "Local TLS tests pass", GREEN),
    (1247, 331, 1693, 644, "03", "DCS server hook", ["Pairs the actual DCS pilot", "Local TCP 44322", "Routes allowed actions"], "Installed; listener confirmed", GREEN),
    (1857, 331, 2300, 644, "04", "Mission + jammer", ["Find occupied [EA-18G] unit", "Keep each unit's own state", "Use original jamming logic"], "Script + API registration logged", GREEN),
]
for x1, y1, x2, y2, num, title, lines, status, color in nodes:
    box((x1, y1, x2, y2), "#1b2a40", "#3a506d")
    text(x1 + 24, y1 + 17, num, 26, BLUE, True)
    text(x1 + 24, y1 + 59, title, 34, WHITE, True)
    yy = y1 + 117
    for line in lines:
        yy = wrap(x1 + 24, yy, line, x2 - x1 - 48, 25, MUTED, 7) + 6
    d.line((x1 + 24, y2 - 71, x2 - 24, y2 - 71), fill="#3a506d", width=1)
    wrap(x1 + 24, y2 - 53, status, x2 - x1 - 48, 22, color, 4)

arrow(584, 467, 700)
arrow(1180, 467, 1240)
arrow(1698, 467, 1849, RED, True)
text(1710, 412, "BLOCKED", 22, RED, True)
text(1703, 495, "DCS Lua", 22, RED)
text(1703, 525, "handoff", 22, RED)

box((72, 728, 2328, 930), "#321f2b", "#8d4d60")
text(100, 748, "CURRENT FINDING", 25, RED, True)
text(100, 791, "The mission API exists, but the hook cannot reach its data.", 38, WHITE, True)
wrap(100, 849, "Direct probes see no API. A mission wrapper runs, but its return data is empty. Changing to the scripting environment did not fix the round trip.", 2170, 28, "#e6c5ce", 7)

text(72, 971, "THE SIX STEPS", 28, GREEN, True)
text(435, 974, "Setup and normal use, in order", 26, MUTED)

steps = [
    ("1", "Install on both PCs", "Server: mission, hook and bridge. VR PC: overlay and trusted profile.", GREEN, "Prepared; server hook installed"),
    ("2", "Connect securely", "The app checks the server certificate automatically. No CRT installation.", GREEN, "TLS behavior verified locally"),
    ("3", "Pair your DCS session", "Enter /growler <code> in DCS chat. The server identifies the sender.", AMBER, "Pairing logic covered by tests"),
    ("4", "Follow your aircraft", "Use your occupied [EA-18G] unit. Each aircraft has separate jammer state.", AMBER, "Unit lookup covered by tests"),
    ("5", "Send controls; return status", "Reach the mission adapter and bring the result back to the panel.", RED, "Live DCS handoff unresolved"),
    ("6", "Validate in SteamVR", "Check VR input, F10, slot changes and two independent pilots.", AMBER, "Full live validation still needed"),
]
for i, (num, title, desc, color, status) in enumerate(steps):
    col, row = i % 3, i // 3
    x, y = 72 + col * 766, 1030 + row * 248
    box((x, y, x + 724, y + 224))
    d.ellipse((x + 22, y + 23, x + 68, y + 69), fill=color)
    text(x + 36, y + 25, num, 27, "#0c1422", True)
    text(x + 86, y + 25, title, 30, WHITE, True)
    wrap(x + 24, y + 88, desc, 674, 26, MUTED, 6)
    text(x + 24, y + 180, status, 24, color, True)

box((72, 1555, 2328, 1666), "#112b2c", "#2a5b55")
text(98, 1573, "13 / 13 automated checks pass", 31, GREEN, True)
text(748, 1577, "They simulate the DCS boundary; they do not prove the live handoff.", 27, WHITE)
text(98, 1621, "Next gate: fixed mission JSON round trip → desktop control → two pilots → VR.", 26, MUTED)
text(72, 1697, "Deleted chat unavailable. Assessment based on project files, installed hook/config and server logs. No live code changed in this review.", 23, MUTED)

im.save(OUT / "growler-vr-overview-2026-10-30.png")
print(OUT / "growler-vr-overview-2026-10-30.png")
