"""Generate the builder's illustrated section layout choices."""

from pathlib import Path
from xml.sax.saxutils import escape


STATIC = Path(__file__).resolve().parents[1] / "static"


def rect(x, y, width, height, fill, radius=0, stroke=None):
    border = f' stroke="{stroke}"' if stroke else ""
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}" fill="{fill}"{border}/>'


def label(x, y, content, size=13, color="#45392f", weight=400, family="Arial,sans-serif"):
    return f'<text x="{x}" y="{y}" fill="{color}" font-family="{family}" font-size="{size}" font-weight="{weight}">{escape(content)}</text>'


def lines(x, y, widths, color="#d5c7b7", gap=15, height=6):
    return "".join(rect(x, y + index * gap, width, height, color, 3) for index, width in enumerate(widths))


def photo(x, y, width, height):
    cx, cy = x + width * .57, y + height * .53
    return (
        rect(x, y, width, height, "url(#photo)", 7)
        + f'<circle cx="{cx}" cy="{cy}" r="{min(width, height) * .38}" fill="#e8dcc9"/>'
        + f'<circle cx="{cx}" cy="{cy}" r="{min(width, height) * .29}" fill="#faf4e9"/>'
        + f'<ellipse cx="{cx}" cy="{cy}" rx="{min(width, height) * .19}" ry="{min(width, height) * .12}" fill="#b66d3c" transform="rotate(-18 {cx} {cy})"/>'
        + f'<circle cx="{cx - 18}" cy="{cy + 14}" r="6" fill="#738551"/>'
        + f'<circle cx="{cx + 23}" cy="{cy - 12}" r="7" fill="#b94e3b"/>'
    )


def frame(content):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 220">'
        '<defs><linearGradient id="photo" x2="1" y2="1"><stop stop-color="#755742"/>'
        '<stop offset="1" stop-color="#c9a27b"/></linearGradient></defs>'
        + rect(0, 0, 600, 220, "#f1e9dc", 9)
        + rect(7, 6, 586, 208, "#fffaf3", 5, "#d8c8b7")
        + rect(7, 6, 586, 28, "#fffdf9", 5)
        + label(26, 25, "Your Restaurant", 13, "#45392f", 700, "Georgia,serif")
        + label(467, 24, "Menu   About   Visit", 9, "#7b6b5c")
        + '<path d="M7 34h586" stroke="#e8dfd2"/>'
        + content + "</svg>"
    )


def heading(title, x=30, y=83):
    return label(x, y - 25, "YOUR RESTAURANT", 9, "#a4613c", 700) + label(x, y, title, 24, "#45392f", 700, "Georgia,serif")


previews = {}

previews["about-split"] = frame(
    heading("Our Story", 34, 100)
    + lines(34, 117, [238, 216, 226, 182], gap=17)
    + rect(34, 190, 82, 8, "#a4613c", 3)
    + photo(320, 48, 250, 150)
)
previews["about-centered"] = frame(
    label(252, 63, "OUR STORY", 9, "#a4613c", 700)
    + label(218, 90, "Made with care", 24, "#45392f", 700, "Georgia,serif")
    + lines(192, 102, [220, 188], gap=11, height=5)
    + photo(119, 135, 362, 70)
)

