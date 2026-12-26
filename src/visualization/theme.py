"""Design tokens, the Plotly chart template and the stylesheet loader.

One place defines the look of Aisle Analytics (see docs/DESIGN_SYSTEM.md):

* Brand — Cloud Blue, Sky White, Store Yellow, Deep Navy. White on Cloud Blue
  is 3.6:1, so it is used for large text and marks only; ``BLUE_INK`` is the
  step for links, controls and small text (5.4:1 on white).
* Chart palette — a fixed categorical order starting with Cloud Blue, checked
  for colour-vision deficiency. Hues follow the entity, never its rank.
* Status colours — reserved for order outcomes (good / warning / serious /
  critical) and always shown with a text label.
* Sequential — one blue hue, light → dark. Diverging — blue ↔ red with a gray
  midpoint.

``assets/aisle.css`` reads the tokens as CSS variables. The app runs in a
single light theme, so charts can use fixed colours.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import plotly.graph_objects as go
import plotly.io as pio

STYLESHEET = Path(__file__).resolve().parents[2] / "assets" / "aisle.css"

# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------
FONT = "'Source Sans', 'Segoe UI', system-ui, -apple-system, sans-serif"           # bundled with Streamlit
FONT_SIGN = "Bahnschrift, 'DIN Alternate', 'Source Sans', 'Segoe UI', sans-serif"  # signage face, system-installed

CLOUD = "#398CCB"          # Cloud Blue: signs, shelf edges, chart series 1
BLUE_INK = "#1F6FA8"       # Cloud Blue for text and controls
SKY = "#E8F3FA"            # Sky White: secondary surfaces
PAGE = "#F4F9FC"           # page background, a lighter Sky White
YELLOW = "#F5C84C"         # Store Yellow: aisle numbers, current location, lead KPI
YELLOW_TINT = "#FEF7E0"
YELLOW_INK = "#7A5600"     # text on the yellow tint (6.2:1)
NAVY = "#253746"           # Deep Navy: text, sidebar, back-of-store signs

INK = NAVY                 # primary text (12.3:1 on white)
INK_2 = "#536574"          # secondary text (6.0:1 on white)
SURFACE = "#FFFFFF"        # card / chart surface
GRID = "#E6EDF2"           # gridline hairline
AXIS = "#B7C6D1"           # baseline / axis
BORDER = "#D3E0E9"
ACCENT = BLUE_INK          # UI accent (buttons, highlights)

# Categorical palette, fixed order. Worst neighbours: ΔE 10.0 under simulated
# CVD (target 8), 21.1 in normal vision (floor 15); slots 1-3 pass all-pairs.
PALETTE = [CLOUD, "#E2703A", "#12A87F", "#D99A00", "#D9659A", "#2F8A3B", "#6F5BC9", "#D1495B"]
SERIES_1 = PALETTE[0]
SERIES_2 = PALETTE[1]
SERIES_1_FILL = "rgba(57,140,203,0.12)"
MUTED = "#C3D0DA"          # de-emphasised marks ("the rest" when one is highlighted)
CONTEXT = "#7E909E"        # context series (previous period, averages)

# Status palette — order outcomes only, always with a label.
STATUS = {"good": "#2E9E4F", "warning": "#F2B21B", "serious": "#EE8A55", "critical": "#CF3F45",
          "info": CLOUD, "neutral": "#8A9BA8"}
OUTCOME_COLORS = {
    "Delivered": STATUS["good"],
    "In transit": STATUS["info"],
    "Shipped, untracked": STATUS["neutral"],
    "Pending": STATUS["warning"],
    "Returned": STATUS["serious"],
    "Lost / damaged": "#7A4B2A",
    "Cancelled": STATUS["critical"],
}

SEQUENTIAL = ["#E3F0F9", "#CDE3F3", "#B4D5ED", "#99C6E6", "#7DB5DE", "#5FA3D5", "#398CCB",
              "#2F7FBD", "#2873AE", "#22669C", "#1D5988", "#184B73", "#133D5E"]
SEQUENTIAL_SCALE = [[i / (len(SEQUENTIAL) - 1), c] for i, c in enumerate(SEQUENTIAL)]
DIVERGING_SCALE = [[0.0, "#1D5988"], [0.25, "#7DB5DE"], [0.5, "#EFEFEF"],
                   [0.75, "#F0A09B"], [1.0, "#B3363A"]]

TEMPLATE_NAME = "aisle"


def color_map(values, palette: list[str] | None = None) -> dict[str, str]:
    """Stable entity → colour mapping (sorted, so filters never repaint)."""
    pal = palette or PALETTE
    return {v: pal[i % len(pal)] for i, v in enumerate(sorted(map(str, values)))}


# ---------------------------------------------------------------------------
# Plotly template
# ---------------------------------------------------------------------------
def register_template() -> None:
    if TEMPLATE_NAME in pio.templates:
        return
    axis_common = dict(
        automargin=True, zeroline=False, title=dict(font=dict(size=12, color=INK_2), standoff=8),
        tickfont=dict(size=11, color=INK_2), linecolor=AXIS, ticks="", showline=False,
    )
    pio.templates[TEMPLATE_NAME] = go.layout.Template(
        layout=dict(
            font=dict(family=FONT, size=12, color=INK),
            title=dict(font=dict(family=FONT_SIGN, size=15, color=INK, weight=600),
                       x=0, xanchor="left", y=0.98, yanchor="top"),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            colorway=PALETTE,
            margin=dict(l=8, r=12, t=44, b=8),
            hoverlabel=dict(bgcolor=NAVY, bordercolor=NAVY, font=dict(family=FONT, size=12, color="#FFFFFF")),
            legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0,
                        title=dict(text=""), font=dict(size=11, color=INK_2), bgcolor="rgba(0,0,0,0)"),
            xaxis=dict(**axis_common, showgrid=False),
            yaxis=dict(**axis_common, showgrid=True, gridcolor=GRID, gridwidth=1),
            bargap=0.32,
            bargroupgap=0.08,
            barcornerradius=3,
            hovermode="closest",
            modebar=dict(bgcolor="rgba(0,0,0,0)", color=AXIS, activecolor=BLUE_INK),
            colorscale=dict(sequential=SEQUENTIAL_SCALE, diverging=DIVERGING_SCALE),
        ),
        data=dict(
            scatter=[go.Scatter(line=dict(width=2), marker=dict(size=8))],
            bar=[go.Bar(marker=dict(line=dict(width=0)))],
        ),
    )


register_template()


# ---------------------------------------------------------------------------
# Stylesheet
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def stylesheet() -> str:
    """``assets/aisle.css`` with the tokens above as CSS variables."""
    tokens = {"cloud": CLOUD, "blue-ink": BLUE_INK, "sky": SKY, "page": PAGE, "yellow": YELLOW,
              "yellow-tint": YELLOW_TINT, "yellow-ink": YELLOW_INK, "navy": NAVY, "ink": INK, "ink2": INK_2,
              "surface": SURFACE, "border": BORDER, "good": "#1E7B34", "bad": "#B3363A",
              "font": FONT, "font-sign": FONT_SIGN}
    root = ":root{" + "".join(f"--{k}:{v};" for k, v in tokens.items()) + "}"
    return f"<style>{root}\n{STYLESHEET.read_text(encoding='utf-8')}</style>"
