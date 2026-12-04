"""Small HTML/SVG kit that lays out a report page in the style of my Power BI theme.

The pages are rebuilt from the synthetic data so the repository can show what the
real report looks like without publishing any employer data. Rendering to PNG uses
Playwright (headless Chromium); the HTML on its own also opens in any browser.
"""

from html import escape

# theme colours
DARK, TEAL, MINT, PALE = "#0E4F4A", "#11786C", "#2FBFAA", "#62E3CF"
AMBER, LIGHT_AMBER, RED, DARK_RED = "#F97316", "#FDBA74", "#DC2626", "#991B1B"
NAVY, GREY = "#1E3A5F", "#9AA5B1"
INK, MUTED, LINE = "#253746", "#6B7280", "#E5E7EB"
PANEL = "#0B3F3C"

CSS = """
* { box-sizing: border-box; margin: 0; }
body { font-family: "Segoe UI", Arial, sans-serif; color: %(ink)s; background: #E9EBEA; }
.page { display: grid; grid-template-columns: 190px 1fr; width: 1600px; height: 900px; overflow: hidden; }
.side { background: %(panel)s; color: #fff; display: flex; flex-direction: column; }
.brand { background: #fff; height: 96px; display: flex; align-items: center; gap: 10px; padding: 0 14px;
  border-bottom: 3px solid %(teal)s; }
.brand .txt { color: %(dark)s; font-family: Bahnschrift, "Segoe UI", sans-serif; font-weight: 600;
  font-size: 14px; line-height: 1.1; letter-spacing: .6px; }
.brand .txt small { display: block; font-weight: 400; font-size: 10px; color: %(muted)s; letter-spacing: 0;
  margin-top: 3px; }
.slicers { padding: 14px 12px; display: flex; flex-direction: column; gap: 12px; flex: 1; }
.slicer { border: 1px solid rgba(255,255,255,.22); border-radius: 14px; padding: 10px 12px 8px; position: relative; }
.slicer b { display: block; color: #5EE0CB; font-weight: 500; font-size: 15px; margin-bottom: 4px; }
.slicer div { font-size: 15px; padding: 2px 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.slicer div::before { content: ""; display: inline-block; width: 13px; height: 13px; border: 1.5px solid #fff;
  margin-right: 9px; vertical-align: -1px; }
.slicer div.on::before { background: #5EE0CB; border-color: #5EE0CB; }
.slicer div.radio::before { border-radius: 50%%; }
.slicer div.radio.on::before { background: #0B3F3C; box-shadow: inset 0 0 0 3px #0B3F3C, inset 0 0 0 7px #fff; border-color: #fff; }
.slicer.scroll::after { content: ""; position: absolute; right: 7px; top: 34px; width: 5px; height: 38px;
  background: rgba(255,255,255,.45); border-radius: 3px; }
.side .note { margin: 0 0 0; padding: 12px 12px 16px; font-size: 12.5px; line-height: 1.35;
  border-top: 1px solid rgba(255,255,255,.18); }
.main { padding: 8px 10px 8px; display: flex; flex-direction: column; min-width: 0; }
.head { background: #F7F7F5; border: 1px solid #DADDDC; border-radius: 2px; padding: 4px 12px 0; }
.head .row { display: flex; justify-content: space-between; align-items: flex-start; }
h1 { font-family: Bahnschrift, "Segoe UI", sans-serif; font-size: 25px; font-weight: 600; color: #3F4D4D; }
.sub { font-size: 11px; color: %(muted)s; margin-top: -3px; }
.asof { font-family: Bahnschrift, "Segoe UI", sans-serif; font-size: 18px; color: #555; letter-spacing: .6px;
  padding-top: 6px; }
.tabs { display: flex; gap: 12px; justify-content: center; padding: 6px 0 7px; }
.tabs span { font-size: 14px; padding: 3px 0; width: 94px; text-align: center; border-radius: 16px;
  border: 1px solid #C9CFCD; color: #4B5563; background: #fff; }
.tabs span.on { background: #4FA797; border-color: #4FA797; color: #fff; }
.kpis { display: grid; grid-template-columns: repeat(%(nkpi)s, 1fr); gap: 12px; margin: 8px 0 8px; }
.kpi { background: #fff; border-radius: 16px; padding: 8px 18px 8px 22px; border: 1px solid #CDD3D1;
  box-shadow: -4px 3px 0 var(--c); min-height: 92px; display: flex; flex-direction: column; justify-content: center; }
.kpi .v { font-size: 33px; font-weight: 500; color: #1F3B4D; line-height: 1.1; }
.kpi .l { font-size: 13px; font-weight: 700; color: #111; }
.kpi .n { font-size: 13px; color: #555; }
.kpi.top .l { font-family: Bahnschrift, "Segoe UI", sans-serif; font-weight: 400; font-size: 16px; color: #444;
  letter-spacing: .4px; text-transform: uppercase; order: -1; margin-bottom: 4px; }
.body { flex: 1; display: grid; gap: 6px; min-height: 0; }
.card { background: #fff; padding: 8px 12px; overflow: hidden; position: relative; min-height: 0; }
.card h2 { font-family: Bahnschrift, "Segoe UI", sans-serif; font-weight: 400; font-size: 19px; color: #4A4F55;
  letter-spacing: .5px; text-transform: uppercase; }
.card .hint { font-size: 12px; color: %(muted)s; margin-top: 1px; }
.chips { position: absolute; right: 14px; top: 8px; display: flex; gap: 8px; }
.chips span { background: %(dark)s; color: #fff; font-size: 13px; padding: 4px 12px; border-radius: 14px;
  border: 1px solid #fff; box-shadow: 0 0 0 1px %(dark)s; }
.legend { font-size: 12.5px; color: #333; margin: 6px 0 2px; }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 50%%; margin: 0 4px 0 8px; vertical-align: -1px; }
.legend i:first-child { margin-left: 0; }
table { border-collapse: collapse; width: 100%%; font-size: 13px; }
th { color: %(teal)s; font-weight: 500; text-align: left; padding: 6px 8px; border-bottom: 1px solid %(line)s; }
th.num, td.num { text-align: right; }
td { padding: 5px 8px; border-bottom: 1px solid #F1F3F2; color: #2E5E6E; }
table.dark th { background: %(dark)s; color: #fff; font-weight: 600; text-align: center; }
table.dark td { color: #222; }
tr.total td { font-weight: 700; border-top: 2px solid #333; color: #111; }
"""