previews["locations-cards"] = frame(
    heading("Find us", 30, 82)
    + "".join(
        rect(x, 101, 164, 98, "#ffffff", 7, "#e2d5c5")
        + photo(x + 5, 106, 154, 43)
        + label(x + 12, 166, name, 13, "#45392f", 700, "Georgia,serif")
        + label(x + 12, 184, city, 9, "#7b6b5c")
        for x, name, city in [(30, "City Centre", "Kuala Lumpur"), (218, "Riverside", "Petaling Jaya"), (406, "Garden", "Subang Jaya")]
    )
)
previews["locations-list"] = frame(
    heading("Our locations", 30, 79)
    + "".join(
        rect(30, y, 540, 36, "#ffffff", 5, "#e2d5c5")
        + label(44, y + 23, name, 13, "#45392f", 700, "Georgia,serif")
        + label(265, y + 22, city, 10, "#7b6b5c")
        + label(544, y + 22, "›", 18, "#a4613c", 700)
        for y, name, city in [(92, "City Centre", "Kuala Lumpur"), (133, "Riverside", "Petaling Jaya"), (174, "Garden", "Subang Jaya")]
    )
)
previews["locations-map"] = frame(
    heading("Visit us", 30, 80)
    + "".join(
        rect(30, y, 215, 45, "#ffffff" if y != 96 else "#f4e8d8", 5, "#e2d5c5")
        + label(44, y + 20, name, 12, "#45392f", 700, "Georgia,serif")
        + label(44, y + 35, city, 9, "#7b6b5c")
        for y, name, city in [(96, "City Centre", "Kuala Lumpur"), (149, "Riverside", "Petaling Jaya")]
    )
    + rect(258, 49, 312, 150, "#e5ebe0", 7)
    + '<path d="M262 165l303-86M286 52l120 146M475 51l-53 145" stroke="#fffaf3" stroke-width="13"/>'
    + '<path d="M390 119c0-18 28-18 28 0 0 11-14 28-14 28s-14-17-14-28" fill="#a4613c"/>'
    + '<circle cx="404" cy="119" r="5" fill="#fffaf3"/>'
)


def field(x, y, width):
    return rect(x, y, width, 23, "#fffdf9", 4, "#d9cbbb")


previews["booking-split"] = frame(
    heading("Book a table", 30, 87)
    + lines(30, 103, [206, 187, 172], gap=17)
    + label(30, 180, "We look forward to seeing you.", 10, "#7b6b5c")
    + rect(288, 48, 282, 151, "#ffffff", 7, "#e1d3c2")
    + label(307, 70, "Request a reservation", 15, "#45392f", 700, "Georgia,serif")
    + field(307, 81, 114) + field(431, 81, 119)
    + field(307, 113, 114) + field(431, 113, 119)
    + rect(307, 152, 243, 29, "#965b39", 4)
    + label(385, 171, "Send request", 11, "#ffffff", 700)
)
previews["booking-centered"] = frame(
    label(252, 58, "JOIN US", 9, "#a4613c", 700)
    + label(215, 85, "Book a table", 24, "#45392f", 700, "Georgia,serif")
    + lines(202, 99, [198], height=5)
    + rect(72, 118, 456, 82, "#ffffff", 7, "#e1d3c2")
    + field(90, 136, 126) + field(226, 136, 126) + field(362, 136, 147)
    + rect(205, 169, 190, 22, "#965b39", 4)
    + label(258, 184, "Send request", 10, "#ffffff", 700)
)

previews["careers-cards"] = frame(
    heading("Join our team", 30, 80)
    + "".join(
        rect(x, 102, 254, 94, "#ffffff", 7, "#e1d3c2")
        + label(x + 17, 128, role, 15, "#45392f", 700, "Georgia,serif")
        + label(x + 17, 150, "Full time  ·  Kuala Lumpur", 9, "#7b6b5c")
        + lines(x + 17, 163, [150, 120], gap=11, height=5)
        for x, role in [(30, "Chef de Partie"), (316, "Service Lead")]
    )
)
previews["careers-list"] = frame(
    heading("Open roles", 30, 77)
    + "".join(
        rect(30, y, 540, 35, "#ffffff", 5, "#e1d3c2")
        + label(44, y + 22, role, 13, "#45392f", 700, "Georgia,serif")
        + label(385, y + 21, "View position  →", 10, "#a4613c", 700)
        for y, role in [(91, "Chef de Partie"), (132, "Service Lead"), (173, "Barista")]
    )
)

