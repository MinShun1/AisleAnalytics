"""The store directory: the sidebar navigation, drawn as two hanging signboards.

Each department is a native ``st.page_link``, so a page change keeps the
session and its filters. The look is in ``assets/aisle.css``; this module adds
what CSS cannot know, the aisle numbers and pictograms.
"""
from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
from urllib.parse import quote

import streamlit as st

from src.visualization import theme as t
from src.visualization.departments import DEPARTMENTS, ZONES, Department

# aisle -> strokes on a 24 px grid, drawn for this project
PICTOGRAMS = {
    1: "<path d='M4.5 11.5v9h15v-9M9.8 20.5v-5.2h4.4v5.2'/>"                                         # storefront
       "<path d='M3 8.5 5.2 3.5h13.6L21 8.5a3 3 0 0 1-6 0 3 3 0 0 1-6 0 3 3 0 0 1-6 0Z'/>",
    2: "<path d='M2.5 4h2.7l2.4 11h10.3l2.6-7.5H6'/>"                                                 # trolley
       "<circle cx='9' cy='19.3' r='1.4'/><circle cx='16.6' cy='19.3' r='1.4'/>",
    3: "<path d='M3.5 3v18M20.5 3v18M3.5 11.8h17M3.5 20.5h17M7 20.5v-4.7h6.2v4.7'/>"                  # stocked shelf
       "<path d='M6.8 11.8V7h4.4v4.8M14.4 11.8V7.6l1-1.3V4.4h1.7v1.9l1 1.3v4.2'/>",
    4: "<path d='M4.8 16.5a7.2 7.2 0 0 1 14.4 0ZM3 20.3h18M12 9.2v-3M9.8 6.2h4.4'/>",                 # counter bell
    5: "<circle cx='9' cy='8' r='3.4'/>"                                                              # customers
       "<path d='M2.8 20.2v-.9A5.2 5.2 0 0 1 8 14.1h2a5.2 5.2 0 0 1 5.2 5.2v.9'/>"
       "<path d='M15.6 4.9a3.3 3.3 0 0 1 0 6.2M17.6 14.4a4.9 4.9 0 0 1 3.6 4.7v1.1'/>",
    6: "<rect x='4.8' y='2.8' width='14.4' height='18.4' rx='2'/><path d='M8.4 7.2h7.2'/>"            # calculator
       "<path d='M8.6 12.2h0M12 12.2h0M15.4 12.2h0M8.6 16.8h0M12 16.8h0M15.4 16.8h0' stroke-width='2.4'/>",
    7: "<rect x='8.4' y='2.8' width='7.2' height='3.6' rx='1'/><path d='m8.7 13.6 2.4 2.4 4.3-4.7'/>"  # inspection sheet
       "<path d='M8.4 4.6H6.6a1.8 1.8 0 0 0-1.8 1.8v13a1.8 1.8 0 0 0 1.8 1.8h10.8a1.8 1.8 0 0 0 1.8-1.8v-13"
       "a1.8 1.8 0 0 0-1.8-1.8h-1.8'/>",
}


def _pictogram(aisle: int, colour: str) -> str:
    svg = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke-width='2' "
           f"stroke-linecap='round' stroke-linejoin='round' stroke='{colour}'>{PICTOGRAMS[aisle]}</svg>")
    return f'url("data:image/svg+xml,{quote(svg)}")'


@lru_cache(maxsize=1)
def styles() -> str:
    """Aisle number and pictograms of every department, as CSS variables."""
    rules = (f'[class*="st-key-aisle-{d.aisle}"]{{--no:"{d.aisle}";--icon:{_pictogram(d.aisle, t.BLUE_INK)};'
             f"--icon-here:{_pictogram(d.aisle, t.YELLOW)};}}" for d in DEPARTMENTS)
    return f"<style>{''.join(rules)}</style>"


def store_directory(pages: Mapping[Department, st.Page], current: st.Page) -> None:
    """One board per zone. The current department's key ends in ``-here``."""
    st.html(styles())
    for zone, (heading, scope) in ZONES.items():
        departments = [d for d in DEPARTMENTS if d.zone == zone]
        with st.container(key=f"board-{zone}"):
            st.markdown(f"<div class='board-head'><strong>{heading}</strong><span>{scope}</span>"
                        f"<b>Aisles {departments[0].aisle}–{departments[-1].aisle}</b></div>", unsafe_allow_html=True)
            for d in departments:
                here = "-here" if pages[d].url_path == current.url_path else ""
                with st.container(key=f"aisle-{d.aisle}{here}"):
                    st.page_link(pages[d], label=f"{d.name} :small[{d.subject}]", width="stretch")
