"""Generate industry-neutral SVG diagrams for builder layout choices."""

from pathlib import Path


OUT = Path(__file__).resolve().parents[1] / "static" / "template-icons"
INK = "#7b6557"
ACCENT = "#995539"
PAPER = "#fffdf9"


def box(x, y, width, height, fill=PAPER, radius=7, stroke="#d8c8b7"):
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}" fill="{fill}" stroke="{stroke}" stroke-width="3"/>'


def bars(x, y, widths, gap=13):
    return "".join(box(x, y + index * gap, width, 6, "#b7aa9c", 3, "none") for index, width in enumerate(widths))


def image(x, y, width, height):
    return (f'<g transform="translate({x} {y}) scale({width / 100} {height / 70})">'
            '<rect width="100" height="70" rx="7" fill="#e9e2d7" stroke="#cbbdad" stroke-width="2"/>'
            '<circle cx="73" cy="19" r="8" fill="#c99a70"/>'
            '<path d="M8 59 34 32 52 48 65 36 93 62" fill="none" stroke="#8caa98" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'
            '</g>')


def page(content, header=True):
    top = box(106, 18, 388, 184, "#fffaf4", 12)
    if header:
        top += box(124, 36, 24, 24, "#d4b49a", 6, "none") + bars(365, 42, [42], 11) + bars(425, 42, [42], 11)
        top += '<path d="M107 70h386" stroke="#e5d9cb" stroke-width="3"/>'
    return top + content


def cards(y=89, photos=True):
    content = ""
    for x in (132, 254, 376):
        content += box(x, y, 92, 88, "#fff", 7)
        content += image(x + 8, y + 7, 76, 40) if photos else bars(x + 10, y + 19, [70, 57, 64], 15)
        if photos:
            content += bars(x + 10, y + 58, [65, 48], 12)
    return content


ICONS = {
    "header-right": page(image(132, 89, 104, 79) + bars(264, 99, [165, 125, 146], 20)),
    "header-center": page(image(132, 89, 104, 79) + bars(264, 99, [165, 125, 146], 20)).replace('x="365" y="42"', 'x="303" y="42"').replace('x="425" y="42"', 'x="365" y="42"'),
    "header-sidebar": box(106, 18, 388, 184, "#fffaf4", 12) + box(124, 36, 72, 148, "#efe4d7", 7, "none") + bars(139, 80, [38, 34, 40], 20) + image(219, 54, 249, 106) + bars(231, 173, [132]),
    "split": page(bars(132, 100, [118, 98, 108], 19) + image(285, 87, 180, 91)),
    "centered": page(bars(246, 86, [107, 84], 15) + image(198, 119, 204, 62)),
    "strip": page(box(124, 94, 352, 37, "#eedcc9", 5, "none") + bars(142, 109, [178])),
    "banner": page(bars(132, 103, [124, 96, 115], 18) + image(290, 85, 174, 98)),
    "cards": page(cards()),
    "list": page("".join(box(132, 86 + i * 31, 336, 25, "#fff", 5) + box(141, 92 + i * 31, 25, 13, "#d7c4b1", 3, "none") + bars(178, 96 + i * 31, [174]) for i in range(3))),
    "map": page(box(132, 87, 147, 92, "#fff", 5) + bars(146, 101, [110, 88, 105, 81], 18) + box(292, 87, 174, 92, "#e3ece6", 5) + '<path d="M379 110c-20 0-20 24 0 40 20-16 20-40 0-40z" fill="#995539"/><circle cx="379" cy="122" r="5" fill="#fff"/>'),
    "poster": page(box(246, 80, 108, 107, "#e9e2d7", 5) + image(258, 89, 84, 53) + bars(261, 151, [77, 58], 13)),
    "flip": page(box(164, 83, 134, 104, "#fff", 4) + box(298, 83, 134, 104, "#fff", 4) + bars(179, 99, [91, 70, 84], 18) + image(312, 96, 105, 66)),
    "single": page('<path d="m159 132 13-13m-13 13 13 13m270-26 13 13-13 13" fill="none" stroke="#995539" stroke-width="5" stroke-linecap="round"/>' + box(206, 79, 188, 110, "#fff", 5) + image(222, 90, 156, 64) + bars(225, 163, [136])),
    "categories": page(box(132, 84, 78, 17, "#d7c4b1", 8, "none") + box(218, 84, 78, 17, "#efe4d7", 8, "none") + box(304, 84, 78, 17, "#efe4d7", 8, "none") + cards(108)),
    "footer-simple": page(bars(132, 90, [143, 109], 18) + box(107, 153, 386, 49, "#eee0d0", 0, "none") + bars(132, 173, [122]) + bars(358, 173, [95])),
    "footer-information": page(bars(132, 91, [116, 82], 17) + box(107, 142, 386, 60, "#eee0d0", 0, "none") + bars(132, 155, [85, 60], 18) + bars(268, 155, [74, 59], 18) + bars(396, 155, [69, 56], 18)),
    "footer-visit": page(bars(132, 91, [137, 106], 17) + box(107, 138, 386, 64, "#d9bc9f", 0, "none") + bars(132, 157, [145, 108], 17) + box(382, 155, 76, 27, ACCENT, 5, "none")),
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, content in ICONS.items():
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 220" role="img" '
               f'aria-label="{name.replace("-", " ")} layout diagram">'
               '<rect width="600" height="220" rx="12" fill="#f3ecdf"/>'
               f'{content}</svg>')
        (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