previews["footer-simple"] = frame(
    heading("Good food, good company", 30, 92)
    + lines(30, 109, [277, 238], gap=14)
    + rect(7, 160, 586, 54, "#f3e8d9")
    + label(30, 187, "Your Restaurant", 17, "#45392f", 700, "Georgia,serif")
    + label(345, 185, "Contact    Instagram    © 2026", 10, "#7b6b5c")
)
previews["footer-information"] = frame(
    rect(7, 34, 586, 180, "#f5ecdf")
    + label(30, 72, "Your Restaurant", 20, "#45392f", 700, "Georgia,serif")
    + label(30, 94, "Fresh food, warm welcome.", 11, "#7b6b5c")
    + label(291, 71, "Explore", 13, "#45392f", 700)
    + label(417, 71, "Visit", 13, "#45392f", 700)
    + "".join(label(291, y, item, 10, "#7b6b5c") for y, item in [(94, "Menu"), (116, "About"), (138, "Careers")])
    + "".join(label(417, y, item, 10, "#7b6b5c") for y, item in [(94, "Locations"), (116, "Contact"), (138, "Opening hours")])
    + '<path d="M30 175h540" stroke="#d9c9b7"/>'
    + label(30, 196, "© 2026 Your Restaurant", 10, "#7b6b5c")
)
previews["footer-visit"] = frame(
    rect(7, 34, 586, 180, "#45352b")
    + label(30, 69, "COME SAY HELLO", 9, "#dfb793", 700)
    + label(30, 101, "See you soon", 29, "#fffaf3", 700, "Georgia,serif")
    + label(30, 124, "Good food is better together.", 11, "#e4d6c8")
    + rect(384, 74, 91, 29, "#fffaf3", 4)
    + rect(483, 74, 87, 29, "#45352b", 4, "#baa48e")
    + label(402, 93, "Find us", 10, "#45352b", 700)
    + label(500, 93, "Book now", 10, "#fffaf3", 700)
    + '<path d="M30 167h540" stroke="#8a7160"/>'
    + label(30, 191, "Your Restaurant", 14, "#fffaf3", 700, "Georgia,serif")
    + label(429, 190, "© 2026  ·  Contact", 9, "#d6c5b4")
)

previews["promotion-announcement"] = frame(
    heading("Today's menu", 30, 88)
    + lines(30, 105, [286, 245], gap=16)
    + rect(7, 151, 586, 63, "#f2e2cf")
    + label(30, 171, "CURRENT PROMOTION", 9, "#a4613c", 700)
    + label(30, 195, "Lunch Special", 23, "#45392f", 700, "Georgia,serif")
    + rect(460, 169, 108, 27, "#965b39", 4)
    + label(478, 187, "See the menu", 10, "#ffffff", 700)
)
previews["promotion-banner"] = frame(
    rect(24, 51, 552, 147, "#f2e6d7", 8)
    + label(42, 79, "CURRENT PROMOTION", 9, "#a4613c", 700)
    + label(42, 113, "Weekend Treat", 25, "#45392f", 700, "Georgia,serif")
    + lines(42, 127, [203, 173], gap=13, height=5)
    + rect(42, 168, 104, 22, "#965b39", 4)
    + label(62, 183, "Explore offer", 9, "#ffffff", 700)
    + photo(307, 51, 269, 147)
)
previews["promotion-cards"] = frame(
    heading("Current offers", 30, 78)
    + "".join(
        rect(x, 93, 254, 106, "#ffffff", 7, "#e1d3c2")
        + photo(x + 5, 98, 244, 48)
        + label(x + 15, 164, title, 15, "#45392f", 700, "Georgia,serif")
        + label(x + 15, 182, detail, 9, "#7b6b5c")
        for x, title, detail in [(30, "Lunch Special", "Weekdays only"), (316, "Weekend Treat", "Saturday and Sunday")]
    )
)

for name, svg in previews.items():
    (STATIC / f"layout-{name}.svg").write_text(svg + "\n", encoding="utf-8")


def menu_frame(height, content):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 {height}">'
        '<defs><linearGradient id="photo" x2="1" y2="1"><stop stop-color="#755742"/>'
        '<stop offset="1" stop-color="#c9a27b"/></linearGradient></defs>'
        + rect(0, 0, 600, height, "#f3ecdf", 9)
        + rect(6, 5, 588, height - 10, "#fffaf3", 5, "#d8c8b7")
        + content + "</svg>"
    )


menu_previews = {
    "list-photo-large": menu_frame(
        220,
        label(40, 42, "The menu", 30, "#46372c", 400, "Georgia,serif")
        + '<path d="M39 56h521" stroke="#d9c8b8"/>'
        + "".join(
            photo(42, y, 70, 37)
            + label(128, y + 17, f"Menu item {index}", 16, "#5f5146", 700, "Georgia,serif")
            + label(128, y + 33, "Freshly made for you", 10, "#8b7c6c")
            + label(505, y + 23, "RM --", 14, "#965b39", 700)
            for index, y in enumerate((65, 112, 159), start=1)
        )
    ),
    "list-photo": menu_frame(
        80,
        label(24, 34, "The menu", 20, "#46372c", 400, "Georgia,serif")
        + "".join(
            photo(204, y, 31, 15)
            + label(244, y + 11, f"Menu item {index}", 10, "#5f5146")
            + label(522, y + 11, "RM --", 10, "#965b39", 700)
            for index, y in enumerate((11, 32, 53), start=1)
        )
    ),
    "category-photo-large": menu_frame(
        220,
        label(40, 42, "The menu", 30, "#46372c", 400, "Georgia,serif")
        + rect(40, 58, 150, 29, "#965b39", 15)
        + rect(200, 58, 150, 29, "#eee2d1", 15)
        + label(70, 78, "Category 1", 14, "#ffffff", 700)
        + label(230, 78, "Category 2", 14, "#5f5146", 700)
        + "".join(
            rect(x, 101, 245, 105, "#ffffff", 5, "#e5d6c5")
            + photo(x + 6, 106, 233, 52)
            + label(x + 15, 179, f"Menu item {index}", 17, "#5f5146", 700, "Georgia,serif")
            + label(x + 180, 179, "RM --", 12, "#965b39", 700)
            for index, x in enumerate((40, 301), start=1)
        )
    ),
    "category-photo": menu_frame(
        80,
        label(24, 34, "The menu", 20, "#46372c", 400, "Georgia,serif")
        + rect(198, 11, 143, 20, "#965b39", 10)
        + rect(348, 11, 143, 20, "#eee2d1", 10)
        + label(231, 25, "Category 1", 10, "#ffffff", 700)
        + label(381, 25, "Category 2", 10, "#5f5146", 700)
        + "".join(
            rect(x, 38, 175, 31, "#ffffff", 3, "#e5d6c5")
            + photo(x + 4, 42, 42, 23)
            + label(x + 52, 57, f"Menu item {index}", 10, "#5f5146")
            for index, x in enumerate((198, 381), start=1)
        )
    ),
    "upload-list-large": menu_frame(
        220,
        label(39, 49, "Uploaded menu", 27, "#46372c", 400, "Georgia,serif")
        + label(39, 78, "Pages scroll one after another", 13, "#7b6b5c")
        + rect(40, 106, 132, 27, "#eee2d1", 5)
        + label(64, 124, "Page 1  ↓  Page 2", 11, "#965b39", 700)
        + "".join(
            rect(280, y, 266, 78, "#ffffff", 4, "#d2bd9e")
            + label(297, y + 22, title, 16, "#46372c", 400, "Georgia,serif")
            + lines(298, y + 34, [220, 203, 217], gap=11, height=4)
            for y, title in [(17, "The menu"), (117, "Drinks & desserts")]
        )
        + label(399, 110, "↓", 19, "#965b39", 700)
    ),
    "upload-list": menu_frame(
        80,
        label(24, 34, "Uploaded menu", 18, "#46372c", 400, "Georgia,serif")
        + "".join(
            rect(230, y, 320, 25, "#ffffff", 3, "#d2bd9e")
            + label(242, y + 16, title, 10, "#46372c", 400, "Georgia,serif")
            + lines(364, y + 9, [153, 128], gap=9, height=3)
            for y, title in [(9, "Page 1 · The menu"), (45, "Page 2 · Drinks")]
        )
        + label(383, 43, "↓", 11, "#965b39", 700)
    ),
}

for name, svg in menu_previews.items():
    (STATIC / f"menu-{name}.svg").write_text(svg + "\n", encoding="utf-8")

print(f"Generated {len(previews)} layout previews and {len(menu_previews)} menu previews in {STATIC}")
