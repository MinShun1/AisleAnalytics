# Aisle Analytics design system

**Aisle Analytics** · Amazon E-Commerce Intelligence Platform · *Every Transaction Tells a Story.*

The product should feel like the management office of a large, well-organised store: overhead aisle
signs tell you where you are, shelf labels carry the numbers, and a store directory takes you
anywhere. The identity is original. It uses no logos, characters or branding of any retailer or
programme, and Aisle Analytics is not an official Amazon product.

## 1. Ideas that carry the identity

| Idea | Where it appears |
|---|---|
| **Aisle sign** | Page header: a hanging signboard with a yellow aisle number and the department name |
| **Store directory** | Sidebar: two hanging signboards with aisle numbers and pictograms. The current department is a yellow blade sign that points at the page |
| **Shelf labels** | KPI cards: white labels with a coloured shelf edge; the lead KPI gets the yellow label |
| **Control bar** | Filters: one compact bar per page that stays in reach while scrolling |
| **Front and back of store** | Blue signs for Amazon.in pages, navy signs for everything else |

Nothing else is themed. Charts, tables and method notes stay plain so that the analysis leads.

## 2. Departments

Every department keeps its analytical subject next to
its name, so nobody has to guess what a sign means. The list lives in `src/visualization/departments.py`.

| Aisle | Department | Subject | Zone |
|---|---|---|---|
| 1 | Store Operations | Executive overview | Shop Floor |
| 2 | Sales Floor | Sales performance | Shop Floor |
| 3 | Product Department | Product intelligence | Shop Floor |
| 4 | Service Desk | Orders & cancellations | Shop Floor |
| 5 | Customer Insights | Wholesale customers | Back of Store |
| 6 | Back Office | Finance & operations | Back of Store |
| 7 | Quality Control | Data quality & methodology | Back of Store |

Two names are used inside pages: **Analytics Lab** for the fixed statistical and model results, and
**Future Outlook** for forecasting. The geography section is called **Ship-to locations**, because the
data holds delivery addresses, not stores.

## 3. Tokens

Colours are defined once, in `src/visualization/theme.py`, and reach the stylesheet
(`assets/style.css`) as CSS variables. Contrast ratios are WCAG 2.

| Token | Hex | Use | Contrast |
|---|---|---|---|
| Cloud Blue | `#398CCB` | Signboards, shelf edges, chart series 1 | 3.6 with white: large text and marks only |
| Cloud Blue, ink | `#1F6FA8` | Links, selected controls, small blue text | 5.4 on white |
| Sky White | `#E8F3FA` | Secondary surfaces, table headers | navy on it 10.9 |
| Soft Sky | `#DEEEF9` | Sidebar background. Text on it is navy (subtitle, tagline), slate `#40586B` (description, 6.3) or board blue (link, 7.0), never white or yellow | navy on it 10.3 |
| Page | `#F4F9FC` | Page background (a lighter Sky White) | navy on it 11.6 |
| Store Yellow | `#F5C84C` | Aisle numbers, current location, lead KPI. Never text on white | navy on it 7.7 |
| Deep Navy | `#253746` | Text, back-of-store signs | 12.3 on white |
| Ink 2 | `#536574` | Captions, axis labels | 6.0 on white |

**Store directory.** The Shop Floor board is blue (`#14527E`, slats `#1F6FA8`); the Back of Store board is slate
(`#152330`, slats `#40586B`) behind a strip of yellow floor tape. Hover darkens the slat, so white text only gains
contrast. All text on both boards is at least 4.5:1, which `tests/test_design.py` checks. The seven pictograms were
drawn for this project and live in `src/visualization/store_directory.py`.

**Charts.** One series is always Cloud Blue. Several series use a fixed order that follows the entity,
never its rank: `#398CCB #E2703A #12A87F #D99A00 #D9659A #2F8A3B #6F5BC9 #D1495B`. The order was checked
with a palette validator: worst neighbouring pair ΔE 10.0 under simulated colour-vision deficiency
(target 8) and 21.1 in normal vision (floor 15). The first three also pass for scatter plots, where any
two colours can meet. Order outcomes have their own reserved status colours and always carry a label.

**Typography.** Two families, no downloads:

| Role | Family | Size / weight |
|---|---|---|
| Signboard title | Bahnschrift (Windows), DIN Alternate (macOS), else Source Sans | 1.95rem / 700 |
| Section heading | same | 1.35rem / 650 |
| Card and chart title | same | 1rem (15 px) / 600 |
| KPI value | same | 1.75rem, lead 2.3rem / 650 |
| Body, tables, labels, chart text | Source Sans (bundled with Streamlit) | 15 px base; captions .85rem; chart ticks 11 px |

**Spacing and shape.** 4 px grid; 16 px between cards, 32 px before a section. Radius 12 px for cards,
8 px for controls, 6 px for tags. Borders are 1 px `#D3E0E9`; shadows are reserved for the control bar
while it floats.

## 4. Components

All in `src/visualization/components.py` unless noted.

| Component | Purpose |
|---|---|
| `directory.store_directory(pages, current)` | The sidebar signboards: one per zone, one slat per department |
| `page_header(dept, text, jump)` | Aisle sign, subject, one-line description, optional section links |
| `amazon_ui.amazon_context` / `filters.*_controls` | Control bar. Each button shows its current value and opens the filter |
| `filter_chips` | Active filters and how many rows they keep |
| `kpi_cards(items, lead=…)` | Shelf labels built on `st.metric` |
| `section(title, caption, anchor)` | Section heading with a yellow marker and a link target |
| `card(name)` + `card_title(title, note)` | White surface with a consistent heading |
| `insight_list` | Briefing panel: finding, evidence, method on demand |
| `method_card` | Hypothesis test: question and hypotheses left, statistics and decision right |
| `checklist` | Pass / known-issue rows on the Quality Control page |
| `fixed_results_badge`, `note`, `empty_state` | Lab results label, callouts, and an empty state with a reset button |

## 5. Layout

- **Sidebar:** brand, store directory, data credit. It fits without scrolling in windows at least 760 px high.
  Below about 260 px of sidebar width the pictograms make room for the names, and the logo shrinks so that the
  collapse button stays reachable.
- **Page:** sign → control bar → KPIs → main chart → detail → evidence → data notes.
- **Control bar:** sticks to the top on screens at least 700 px high, and wraps on narrow ones.
- **Narrow screens:** below 1180 px KPI cards form full rows and their labels wrap; below 1000 px paired cards
  stack. Tabs wrap. The sidebar starts closed on screens under 768 px (Streamlit's own rule).

## 6. Rules that protect the analysis

1. Presentation code lives in `app.py`, `app_pages/`, `assets/`, `.streamlit/config.toml` and
   `src/visualization/`. Metrics, tests, models and data live elsewhere and do not import it.
2. A department name never replaces the subject. The sign says *Service Desk*, and the line beside it says
   *Orders & cancellations*.
3. Definitions, caveats and "not affected by filters" labels stay next to the number they qualify.
