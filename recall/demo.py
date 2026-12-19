"""Illustrated, entirely invented local fixtures for demos and tests."""

from datetime import date, datetime, timedelta

import qrcode
from PIL import Image, ImageDraw, ImageFont

from .search import embed, models_ready
from .store import Store

samples = [
    (
        "Firefox",
        "The art of going too far",
        "Reading list",
        "In the pursuit of discovery, this point has to be reached.\nGoing too far is the only way to chart the edge.",
        "essay",
    ),
    (
        "WhatsApp",
        "Back up your chats",
        "Messages",
        "WhatsApp backup QR code\nEncrypted backups · Set up a second device",
        "qr",
    ),
    (
        "Konsole",
        "Build stopped · atlas",
        "Atlas",
        "npm run test\nError: connection refused on localhost:8123\nCheck the test service",
        "code",
    ),
    (
        "Kate",
        "Fix test configuration",
        "Atlas",
        'export const config = {\n    baseURL: "http://localhost:8300",\n    retries: 2,\n};',
        "code",
    ),
    (
        "Konsole",
        "All tests passed",
        "Atlas",
        "npm run test\n✓ 36 tests passed\n✓ Artifacts ready",
        "code",
    ),
    (
        "Firefox",
        "A field guide to gradients",
        "Reading list",
        "Notes on color\nBuilding a visual language using light and shade.",
        "essay",
    ),
    (
        "Penpot",
        "Navigation studies",
        "Atlas",
        "Design system / Navigation\nField notes · Field guide · Capture ideas",
        "design",
    ),
    (
        "Firefox",
        "Product metrics · Overview",
        "Atlas",
        "Active members 24,809\nWeek over week +18.7% · Monthly cohort",
        "chart",
    ),
    (
        "Kate",
        "Draft launch notes",
        "Atlas",
        "Atlas v2 launch\nThe last mile\nWe rebuilt the whole workspace.",
        "code",
    ),
    (
        "Firefox",
        "North Coast · Travel notes",
        "Field notes",
        "North Coast\nA week along the cliffs · Route 04",
        "essay",
    ),
    (
        "Penpot",
        "Atlas · Component library",
        "Atlas",
        "Design system / Components\nTypographic scale · Buttons · Colors",
        "design",
    ),
    (
        "Firefox",
        "Analytics · Weekly traffic",
        "Atlas",
        "Weekly traffic 28,491\nReturning visitors 18,200 · Bounce rate 24%",
        "chart",
    ),
]


