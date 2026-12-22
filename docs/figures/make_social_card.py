"""chock's GitHub social-preview card: name, one line, one number -- nothing else.

GitHub's social preview has one picture, and Horizon has one dark form. The number is
`len(SURFACE_AGENTS)`, the same count `make_surfaces.py` puts on its "one policy" fan-out, so
the two figures cannot drift apart on what chock claims to support.

chock already ships a separate, more elaborate social-preview asset
(docs/assets/social-preview.svg, built by docs/assets/gen_brand_assets.py) that a maintainer
uploads as the repository's actual GitHub social image. This card is the block-2 programme's
own minimal one, in the shared palette idiom; see the launch report for why both exist rather
than one replacing the other.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import palette as p

from chock.compile.surfaces import SURFACE_AGENTS

W, H = 1280, 640


def sky():
    """The Horizon sky and sunrise, low enough to stay behind no words."""
    stops = (("0", p.SKY["low"]), ("0.66", p.SKY["middle"]), ("1", p.SKY["top"]))
    night = "".join(f'<stop offset="{at}" stop-color="{c}"/>' for at, c in stops)
    sun = "".join(
        f'<stop offset="{at}" stop-color="{c}" stop-opacity="{o}"/>'
        for at, c, o in zip((0, 0.25, 1), p.SUN, (1, 0.8, 0), strict=True)
    )
    place = 'gradientUnits="userSpaceOnUse" cx="0" cy="0" r="1" gradientTransform'
    out = f'  <defs><radialGradient id="night" {place}="translate(640 640) scale(1050 640)">{night}</radialGradient>'
    out += f'<radialGradient id="sun" {place}="translate(640 586) scale(460 80)">{sun}</radialGradient></defs>\n'
    out += (
        f'  <rect width="{W}" height="{H}" fill="url(#night)"/>\n  <rect width="{W}" height="{H}" fill="url(#sun)"/>\n'
    )
    return (
        out + f'  <ellipse cx="640" cy="690" rx="1100" ry="104" fill="{p.GROUND}" stroke="{p.RIM}" stroke-width="3"/>\n'
    )


def render(t):
    n_agents = len(SURFACE_AGENTS)
    svg = p.open_svg(
        W,
        H,
        t,
        "chock",
        f"chock: one policy, compiled to every supported coding agent. {n_agents} agents supported.",
    )
    svg += sky()
    svg += p.text(80, 260, "chock", t["text"], 96, p.MONO, "700")
    svg += p.text(80, 330, "one policy, compiled to every coding agent", t["secondary"], 28)
    svg += p.text(80, 470, str(n_agents), t["gold"], 120, p.MONO, "700")
    svg += p.text(266, 470, "agents supported", t["secondary"], 28)
    return svg + p.close_svg()


if __name__ == "__main__":
    svg = render(p.theme("light"))
    with open("social-card.svg", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(svg)
    print("wrote social-card.svg")
    try:
        import cairosvg
    except ImportError:
        print("cairosvg not installed -- social-card.png left untouched")
    else:
        cairosvg.svg2png(url="social-card.svg", write_to="social-card.png", output_width=W, output_height=H)
        print("wrote social-card.png")