def page(title, subtitle, tabs, active, slicers, side_note, kpis, body, columns, rows, areas="",
         asof="Data as of 22/10/2026", kpi_style="", height=900, topbar=None):
    """slicers: [(name, [values], selected)]; kpis: [(label, value, note, colour)];
    body: list of card HTML placed on a CSS grid with the given column and row templates.
    topbar: (right-hand caption, [(dropdown name, value)]) gives the navy header layout with no side panel."""
    css = CSS % {"ink": INK, "muted": MUTED, "line": LINE, "panel": PANEL, "teal": TEAL, "dark": DARK,
                 "nkpi": len(kpis)}
    css += f".page {{ height: {height}px; }}"
    tab_html = "".join(f'<span class="{"on" if t == active else ""}">{escape(t)}</span>' for t in tabs)
    kpi_html = "".join(
        f'<div class="kpi {kpi_style}" style="--c:{c}"><div class="v">{escape(v)}</div>'
        f'<div class="l">{escape(l)}</div><div class="n">{escape(n)}</div></div>'
        for l, v, n, c in kpis)
    grid = (f'<div class="body" style="grid-template-columns:{columns}; grid-template-rows:{rows}; '
            f'grid-template-areas:{areas or "none"}">{"".join(body)}</div>')
    if topbar:
        caption, drops = topbar
        dd = "".join(f'<div class="dd"><b>{escape(n)}</b><span>{escape(v)}<i></i></span></div>' for n, v in drops)
        return f"""<!doctype html><html><head><meta charset="utf-8"><style>{css}{TOPBAR_CSS}</style></head><body>
<div class="page top"><div class="bar"><div class="mark">{MARK_WHITE}<div>ACADEMIC<br>ANALYTICS</div></div>
<h1>{escape(title)}</h1>{dd}<div class="right"><div class="asof">{escape(asof)}</div><b>{escape(caption)}</b></div></div>
<div class="tabs strip">{tab_html}</div><main class="main">
<div class="kpis">{kpi_html}</div>{grid}</main></div></body></html>"""
    slicer_html = ""
    for name, values, *sel in slicers:
        selected = sel[0] if sel else ()
        radio = name in ("Year",)
        cls = "slicer scroll" if len(values) > 6 else "slicer"
        shown = values if len(values) <= 6 else values[:4]
        items = "".join(f'<div class="{"on" if v in selected else ""}{" radio" if radio else ""}">{escape(v)}</div>'
                        for v in shown)
        slicer_html += f'<div class="{cls}"><b>{escape(name)}</b>{items}</div>'
    note = f'<div class="note">{escape(side_note)}</div>' if side_note else ""
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head><body>
<div class="page"><aside class="side">
<div class="brand">{MARK}<div class="txt">ACADEMIC<br>ANALYTICS<small>Synthetic demo data</small></div></div>
<div class="slicers">{slicer_html}</div>{note}</aside>
<main class="main"><div class="head"><div class="row"><div><h1>{escape(title)}</h1><div class="sub">{escape(subtitle)}</div></div>
<div class="asof">{escape(asof)}</div></div><div class="tabs">{tab_html}</div></div>
<div class="kpis">{kpi_html}</div>{grid}
</main></div></body></html>"""


TOPBAR_CSS = """
.page.top { display: flex; flex-direction: column; grid-template-columns: none; }
.bar { background: #1B2A44; color: #fff; display: flex; align-items: center; gap: 34px; padding: 10px 22px; height: 86px; }
.bar .mark { display: flex; align-items: center; gap: 8px; font-family: Bahnschrift, sans-serif; font-size: 12px;
  line-height: 1.1; letter-spacing: .6px; }
.bar h1 { color: #fff; font-size: 26px; min-width: 230px; }
.bar .dd b { display: block; font-weight: 500; font-size: 15px; margin-bottom: 4px; }
.bar .dd span { display: flex; justify-content: space-between; width: 150px; border: 1px solid #5EE0CB;
  background: #0E4F4A; padding: 3px 8px; font-size: 14px; }
.bar .dd i { width: 8px; height: 8px; border-right: 2px solid #fff; border-bottom: 2px solid #fff;
  transform: rotate(45deg); margin-top: 3px; }
.bar .right { margin-left: auto; text-align: right; }
.bar .right .asof { color: #fff; padding: 0; font-size: 19px; }
.bar .right b { font-size: 12px; }
.tabs.strip { background: #F7F7F5; border-bottom: 1px solid #DADDDC; padding: 5px 0; }
.page.top .main { flex: 1; }
.page.top .kpis { margin-top: 8px; }
"""

# a plain generic mark (stacked bars in a circle), not anyone's logo
MARK = (f'<svg width="40" height="40" viewBox="0 0 40 40"><circle cx="20" cy="20" r="18" fill="none" '
        f'stroke="{DARK}" stroke-width="2.5"/><rect x="11" y="21" width="4" height="9" fill="{TEAL}"/>'
        f'<rect x="18" y="14" width="4" height="16" fill="{DARK}"/><rect x="25" y="17" width="4" height="13" '
        f'fill="{MINT}"/></svg>')


MARK_WHITE = MARK.replace(DARK, "#FFFFFF")


def card(title, inner, hint="", area="", chips=()):
    h = f'<div class="hint">{escape(hint)}</div>' if hint else ""
    c = ('<div class="chips">' + "".join(f"<span>{escape(x)}</span>" for x in chips) + "</div>") if chips else ""
    style = f' style="grid-area:{area}"' if area else ""
    return f'<div class="card"{style}><h2>{escape(title)}</h2>{h}{c}{inner}</div>'


def legend(items, title=""):
    t = f"<b style='font-weight:600;margin-right:4px'>{escape(title)}</b>" if title else ""
    return '<div class="legend">' + t + "".join(f'<i style="background:{c}"></i>{escape(n)}' for n, c in items) + "</div>"


def _t(x, y, s, size=12, anchor="middle", fill="#333", weight=400, extra=""):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" '
            f'font-weight="{weight}" font-family="Segoe UI, Arial" {extra}>{escape(str(s))}</text>')


def svg(width, height, inner):
    return f'<svg width="100%" viewBox="0 0 {width} {height}" preserveAspectRatio="xMidYMid meet">{inner}</svg>'


def columns(rows, width=600, height=260, fmt="{:.0f}", top=24, bottom=26, bar_ratio=0.62, vmax=None,
            label_size=12, inside=False, ref=None):
    """Vertical bars. rows: [(label, value, colour)]."""
    vmax = vmax or max(v for _, v, _ in rows) or 1
    n, plot = len(rows), height - top - bottom
    slot = width / n
    out = []
    if ref is not None:
        y = top + plot - ref[0] / vmax * plot
        out.append(f'<line x1="0" x2="{width}" y1="{y:.1f}" y2="{y:.1f}" stroke="{ref[1]}" stroke-width="2.5" '
                   f'stroke-dasharray="7 5"/>')
    for i, (label, v, colour) in enumerate(rows):
        bw = slot * bar_ratio
        x = i * slot + (slot - bw) / 2
        h = max(0, v / vmax * plot)
        y = top + plot - h
        out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{h:.1f}" fill="{colour}"/>')
        if inside and h > 22:
            out.append(_t(x + bw / 2, y + 17, fmt.format(v), label_size, fill="#fff"))
        else:
            out.append(_t(x + bw / 2, y - 6, fmt.format(v), label_size))
        out.append(_t(x + bw / 2, height - 8, label, 12.5))
    if ref is not None:
        out.insert(len(out), "")
    return svg(width, height, "".join(out))


def clustered(groups, series, width=760, height=170, fmt="{:.2%}", top=26, bottom=22):
    """groups: [(label, [v per series])]; series: [(name, colour)]."""
    vmax = max(max(vs) for _, vs in groups) or 1
    plot = height - top - bottom
    slot = width / len(groups)
    bw = slot * 0.78 / len(series)
    out = []
    for gi, (label, vs) in enumerate(groups):
        x0 = gi * slot + slot * 0.11
        for si, v in enumerate(vs):
            h = v / vmax * plot
            x, y = x0 + si * bw, top + plot - h
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw - 1:.1f}" height="{h:.1f}" fill="{series[si][1]}"/>')
            out.append(_t(x + bw / 2, y - 5, fmt.format(v), 11))
        out.append(_t(gi * slot + slot / 2, height - 5, label, 12.5))
    return svg(width, height, "".join(out))


def hbars(rows, width=600, bar_h=26, gap=12, label_w=70, fmt="{:.0f}", vmax=None, label_size=13, top=4):
    """Horizontal bars. rows: [(label, value, colour)]."""
    vmax = vmax or max(v for _, v, _ in rows) or 1
    plot = width - label_w - 70
    out = []
    for i, (label, v, colour) in enumerate(rows):
        y = top + i * (bar_h + gap)
        w = max(1, v / vmax * plot)
        out.append(_t(label_w - 10, y + bar_h / 2 + 4.5, label, label_size, "end"))
        out.append(f'<rect x="{label_w}" y="{y}" width="{w:.1f}" height="{bar_h}" fill="{colour}"/>')
        out.append(_t(label_w + w + 7, y + bar_h / 2 + 4.5, fmt.format(v), label_size, "start"))
    return svg(width, top + len(rows) * (bar_h + gap), "".join(out))


def lines(series, labels, width=760, height=230, fmt="{:.2%}", vmin=0.0, vmax=1.0, top=18, bottom=40,
          left=40, right=150, label_every=1, end_labels=True, gridlines=(), grid_fmt="{:.0%}"):
    """series: [(name, [values], colour, dashed, label position: 'alt' / 'above' / 'below' / None)]."""
    plot_h, plot_w = height - top - bottom, width - left - right
    step = plot_w / max(1, len(labels) - 1)

    def xy(i, v):
        return left + i * step, top + plot_h - (v - vmin) / (vmax - vmin) * plot_h

    out, ends = [], []
    for g in gridlines:
        y = xy(0, g)[1]
        out.append(f'<line x1="{left}" x2="{width - right + 10}" y1="{y:.1f}" y2="{y:.1f}" stroke="#E2E5E4"/>')
        out.append(_t(left - 8, y + 4, grid_fmt.format(g), 12, "end", MUTED))
    for name, vals, colour, dashed, *pos in series:
        pos = pos[0] if pos else "alt"
        pts = [(i, v) for i, v in enumerate(vals) if v is not None]
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in (xy(i, v) for i, v in pts))
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        out.append(f'<polyline points="{path}" fill="none" stroke="{colour}" stroke-width="2.5"{dash}/>')
        for k, (i, v) in enumerate(pts):
            x, y = xy(i, v)
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#fff" stroke="{colour}" stroke-width="2.5"/>')
            if pos and k % label_every == 0:
                below = pos == "below" or (pos == "alt" and k % 2)
                out.append(_t(x, y + (19 if below else -10), fmt.format(v), 12))
        ends.append((xy(*pts[-1]), name, colour))
    last_y = -99
    for (x, y), name, colour in sorted(ends, key=lambda e: e[0][1]) if end_labels else []:
        ly = max(y, last_y + 16)
        last_y = ly
        out.append(f'<line x1="{x + 8:.1f}" x2="{x + 24:.1f}" y1="{y:.1f}" y2="{ly:.1f}" stroke="{GREY}"/>')
        out.append(_t(x + 28, ly + 4, name, 12.5, "start", colour))
    for i, lab in enumerate(labels):
        x = left + i * step
        a, b = lab.split() if " " in lab else (lab, "")
        out.append(_t(x, height - bottom + 24, a, 12.5))
        out.append(_t(x, height - bottom + 39, b, 12.5))
    return svg(width, height, "".join(out))


def table(headers, rows, numeric=(), cell_colour=None, dark=False, total=None):
    """cell_colour(col, value) -> background colour or None."""
    th = "".join(f'<th class="{"num" if i in numeric else ""}">{escape(h)}</th>' for i, h in enumerate(headers))
    body = ""
    for r in rows:
        tds = ""
        for i, v in enumerate(r):
            bg = cell_colour(i, v) if cell_colour else None
            style = f' style="background:{bg};color:{"#fff" if bg in (RED, AMBER, TEAL, DARK, DARK_RED, NAVY) else "#222"}"' if bg else ""
            txt = f"{v:.2%}" if isinstance(v, float) else str(v)
            tds += f'<td class="{"num" if i in numeric else ""}"{style}>{escape(txt)}</td>'
        body += f"<tr>{tds}</tr>"
    if total:
        body += '<tr class="total">' + "".join(
            f'<td class="{"num" if i in numeric else ""}">{escape(str(v))}</td>' for i, v in enumerate(total)) + "</tr>"
    cls = ' class="dark"' if dark else ""
    return f"<table{cls}><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"


def blend(colour, t):
    """Mix a colour with white: t = 0 white, 1 the full colour (for heat cells)."""
    t = max(0.0, min(1.0, t))
    r, g, b = (int(colour[k:k + 2], 16) for k in (1, 3, 5))
    return "#%02X%02X%02X" % tuple(round(255 + (c - 255) * t) for c in (r, g, b))


def stacked_h(rows, series, width=640, bar_h=34, gap=12, label_w=50, top=4, fmt="{:.0f}", total=True):
    """Horizontal stacked bars on one scale. rows: [(label, [value per series])]."""
    vmax = max(sum(vs) for _, vs in rows) or 1
    plot = width - label_w - 50
    out = []
    for i, (label, vs) in enumerate(rows):
        y, x = top + i * (bar_h + gap), label_w
        out.append(_t(label_w - 8, y + bar_h / 2 + 4.5, label, 13, "end"))
        for v, (_, colour) in zip(vs, series):
            w = v / vmax * plot
            out.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{bar_h}" fill="{colour}"/>')
            if w > 28:
                out.append(_t(x + w / 2, y + bar_h / 2 + 4.5, fmt.format(v), 12.5, fill="#fff"))
            x += w
        if total:
            out.append(_t(x + 8, y + bar_h / 2 + 4.5, fmt.format(sum(vs)), 13, "start", weight=700))
    return svg(width, top + len(rows) * (bar_h + gap), "".join(out))


def stacked_100(rows, series, width=1100, bar_h=21, gap=5, label_w=150, top=2):
    """100% stacked horizontal bars with the share written in each segment."""
    plot = width - label_w - 10
    out = []
    for i, (label, vs) in enumerate(rows):
        y, x, tot = top + i * (bar_h + gap), label_w, sum(vs) or 1
        out.append(_t(label_w - 8, y + bar_h / 2 + 4.5, label, 12.5, "end"))
        for v, (_, colour) in zip(vs, series):
            w = v / tot * plot
            if w <= 0:
                continue
            out.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{bar_h}" fill="{colour}"/>')
            if w > 44:
                dark_text = colour in (LIGHT_AMBER, PALE)
                out.append(_t(x + w / 2, y + bar_h / 2 + 4.5, f"{v / tot:.2%}", 12,
                              fill="#7A4A12" if dark_text else "#fff"))
            x += w
    return svg(width, top + len(rows) * (bar_h + gap), "".join(out))


def stacked_cols(groups, series, width=700, height=260, top=26, bottom=40, fmt="{:.0f}", inner_fmt=None,
                 two_line_labels=False, bar_ratio=0.66, gridlines=(), grid_fmt="{:.0f}"):
    """Vertical stacked columns with the total on top. groups: [(label, [value per series])]."""
    vmax = max(sum(vs) for _, vs in groups) or 1
    plot = height - top - bottom
    slot = width / len(groups)
    bw = slot * bar_ratio
    out = []
    for g in gridlines:
        y = top + plot - g / vmax * plot
        out.append(f'<line x1="0" x2="{width}" y1="{y:.1f}" y2="{y:.1f}" stroke="#DDD" stroke-dasharray="2 3"/>')
        out.append(_t(2, y - 3, grid_fmt.format(g), 11, "start", MUTED))
    for gi, (label, vs) in enumerate(groups):
        x = gi * slot + (slot - bw) / 2
        y = top + plot
        for v, (_, colour) in zip(vs, series):
            h = v / vmax * plot
            y -= h
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{h:.1f}" fill="{colour}"/>')
            if inner_fmt and h > 20:
                out.append(_t(x + bw / 2, y + h / 2 + 4.5, inner_fmt.format(v), 12, fill="#fff"))
        out.append(_t(x + bw / 2, y - 6, fmt.format(sum(vs)), 12.5, weight=600))
        if two_line_labels and " " in label:
            a, b = label.split(" ", 1)
            out.append(_t(x + bw / 2, height - bottom + 18, a, 12.5))
            out.append(_t(x + bw / 2, height - bottom + 33, b, 12.5))
        else:
            out.append(_t(x + bw / 2, height - bottom + 20, label, 12.5))
    return svg(width, height, "".join(out))


def donut(parts, size=240, centre="", centre_label="", hole=0.6, outside=True, width=None, fmt="{:.2%}",
          with_count=False):
    """parts: [(name, value, colour)]; shares are written outside the ring with a leader line."""
    import math
    width = width or size
    total = sum(v for _, v, _ in parts) or 1
    cx, cy, r = width / 2, size / 2, size / 2 - 40
    out, a0 = [], -math.pi / 2
    for name, v, colour in parts:
        a1 = a0 + v / total * 2 * math.pi
        large = 1 if a1 - a0 > math.pi else 0
        ri = r * hole
        x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
        x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
        xi1, yi1 = cx + ri * math.cos(a1), cy + ri * math.sin(a1)
        xi0, yi0 = cx + ri * math.cos(a0), cy + ri * math.sin(a0)
        if v > 0:
            out.append(f'<path d="M{x0:.1f},{y0:.1f} A{r},{r} 0 {large} 1 {x1:.1f},{y1:.1f} L{xi1:.1f},{yi1:.1f} '
                       f'A{ri},{ri} 0 {large} 0 {xi0:.1f},{yi0:.1f} Z" fill="{colour}" stroke="#fff" '
                       f'stroke-width="1.5"/>')
        if outside and v > 0:
            am = (a0 + a1) / 2
            ex, ey = cx + (r + 4) * math.cos(am), cy + (r + 4) * math.sin(am)
            lx, ly = cx + (r + 18) * math.cos(am), cy + (r + 18) * math.sin(am)
            right = math.cos(am) >= 0
            tx = lx + (16 if right else -16)
            out.append(f'<polyline points="{ex:.1f},{ey:.1f} {lx:.1f},{ly:.1f} {tx:.1f},{ly:.1f}" fill="none" '
                       f'stroke="{GREY}"/>')
            txt = f"{v:,} ({v / total:.2%})" if with_count else fmt.format(v / total)
            out.append(_t(tx + (4 if right else -4), ly + 4, txt, 12.5,
                          "start" if right else "end"))
        a0 = a1
    if centre:
        out.append(_t(cx, cy + (12 if not centre_label else 6), centre, 36, fill=INK))
    if centre_label:
        out.append(_t(cx, cy + 26, centre_label, 12.5))
    return svg(width, size, "".join(out))


def funnel(rows, width=640, bar_h=44, gap=10, label_w=170, colour=TEAL, top=4):
    """Centred funnel bars. rows: [(label, value)]."""
    vmax = rows[0][1] or 1
    plot = width - label_w - 70
    out = []
    for i, (label, v) in enumerate(rows):
        y = top + i * (bar_h + gap)
        w = v / vmax * plot
        x = label_w + (plot - w) / 2
        out.append(_t(0, y + bar_h / 2 + 5, label, 14, "start"))
        out.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{bar_h}" fill="{colour}"/>')
        out.append(_t(x + w + 8, y + bar_h / 2 + 5, f"{v:,}", 14, "start"))
    return svg(width, top + len(rows) * (bar_h + gap), "".join(out))


def vlabels(rows, width=900, height=250, fmt="{:.2f}", top=20, bottom=70, vmin=0, vmax=None, ref=None):
    """Columns with rotated category labels (many categories). rows: [(label, value, colour)]."""
    vmax = vmax or max(v for _, v, _ in rows)
    plot = height - top - bottom
    slot = width / len(rows)
    bw = slot * 0.78
    out = []
    for i, (label, v, colour) in enumerate(rows):
        x = i * slot + (slot - bw) / 2
        h = (v - vmin) / (vmax - vmin) * plot
        y = top + plot - h
        out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{h:.1f}" fill="{colour}"/>')
        if i % 2 == 0 or len(rows) <= 14:
            out.append(_t(x + bw / 2, y - 5, fmt.format(v), 11.5))
        lx, ly = x + bw / 2 + 4, height - bottom + 8
        out.append(_t(lx, ly, label, 12, "end", extra=f'transform="rotate(-90 {lx:.1f} {ly:.1f})"'))
    if ref is not None:
        y = top + plot - (ref - vmin) / (vmax - vmin) * plot
        out.append(f'<line x1="0" x2="{width}" y1="{y:.1f}" y2="{y:.1f}" stroke="#7C8794" stroke-width="2" '
                   f'stroke-dasharray="3 3"/>')
    return svg(width, height, "".join(out))


def ref_hbars(rows, ref, width=600, bar_h=36, gap=14, label_w=110, fmt="{:.2f}", vmin=0, vmax=None, top=6,
              label_size=13.5):
    """Horizontal bars with a dashed vertical reference line (e.g. the overall average)."""
    vmax = vmax or max(v for _, v, _ in rows)
    plot = width - label_w - 70
    out = []
    for i, (label, v, colour) in enumerate(rows):
        y = top + i * (bar_h + gap)
        w = (v - vmin) / (vmax - vmin) * plot
        out.append(_t(label_w - 10, y + bar_h / 2 + 5, label, label_size, "end"))
        out.append(f'<rect x="{label_w}" y="{y}" width="{w:.1f}" height="{bar_h}" fill="{colour}"/>')
        out.append(_t(label_w + w + 8, y + bar_h / 2 + 5, fmt.format(v), label_size, "start"))
    x = label_w + (ref - vmin) / (vmax - vmin) * plot
    h = top + len(rows) * (bar_h + gap)
    out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="0" y2="{h}" stroke="#7C8794" stroke-width="2" '
               f'stroke-dasharray="3 3"/>')
    return svg(width, h, "".join(out))


def save_png(html, html_path, png_path):
    from playwright.sync_api import sync_playwright
    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text(html, encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1600, "height": 900}, device_scale_factor=1.25)
        pg.goto(html_path.resolve().as_uri())
        pg.screenshot(path=str(png_path), full_page=True)
        b.close()