def render(r):
    app, title, project, body, kind = r
    im = Image.new("RGB", (1120, 650), "#eef1f9")
    d = ImageDraw.Draw(im)

    def txt(x, y, s, size=22, c="#202641", bold=False):
        font = ImageFont.truetype(
            "DejaVuSans" + ("-Bold" if bold else "") + ".ttf", size
        )
        d.text((x, y), s, font=font, fill=c, spacing=12)

    d.rectangle((0, 0, 1120, 55), fill="#171a29")
    for i, col in enumerate(["#f27c89", "#ffc97b", "#52ceae"]):
        d.ellipse((20 + i * 24, 22, 32 + i * 24, 34), fill=col)
    txt(115, 15, title, 18, "#d4daec")
    if kind == "essay":
        d.rectangle((0, 55, 1120, 650), fill="#fcf5e5")
        txt(
            60,
            92,
            "F I E L D   /   N O T E S                                     VOL. 04      —      ESSAYS",
            19,
        )
        d.line((60, 136, 1060, 136), fill="#302820")
        d.ellipse((735, 182, 1012, 459), fill="#ff754c")
        for i, c in enumerate(["#efac75", "#d77859", "#994f50", "#412f4b", "#211f38"]):
            y = 340 + 45 * i
            d.polygon(
                [(450, 650), (700, y + 30), (845, y + 60), (1120, y - 40), (1120, 650)],
                fill=c,
            )
        txt(
            58,
            188,
            title.replace("going ", "going\n")
            .replace("to gradients", "to\ngradients")
            .replace(" · ", "\n"),
            48,
            "#251e24",
            True,
        )
        import textwrap

        txt(60, 394, "\n".join(textwrap.wrap(body, 38)), 24)
    elif kind == "code":
        d.rectangle((0, 55, 1120, 650), fill="#11142a")
        d.rectangle((0, 55, 230, 650), fill="#1b1e33")
        txt(
            24,
            90,
            "EXPLORER\n\n⌄  atlas\n    ›  assets\n    ›  app\n    ›  tests\n    ›  shared\n    ›  tools",
            21,
            "#b6bfda",
        )
        txt(274, 95, "~/atlas   /   " + title, 21, "#95a1c7")
        for j, line in enumerate(body.splitlines()):
            txt(270, 177 + 48 * j, str(j + 1), 22, "#546383")
            txt(
                326,
                173 + 48 * j,
                line,
                25,
                ["#baa3ff", "#65e1d1", "#ffb695", "#d8dfff"][j % 4],
            )
        d.rectangle((0, 610, 1120, 650), fill="#6440df")
    elif kind == "qr":
        d.rounded_rectangle((245, 85, 875, 615), 30, fill="white")
        txt(372, 133, "Back up your chats", 32, "#116953", True)
        im.paste(
            qrcode.make("SYNTHETIC-ONLY").convert("RGB").resize((280, 280)), (420, 215)
        )
        txt(283, 536, "WhatsApp   /   Encrypted backups   /   Devices", 23)
    elif kind == "design":
        d.rectangle((0, 55, 1120, 650), fill="#201d2c")
        d.rounded_rectangle((60, 100, 1060, 603), 30, fill="#c6b6ff")
        txt(100, 146, "atlas    /    Design system", 30, "#433179")
        txt(100, 225, "Aa", 153, "#2e1c5d", True)
        for j, c in enumerate(["#532ff0", "#ff805e", "#ffcf68", "#d9ff6c"]):
            d.ellipse((455 + j * 112, 223, 637 + j * 112, 405), fill=c)
        txt(
            106,
            495,
            "01   Typography                  02   Brand colors                  03   Motion",
            22,
        )
    else:
        d.rectangle((0, 55, 215, 650), fill="#fff")
        txt(33, 95, "●  Atlas", 29, "#573aff", True)
        txt(30, 210, "Overview\n\nCampaigns\n\nAudience\n\nCalendar\n\nInsights", 20)
        txt(254, 100, "Overview", 33, bold=True)
        for j, (k, v) in enumerate(
            [("Visitors", "28,491"), ("Growth", "+18.7%"), ("Sessions", "56,212")]
        ):
            x = 255 + j * 278
            d.rounded_rectangle(
                (x, 174, x + 262, 311), 16, fill=["#6347e9", "white", "white"][j]
            )
            txt(x + 20, 198, k, 20, "white" if j == 0 else "#545c7a")
            txt(x + 20, 236, v, 35, "white" if j == 0 else "#222632", True)
        d.rounded_rectangle((255, 336, 1073, 612), 15, fill="white")
        txt(280, 358, "Weekly traffic", 22, bold=True)
        values = [
            68,
            55,
            107,
            83,
            46,
            94,
            113,
            70,
            121,
            109,
            85,
            133,
            159,
            130,
            153,
            164,
            158,
            110,
            131,
            178,
        ]
        pts = [(287 + 39 * j, 586 - v) for j, v in enumerate(values)]
        d.polygon([(287, 586), *pts, (1028, 586)], fill="#ded8ff")
        d.line(pts, fill="#674aff", width=6)
    return im


def demo(path):
    db = Store(path, "example archive", True)
    today = date.today()
    for j, s in enumerate(samples):
        app, title, proj, body, kind = s
        ts = datetime.now().timestamp() - (len(samples) - 1 - j) * 2450 - 180
        if j < 2:
            ts = (
                datetime.combine(
                    today - timedelta(days=(21 if not j else today.weekday() + 3)),
                    datetime.min.time(),
                ).timestamp()
                + 42000
            )
        if 2 <= j < 5:
            ts = (
                datetime.combine(
                    today - timedelta(days=(today.weekday() - 1) % 7 or 7),
                    datetime.min.time(),
                ).timestamp()
                + 36000
                + j * 420
            )
        im = render(s)
        if kind == "qr":
            ImageDraw.Draw(im).rectangle((420, 215, 700, 495), fill="#1c1e37")
        id, _ = db.add(
            dict(
                app=app,
                title=title,
                monitor=str(j % 2 + 1),
                url="https://example.org/atlas" if app == "Firefox" else "",
                ts=ts,
                project=proj,
                text=body,
                tags="qr" if kind == "qr" else kind,
                action="Viewed " + title,
            ),
            im,
        )
        if models_ready():
            embed(db, id)
    return db
