"""The one visual language every open-coder-ai figure is drawn in.

The standard this implements, and the reasoning behind each rule:
https://github.com/open-coder-ai/.github/blob/main/VISUAL.md

Four repositories carry this file byte-identically while configuring `ruff format` at
three different line lengths (88, 100 and 120), so no formatted output could satisfy all
of them. Every statement here therefore fits on a single line under 88 characters and
nothing is split across lines: a formatter at any width finds nothing to join or wrap.
Keep it that way when editing.
"""

# Horizon: a dark night sky, one sunrise, gold as the only accent. One dark picture
# serves light and dark mode, so both theme names resolve to the same values.
THEMES = ("light", "dark")

GROUND = "#0B1220"
PANEL = "#141E33"
RAISED = "#1D2944"
RESULT = "#24305C"
WARNING = "#3A2D17"
LINE = "#2C3A57"
INK = "#FFFFFF"
SOFT = "#D0DCF2"
QUIET = "#B3C0DA"
GOLD = "#FFDF99"  # headings and the one important word; never strength

# Meaning, always beside a word or a sign that says the same.
GOOD = {"text": "#9FE3C4", "fill": "#15352A"}
PARTLY = {"text": "#F1CF9B", "fill": WARNING}
BAD = {"text": "#F4B9B2", "fill": "#3D1F1D"}
UNSURE = {"text": "#C9C5FF", "fill": "#2A2750"}

# The sky of the covers: background from the top down, stars, earth's edge, sunrise.
SKY = {"top": "#020417", "middle": "#101C40", "low": "#2C4A84"}
STAR = "#B3CCFF"
RIM = "#7AB4FF"
SUN = ("#FFF9DB", "#FFCD83", "#B77150")
EARTH = ("#FFFBE6", "#F4B568", "#638FDC", "#244276", "#070F29")

# Enforcement is ordinal: advisory < in-agent < enforced. Never reorder these.
# One blue, brighter is stronger; each step reads as text on GROUND and PANEL.
_SCALE = ["#6288C4", "#7AB4FF", "#D3E5FF"]
ENFORCEMENT = dict.fromkeys(THEMES, _SCALE)

# agentseam grades five levels; the same blue walked in smaller steps.
_STEPS = ["#6288C4", "#6E9EE3", "#7AB4FF", "#A8CDFF", "#D3E5FF"]
LEVELS = dict.fromkeys(THEMES, _STEPS)

# Absence is not a low score, so it is its own grey and never a step of the blue.
# NEUTRAL is a quiet fill, lettered in QUIET; NEUTRAL_INK is its line or text on dark.
NEUTRAL = dict.fromkeys(THEMES, "#3A3F4A")
NEUTRAL_INK = dict.fromkeys(THEMES, "#929292")

SURFACE = dict.fromkeys(THEMES, GROUND)
TEXT = dict.fromkeys(THEMES, INK)
TEXT_SECONDARY = dict.fromkeys(THEMES, QUIET)

STROKE_WIDTH = 2
CORNER = 4
GAP = 2  # surface showing between adjacent fills
GRID_OPACITY = 0.3

SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, monospace"

_XML = (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ('"', "&quot;"))


def theme(name):
    """Every colour of one theme, resolved."""
    return {
        "enforcement": ENFORCEMENT[name],
        "levels": LEVELS[name],
        "neutral": NEUTRAL[name],
        "neutral_ink": NEUTRAL_INK[name],
        "surface": SURFACE[name],
        "text": TEXT[name],
        "secondary": TEXT_SECONDARY[name],
        "panel": PANEL,
        "raised": RAISED,
        "line": LINE,
        "gold": GOLD,
    }


def esc(s):
    """XML-escape a label."""
    out = str(s)
    for old, new in _XML:
        out = out.replace(old, new)
    return out


def open_svg(width, height, t, title, desc):
    """An accessible root element: the title and description are the alt text."""
    ns = 'xmlns="http://www.w3.org/2000/svg"'
    size = f'width="{width:d}" height="{height:d}"'
    view = f'viewBox="0 0 {width:d} {height:d}"'
    root = f'<svg {ns} {size} {view} role="img" aria-labelledby="t d">\n'
    alt = f'  <title id="t">{esc(title)}</title>\n'
    alt += f'  <desc id="d">{esc(desc)}</desc>\n'
    return root + alt + f'  <rect {size} fill="{t["surface"]}"/>\n'


def close_svg():
    return "</svg>\n"


def box(x, y, w, h, fill, stroke=None, rx=CORNER):
    """A rounded rectangle, filled and optionally outlined."""
    edge = f' stroke="{stroke}" stroke-width="{STROKE_WIDTH:d}"' if stroke else ""
    geom = f'x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}"'
    return f'  <rect {geom} rx="{rx:d}" fill="{fill}"{edge}/>\n'


def text(x, y, s, fill, size=13, family=SANS, weight="400", anchor="start"):
    """One line of type, anchored at (x, y)."""
    font = f'font-family="{family}" font-size="{size:g}" font-weight="{weight}"'
    place = f'x="{x:g}" y="{y:g}"'
    paint = f'fill="{fill}" text-anchor="{anchor}"'
    return f"  <text {place} {font} {paint}>{esc(s)}</text>\n"


def arrow(x1, y1, x2, y2, colour, head=6):
    """A straight connector with a solid head, drawn direction-aware."""
    ends = f'x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}"'
    paint = f'stroke="{colour}" stroke-width="{STROKE_WIDTH:d}"'
    line = f'  <line {ends} {paint} stroke-linecap="round"/>\n'
    if x1 == x2:  # vertical: the head's base sits back along the travel
        base = y2 - head if y2 > y1 else y2 + head
        wings = ((x2 - head, base), (x2 + head, base))
    else:
        base = x2 - head if x2 > x1 else x2 + head
        wings = ((base, y2 - head), (base, y2 + head))
    corners = ((x2, y2), *wings)
    pts = " ".join(f"{px:g},{py:g}" for px, py in corners)
    return line + f'  <polygon points="{pts}" fill="{colour}"/>\n'


def write_pair(stem, render):
    """`render(theme_colours, theme_name) -> svg string`, once per theme."""
    written = []
    for name in THEMES:
        path = f"{stem}-{name}.svg"
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render(theme(name), name))
        written.append(path)
    return written


def wrap(s, width):
    """Greedy wrap to `width` characters, so a label fits without a font metric."""
    words, lines, line = s.split(), [], ""
    for w in words:
        candidate = (line + " " + w).strip()
        if len(candidate) > width and line:
            lines.append(line)
            line = w
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines
