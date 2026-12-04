"""Rebuild the report pages from the demo warehouse and save them as PNG screenshots.

Like the Power BI report, the pages read only the vw_ views: the warehouse is built
from sample-data/ (LMS tables plus the inbox exports) and read through
warehouse.read_model(). The layout, colours and visuals follow my Power BI report,
and every number comes from the generated data, so nothing real is shown.

Usage:  python src/render_pages.py      (needs: pip install playwright && playwright install chromium)
"""

import sys
from collections import Counter, defaultdict
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import metrics as m  # noqa: E402
import pbi_page as ui  # noqa: E402
import warehouse  # noqa: E402

TABS = ["Definition", "Enrolment", "Grade", "Survey", "Attendance", "Risk", "Engagement", "Assessment", "EFTSL"]
OUT = Path(__file__).resolve().parent.parent / "output" / "rendered_pages"
GRADE_COLOURS = {"HD": ui.DARK, "D": ui.TEAL, "CR": ui.MINT, "P": ui.PALE, "F": ui.RED, "AF": ui.DARK_RED,
                 "WW": ui.AMBER}
AGE_GROUPS = ["<20", "20-24", "25-29", "30-34", "35-39", "40+"]


class Model:
    """The views as Power BI would see them, plus a few lookups the pages share."""

    def __init__(self, t):
        self.t = t
        self.students = {s["StudentId"]: s for s in t["students"]}
        self.terms = sorted({e["Term"] for e in t["enrolments"]}, key=m.term_key)
        self.current = warehouse.CURRENT_TERM
        self.previous = self.terms[self.terms.index(self.current) - 1]
        self.courses = sorted({s["Course"] for s in t["students"]})
        for e in t["enrolments"]:
            s = self.students[e["StudentId"]]
            e["Course"] = s["Course"]
            e["Result"] = m.result_grade(e["Mark"], e["Grade"])
            e["AgeGroup"] = m.age_group(m.age_at(s["BirthDate"], m.term_start(s["CohortTerm"])))
            e["Cohort"] = s["CohortTerm"]

    def enrolments(self, term=None):
        return [e for e in self.t["enrolments"] if term is None or e["Term"] == term]

    def subjects(self):
        return sorted({e["SubjectCode"] for e in self.t["enrolments"]})

    def nationalities(self):
        return [n for n, _ in Counter(s["Nationality"] for s in self.t["students"]).most_common()]


def label(term):
    """'T2 2026' -> '2026 T2', the way the report's axis shows it."""
    tri, year = term.split()
    return f"{year} {tri}"


def page(md, title, subtitle, active, note, kpis, body, columns, rows, areas="", slicers=None, kpi_style="",
         height=900, topbar=None):
    slicers = slicers or [("Course", md.courses)]
    return ui.page(title, subtitle, TABS, active, slicers, note, kpis, body, columns, rows, areas,
                   kpi_style=kpi_style, height=height, topbar=topbar)


def band(v, red, amber):
    """Red below the first cut-off, amber below the second, teal above."""
    return ui.RED if v < red else ui.AMBER if v < amber else ui.TEAL


def subject_label(term, subj):
    tri, year = term.split()
    return f"{tri}-{year}-{subj}"


def avg(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


# ------------------------------------------------ 1. definitions (own layout, no slicers)

DEF_CSS = """
.dpage { width: 1600px; background: #fff; padding: 18px 24px 24px; font-family: "Segoe UI", Arial, sans-serif; }
.dtop { display: flex; align-items: center; gap: 18px; }
.dtop h1 { font-family: Bahnschrift, "Segoe UI", sans-serif; font-size: 34px; color: #0E4F4A; font-weight: 600; }
.dtop .s1 { font-size: 19px; color: #11786C; }
.dtop .s2 { font-size: 12px; color: #8A94A0; }
.dtop .tag { margin-left: auto; border: 1px solid #FBD5B5; color: #F97316; font-weight: 700; padding: 8px 14px;
  font-size: 13px; letter-spacing: .4px; }
.chipsrow { display: flex; gap: 40px; margin: 18px 0 16px; }
.chip { border: 1px solid #DDE1E0; border-radius: 10px; padding: 6px 16px 6px 12px; display: flex; gap: 10px;
  align-items: center; min-width: 230px; }
.chip i { width: 22px; height: 22px; border-radius: 50%; }
.chip b { display: block; font-size: 15px; } .chip span { font-size: 14px; color: #333; }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 16px 40px; align-items: start; }
.box { border: 2px solid #0E4F4A; }
.box h3 { background: #0E4F4A; color: #fff; text-align: center; font-size: 15px; padding: 10px; letter-spacing: .4px; }
.box .hdr { display: grid; grid-template-columns: 190px 1fr; background: #11786C; color: #fff; font-weight: 600;
  font-size: 14px; padding: 8px 16px; }
.box .r { display: grid; grid-template-columns: 190px 1fr; padding: 2px 16px; font-size: 13.5px; }
.box .r b { font-weight: 600; } .box .rows { padding: 8px 0 10px; }
.bands { display: grid; grid-template-columns: 1fr 1fr 1fr; text-align: center; font-weight: 700; font-size: 14px; }
.bands div { padding: 6px; border: 1px solid #fff; }
.note2 { font-size: 12px; font-style: italic; color: #333; padding: 6px 10px 8px; }
"""


def definitions_page(md):
    def box(title, head, rows, extra=""):
        r = "".join(f'<div class="r"><b>{escape(a)}</b><span>{escape(b)}</span></div>' for a, b in rows)
        return (f'<div class="box"><h3>{escape(title)}</h3><div class="hdr"><span>{head[0]}</span>'
                f'<span>{head[1]}</span></div><div class="rows">{r}</div>{extra}</div>')

    def bands(cells):
        top = "".join(f'<div style="background:{c};color:#fff">{escape(n)}</div>' for n, _, c in cells)
        bottom = "".join(f'<div style="border:1px solid #DDD">{escape(v)}</div>' for _, v, _ in cells)
        return f'<div class="bands">{top}{bottom}</div>'

    left = [
        box("PAGE 1: ENROLMENT", ("Field", "Rule"), [
            ("Students", "Different students with at least one subject in the trimester"),
            ("New students", "The trimester is the student's commencement period"),
            ("Continuing students", "Started in an earlier trimester"),
            ("Subject enrolments", "Subjects taken; 3 subjects = 3 enrolments"),
            ("Units per student", "Subject enrolments divided by students"),
            ("Study load", "Subjects a student takes in the trimester (1, 2, 3, 4+)"),
            ("Previous term", "The trimester just before the selected one"),
            ("Change", "Students now minus students in the previous term")]),
        box("PAGE 2: GRADE", ("Metric", "Formula"), [
            ("Progression rate", "(HD + D + CR + P) / (HD + D + CR + P + F + WW), AF left out"),
            ("Fail rate", "F / (HD + D + CR + P + F + WW), AF left out"),
            ("AF rate", "AF / all graded results, AF included"),
            ("Withdrawal rate", "WW / same base as progression"),
            ("Subject enrolment", "All graded result rows"),
            ("Grade boundaries", "HD 85+ | D 75-84 | CR 65-74 | P 50-64 | F below 50")]),
        box("PAGE 3: SURVEY", ("Field", "Rule"), [
            ("Score scale", "5-point answer to 0-100: 1 = 0, 2 = 25, 3 = 50, 4 = 75, 5 = 100"),
            ("Sentiment", "4-5 positive, 3 neutral, 1-2 negative"),
            ("Question to category", "Unit Q1-5 | Assessment Q6-13 | Lecturer Q14-21 | Tutor Q22-29"),
            ("Reference line", "80 on every survey chart"),
            ("Data limitation", "Anonymous: no student ID, so no response rate")],
            bands([("Red", "Below 75", ui.RED), ("Amber", "75 to 80", ui.AMBER), ("Green", "80 and above", ui.DARK)])
            + '<div class="note2">The bands apply to the 0-100 score, the same scale as the 80 reference line.</div>'),
        box("PAGE 4: ATTENDANCE", ("KPI", "Formula"), [
            ("Attendance risk", "Students below 70%"),
            ("Highly engaged", "Students at 90% or more, shown as a share"),
            ("Gender gap", "Difference between average attendance of F and M")],
            bands([("Red", "Below 70%", ui.RED), ("Amber", "70% to 80%", ui.AMBER), ("Green", "80% and above", ui.DARK)])),
    ]
    right = [
        box("PAGE 5: RISK", ("Field", "Rule"), [
            ("Attendance flag", "Below 70% = 3 | 70-79% = 2 | 80%+ = 0 | no data = 0"),
            ("Grade flag", "Weakest mark below 50 = 3 | 50-64 = 2 | 65+ = 0 | not graded = 0"),
            ("Login flag", "Over 30 days or never = 3 | 8-30 days = 2 | 7 days or less = 0"),
            ("Risk score", "Attendance + grade + login flags (0 to 9)"),
            ("Risk tier", "7+ = At risk | 3-6 = Medium risk | below 3 = Low risk")]),
        box("PAGE 6: ENGAGEMENT", ("Field", "Rule"), [
            ("Grain", "One row per subject enrolment, not per student"),
            ("Active", "Last access within 7 days"), ("Slipping", "8 to 14 days"), ("At risk", "15 to 30 days"),
            ("Disengaged", "More than 30 days"), ("Never accessed", "No access recorded"),
            ("Unit threshold", "A unit is flagged when fewer than 85% of its students are active")]),
        box("PAGE 7: ASSESSMENT", ("Field", "Rule"), [
            ("Submission rate", "Submitted / due"),
            ("Late (of submitted)", "Submitted after the due date / submitted"),
            ("Graded rate", "Graded or released / submitted; released = marked through the marking workflow"),
            ("Not graded", "Submitted minus graded"),
            ("Set-up gaps", "No cut-off date, zero maximum grade, no due date")]),
        box("PAGE 8: EFTSL", ("Field", "Rule"), [
            ("EFTSL", "Credit points / 48; 48 credit points = 1.0 EFTSL"),
            ("Credit points", "6 per subject; the capstone DAT650 is 12"),
            ("Cohort", "The student's commencement period"),
            ("T+n", "Trimesters since the cohort started; T+0 = first trimester"),
            ("EFTSL per student", "EFTSL / student-trimesters"),
            ("% of T0", "Cohort EFTSL as a share of its first trimester")]),
    ]
    chips = "".join(f'<div class="chip"><i style="background:{c}"></i><div><b>{n}</b><span>{d}</span></div></div>'
                    for n, d, c in [("Red", "High risk", ui.RED), ("Amber", "Moderate risk", ui.AMBER),
                                    ("Teal", "Safe", ui.TEAL), ("Grey", "Neutral / no data", ui.GREY),
                                    ("Dark teal", "Brand colour", ui.DARK)])
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>* {{ box-sizing: border-box; margin: 0; }}
body {{ background: #fff; color: #222; }}{DEF_CSS}</style></head><body><div class="dpage">
<div class="dtop">{ui.MARK.replace('width="40" height="40"', 'width="64" height="64"')}<div><h1>Academic Dashboard</h1>
<div class="s1">Metric Definitions &amp; Colour Legend</div>
<div class="s2">One-page reference, in the same order as the report's tabs. Synthetic demo data.</div></div>
<div class="tag">ONE PAGE REFERENCE</div></div>
<div class="chipsrow">{chips}</div>
<div class="cols"><div style="display:grid;gap:16px">{"".join(left)}</div>
<div style="display:grid;gap:16px">{"".join(right)}</div></div></div></body></html>"""


# ------------------------------------------------ 2. enrolment

COURSE_COLOURS = {"BIT": ui.MINT, "GCA": ui.GREY, "GDA": ui.TEAL, "MBA": ui.NAVY, "MDA": ui.DARK}


def enrolment_page(md):
    cur, prev = md.enrolments(md.current), md.enrolments(md.previous)
    ids, prev_ids = {e["StudentId"] for e in cur}, {e["StudentId"] for e in prev}
    new = {i for i in ids if md.students[i]["CohortTerm"] == md.current}
    n = len(ids)
    kpis = [(f"Students · {label(md.current)}", str(n), f"{n - len(prev_ids):+d} vs {label(md.previous)}", ui.DARK),
            (f"New students · {label(md.current)}", str(len(new)), f"{len(new) / n:.0%} of students", ui.DARK),
            (f"Continuing · {label(md.current)}", str(n - len(new)),
             f"{len(ids & prev_ids)} continued from {label(md.previous)}", ui.DARK),
            (f"Units per student · {label(md.current)}", f"{len(cur) / n:.1f}", f"{len(cur)} subject enrolments",
             ui.DARK)]

    def per_course(rows):
        c = Counter()
        for i in {e["StudentId"] for e in rows}:
            c[md.students[i]["Course"]] += 1
        return c

    cc, pc = per_course(cur), per_course(prev)
    series = [(c, COURSE_COLOURS[c]) for c in md.courses]
    bars = ui.stacked_h([(label(md.previous), [pc[c] for c in md.courses]),
                         (label(md.current), [cc[c] for c in md.courses])], series, width=760, bar_h=42, gap=26,
                        label_w=80, top=20)
    bars = ui.legend(series, "Course") + bars

    new_by = Counter(md.students[i]["Course"] for i in new)
    rows = [[c, pc[c], cc[c], f"{cc[c] / n:.1%}", f"{cc[c] - pc[c]:+d}", new_by[c]] for c in md.courses]

    tbl = ui.table(["Course", "Prev term", "Students", "Share", "Change", "New"], rows, numeric=(),
                   dark=True, total=["Total", len(prev_ids), n, "100.0%", f"{n - len(prev_ids):+d}", len(new)])
    tbl = tbl.replace("<td class=\"\">+", "<td class=\"\" style=\"color:#0E7A4E\">+").replace(
        "<td class=\"\">-", "<td class=\"\" style=\"color:#DC2626\">-")

    units = Counter(e["SubjectCode"] for e in cur).most_common(10)
    unit_bars = ui.hbars([(u, v, ui.TEAL) for u, v in units], width=760, bar_h=22, gap=8, label_w=80)

    load = defaultdict(Counter)
    per_student = Counter(e["StudentId"] for e in cur)
    for sid, k in per_student.items():
        load[f"{min(k, 4)}{'+' if k >= 4 else ''} unit{'s' if k > 1 else ''}"][md.students[sid]["Course"]] += 1
    order = ["1 unit", "2 units", "3 units", "4+ units"]
    load_cols = ui.stacked_cols([(o, [load[o][c] for c in md.courses]) for o in order], series, width=640,
                                height=250, inner_fmt="{:.0f}", top=24, bottom=30, bar_ratio=0.62)
    load_cols = ui.legend(series, "Course") + load_cols

    body = [ui.card(f"Students by trimester and course · {label(md.current)}", bars, area="a"),
            ui.card(f"Course mix · {label(md.current)}", tbl, area="b"),
            ui.card(f"Students by subject · {label(md.current)}", unit_bars, area="c",
                    hint="Top 10 subjects by enrolments"),
            ui.card(f"Study load · {label(md.current)}", load_cols, "Subjects per student in the trimester",
                    area="d")]
    slicers = [("Course", md.courses), ("Year", ["2023", "2024", "2025", "2026"], ("2026",)),
               ("Trimester", ["T1", "T2", "T3"], ("T2",)), ("Student Type", ["Continuing", "New"])]
    return page(md, "Subject Enrolment Overview", "Who is studying each trimester: headcount, course mix, "
                "subject load and new intake", "Enrolment", "", kpis, body, "1.05fr 1fr", "1fr 1.25fr",
                "'a b' 'c d'", slicers, kpi_style="top")


# ------------------------------------------------ 3. grade

def grade_page(md):
    graded = [e for e in md.enrolments() if e["Result"] != "Not graded"]
    r = m.grade_rates(graded)
    c = Counter(e["Result"] for e in graded)
    kpis = [("Progression Rate", f"{r['progression']:.2%}", "HD + D + CR + P", ui.TEAL),
            ("Fail Rate", f"{r['fail']:.2%}", "F", ui.TEAL),
            ("AF Rate", f"{r['af']:.2%}", "AF", ui.RED),
            ("Withdrawal Rate", f"{r['withdrawal']:.2%}", "WW", ui.AMBER),
            ("Subject Enrolment", f"{len(graded):,}", "All graded records", ui.INK)]

    dist = ui.columns([(g, c[g] / len(graded), col) for g, col in GRADE_COLOURS.items()],
                      width=600, height=300, fmt="{:.2%}", bar_ratio=0.72)
    dist = ui.legend([(g, col) for g, col in GRADE_COLOURS.items()]) + dist

    groups = []
    for ag in AGE_GROUPS:
        rows = [e for e in graded if e["AgeGroup"] == ag]
        k = Counter(e["Result"] for e in rows)
        n = len(rows)
        groups.append((ag, [(k["HD"] + k["D"]) / n, (k["CR"] + k["P"]) / n, (k["F"] + k["AF"]) / n]))
    age_series = [("HD+D", ui.DARK), ("CR+P", ui.PALE), ("F+AF", ui.RED)]
    age = ui.legend(age_series) + ui.clustered(groups, age_series, width=760, height=150, fmt="{:.1%}")

    fails = sorted(((cr, m.grade_rates([e for e in graded if e["Course"] == cr])["fail"]) for cr in md.courses),
                   key=lambda x: -x[1])
    fail = ui.hbars([(cr, v, ui.AMBER if i == 0 else ui.TEAL) for i, (cr, v) in enumerate(fails)],
                    width=600, bar_h=34, gap=13, fmt="{:.2%}", label_w=60, top=30)

    cohorts = md.terms
    by_cohort = {co: m.grade_rates([e for e in graded if e["Cohort"] == co]) for co in cohorts}
    trend = ui.lines([("Progression rate", [by_cohort[co]["progression"] for co in cohorts], ui.TEAL, False, "alt"),
                      ("Fail rate", [by_cohort[co]["fail"] for co in cohorts], ui.AMBER, False, "above"),
                      ("AF rate", [by_cohort[co]["af"] for co in cohorts], ui.RED, True, None)],
                     [label(co) for co in cohorts], width=760, height=215, fmt="{:.1%}", vmin=-0.08, vmax=1.0,
                     top=16, bottom=44, left=30, right=120)

    table_rows = []
    for cr in md.courses:
        for subj in sorted({e["SubjectCode"] for e in graded if e["Course"] == cr}):
            rows = [e for e in graded if e["Course"] == cr and e["SubjectCode"] == subj]
            k = Counter(e["Result"] for e in rows)
            n = len(rows)
            table_rows.append([cr, subj, n, k["HD"] / n, k["D"] / n, k["CR"] / n,
                               sum(k[g] for g in m.PASS_GRADES) / n, k["WW"] / n, k["F"] / n])
    tbl = ui.table(["Course", "Subject", "Subject total", "HD rate", "D rate", "CR rate", "Pass rate", "WW rate",
                    "F rate"], table_rows[:6], numeric=(2, 3, 4, 5, 6, 7, 8))

    body = [ui.card("Grade distribution", dist, area="dist"),
            ui.card("Rates by age group", age, area="age"),
            ui.card("Fail rate by course", fail, area="fail", chips=("HD+D", "HD+D+CR+P")),
            ui.card("Rate trend by cohort", trend, area="trend"),
            ui.card("All grade table", tbl, area="tbl", chips=("PROGRESSION RATE",))]
    slicers = [("Course", md.courses), ("Subject", md.subjects()),
               ("Cohort", [label(t) for t in md.terms]), ("Nationality", sorted(md.nationalities()))]
    return page(md, "Academic Performance",
                "Scope: graded subject enrolments of the selected intake cohort (cohort = course start trimester); "
                "excludes subjects not graded yet",
                "Grade", "", kpis, body, "0.82fr 1fr", "repeat(6, 1fr)",
                "'dist age' 'dist age' 'dist trend' 'fail trend' 'fail tbl' 'fail tbl'", slicers)


# ------------------------------------------------ 4. survey

def survey_page(md):
    sv = md.t["survey"]
    score = [m.survey_score(r["Answer"]) for r in sv]
    overall = sum(score) / len(score)

    def q_avg(q):
        return avg(m.survey_score(r["Answer"]) for r in sv if r["QuestionNo"] == q)

    responses = len({r["ResponseId"] for r in sv})
    kpis = [("Overall satisfaction /100", f"{overall:.2f}", f"{responses:,} survey responses", band(overall, 75, 80))]
    for q, name in [(21, "Q21: avg rating lecturer"), (29, "Q29: avg rating tutor"), (5, "Q5: avg rating unit"),
                    (13, "Q13: avg rating assessment")]:
        v = q_avg(q)
        kpis.append((name, f"{v:.2f}", "", ui.TEAL if v >= 80 else ui.AMBER))

    cats = sorted(((c, avg(m.survey_score(r["Answer"]) for r in sv if r["Category"] == c))
                   for c in {r["Category"] for r in sv}), key=lambda x: -x[1])
    cat = ui.ref_hbars([(c, v, ui.TEAL if v >= 80 else ui.AMBER) for c, v in cats], overall, width=440,
                       bar_h=38, gap=16, label_w=110, vmin=0, vmax=max(v for _, v in cats) * 1.02, top=14)

    sent = Counter(m.survey_sentiment(r["Answer"]) for r in sv)
    parts = [("Negative", sent["Negative"], ui.RED), ("Neutral", sent["Neutral"], ui.AMBER),
             ("Positive", sent["Positive"], ui.TEAL)]
    donut = (f'<div style="display:flex;align-items:center">{ui.donut(parts, size=270, width=330)}'
             f'<div>{"".join(f"<div class=legend><i style=background:{c}></i>{n}</div>" for n, _, c in parts)}'
             f'</div></div>')

    subj = sorted(((s, avg(m.survey_score(r["Answer"]) for r in sv if r["SubjectCode"] == s))
                   for s in {r["SubjectCode"] for r in sv}), key=lambda x: x[1])
    rated = ui.vlabels([(s, v, band(v, 75, 80)) for s, v in subj], width=570, height=275, vmin=50, vmax=92,
                       ref=80, top=22, bottom=62)

    terms = md.terms
    by_term = [avg(m.survey_score(r["Answer"]) for r in sv if r["Term"] == t) for t in terms]
    trend = ui.lines([("Score", by_term, ui.TEAL, True, "alt"), ("Ref 80", [80] * len(terms), "#9AA5B1", True, None)],
                     [label(t) for t in terms], width=440, height=270, fmt="{:.1f}", vmin=min(by_term + [80]) - 3,
                     vmax=max(by_term + [80]) + 2, top=20, bottom=44, left=22, right=88)

    qs = sorted(((f"{q}. {txt}", avg(m.survey_score(r["Answer"]) for r in sv if r["QuestionNo"] == q))
                 for q, _, txt in {(r["QuestionNo"], r["Category"], r["Question"]) for r in sv}), key=lambda x: x[1])
    qbars = ui.ref_hbars([(t if len(t) < 52 else t[:50] + "...", v, ui.TEAL if v >= 80 else ui.AMBER)
                          for t, v in qs[:9]], overall, width=930, bar_h=21, gap=8, label_w=430, vmin=0,
                         vmax=max(v for _, v in qs[:9]) * 1.03, label_size=13)

    body = [ui.card("Avg score by category (Unit content / Assessment / Lecturer / Tutor)", cat, area="a"),
            ui.card("Avg overall sentiment", donut, area="b"),
            ui.card("Rated subject", rated, area="c"),
            ui.card("Avg score trend by term", trend, area="d"),
            ui.card(f"Score by question (vertical line = overall avg {overall:.0f})", qbars, area="e")]
    slicers = [("Course", md.courses), ("Subject", md.subjects()), ("Term", [label(t) for t in md.terms])]
    return page(md, "Student Survey", "Scope: all survey responses, anonymous, no student identifier; "
                "response rate cannot be calculated", "Survey", "", kpis, body, "1fr 0.8fr 1.3fr", "1fr 1fr",
                "'a b c' 'd e e'", slicers)


# ------------------------------------------------ 5. attendance

def current_students(md):
    ids = {e["StudentId"] for e in md.enrolments(md.current)}
    return [md.students[i] for i in sorted(ids)]


def age_now(s):
    return m.age_group(m.age_at(s["BirthDate"], m.term_start(s["CohortTerm"])))


def attendance_page(md):
    studs = current_students(md)
    att = [s for s in studs if s["AttendancePct"] is not None]
    a = avg(s["AttendancePct"] for s in att)
    high = sum(1 for s in att if s["AttendancePct"] >= 90)
    low = sum(1 for s in att if s["AttendancePct"] < 70)
    f = avg(s["AttendancePct"] for s in att if s["Gender"] == "F")
    mm = avg(s["AttendancePct"] for s in att if s["Gender"] == "M")
    kpis = [("Avg Attendance", f"{a:.2f}", "", band(a, 70, 80)),
            ("Highly Engaged", f"{high / len(att):.2%}", "Attendance 90% or more", ui.TEAL),
            ("Attendance Risk", str(low), f"{low / len(att):.2%} below 70% attendance", ui.RED),
            ("Gender Gap", f"{abs(f - mm):.2f}", "points between F and M", ui.RED)]

    dist = [("0-70%", low, ui.RED),
            ("70-80%", sum(1 for s in att if 70 <= s["AttendancePct"] < 80), ui.AMBER),
            ("80-100%", sum(1 for s in att if s["AttendancePct"] >= 80), ui.TEAL),
            ("No data", len(studs) - len(att), ui.GREY)]
    dist_cols = ui.columns(dist, width=450, height=265, inside=True, bar_ratio=0.55, top=20)

    by_course = sorted(((c, avg(s["AttendancePct"] for s in att if s["Course"] == c)) for c in md.courses),
                       key=lambda x: -x[1])
    course_bars = ui.hbars([(c, v, band(v, 70, 80)) for c, v in by_course], width=450, bar_h=32, gap=13,
                           label_w=60, fmt="{:.2f}", top=24)

    ages = [(g, avg(s["AttendancePct"] for s in att if age_now(s) == g)) for g in AGE_GROUPS]
    age_cols = ui.columns([(g, v, band(v, 70, 80)) for g, v in ages if v is not None], width=450, height=250,
                          fmt="{:.2f}", vmax=100, ref=(80, "#16A34A"), top=20)

    genders = [(g, avg(s["AttendancePct"] for s in att if s["Gender"] == g),
                sum(1 for s in att if s["Gender"] == g)) for g in ("M", "F")]
    gender_cols = ui.columns([(f"{g} ({n} students)", v, band(v, 70, 80)) for g, v, n in genders], width=450,
                             height=320, fmt="{:.1f}", vmax=100, bar_ratio=0.38, top=24, inside=True)

    lowest = sorted(att, key=lambda s: s["AttendancePct"])[:9]
    tbl = ui.table(["Student", "Course", "Attendance", "Age group", "Gender"],
                   [[s["StudentId"], s["Course"], f"{s['AttendancePct']:.2f}", age_now(s), s["Gender"]] for s in lowest],
                   cell_colour=lambda col, v: (band(float(v), 70, 80) if col == 2 else None))
    body = [ui.card("Attendance distribution", dist_cols, area="a"),
            ui.card("Avg attendance by course (80% green · 70-79% amber · below 70% red)", course_bars, area="b"),
            ui.card("Avg attendance by age group (80% green · 70-79% amber · below 70% red)", age_cols, area="c"),
            ui.card("Attendance by gender", gender_cols, area="d"),
            ui.card("Lowest attendance", tbl, area="e")]
    slicers = [("Course", md.courses), ("Nationality", sorted(md.nationalities()))]
    return page(md, "Attendance", f"Scope: current students with attendance data ({label(md.current)}), "
                "one row per student", "Attendance", "", kpis, body, "1fr 1fr 1fr", "1fr 1.15fr",
                "'a b c' 'd e e'", slicers)


# ------------------------------------------------ 6. risk

TIER_COLOURS = {"LOW RISK": ui.TEAL, "MEDIUM RISK": ui.AMBER, "AT RISK": ui.RED}


def risk_page(md):
    studs = current_students(md)
    cur = md.enrolments(md.current)
    risk = m.student_risk(studs, cur)
    n = len(risk)
    tiers = Counter(r["tier"] for r in risk.values())
    marks = defaultdict(list)
    for e in cur:
        if e["Mark"] is not None:
            marks[e["StudentId"]].append(e["Mark"])
    avg_mark = {sid: avg(v) for sid, v in marks.items()}
    att = [s["AttendancePct"] for s in studs if s["AttendancePct"] is not None]
    kpis = [("Students analysed", str(n), "", ui.DARK),
            ("At risk students", f"{tiers['AT RISK'] / n:.1%}", f"{tiers['AT RISK']} students, score 7 or more",
             "#111827"),
            ("Medium risk", str(tiers["MEDIUM RISK"]), "score 3 to 6", ui.RED),
            ("Average attendance", f"{avg(att):.2f}", "students with data", ui.RED),
            ("Average grade", f"{avg(avg_mark.values()):.1f}", "graded subjects only", ui.RED),
            ("Students - high login risk", str(sum(1 for r in risk.values() if r["flags"][2] == 3)),
             "over 30 days or never", ui.RED)]

    parts = [(t.title(), tiers[t], TIER_COLOURS[t]) for t in ("LOW RISK", "MEDIUM RISK", "AT RISK")]
    donut = (f'<div style="display:flex;align-items:center;gap:6px">{ui.donut(parts, size=260, width=330, centre=str(n))}'
             f'<div><div class=legend style="font-weight:600">Risk tier</div>'
             f'{"".join(f"<div class=legend><i style=background:{c}></i>{t.upper()}</div>" for t, _, c in parts)}'
             f'</div></div>')

    share = []
    for c in md.courses:
        ids = [s["StudentId"] for s in studs if s["Course"] == c]
        share.append((c, sum(1 for i in ids if risk[i]["tier"] != "LOW RISK") / len(ids)))
    share.sort(key=lambda x: -x[1])
    course_bars = ui.hbars([(c, v, ui.RED if i == 0 else ui.TEAL if i == len(share) - 1 else ui.AMBER)
                            for i, (c, v) in enumerate(share)], width=470, bar_h=30, gap=12, label_w=50,
                           fmt="{:.1%}", top=12)

    att_dist = ui.columns([("0-70%", sum(1 for v in att if v < 70), ui.RED),
                           ("70-80%", sum(1 for v in att if 70 <= v < 80), ui.AMBER),
                           ("80-100%", sum(1 for v in att if v >= 80), ui.TEAL)],
                          width=470, height=250, bar_ratio=0.5, top=22)
    bands_ = [("<50", lambda v: v < 50, ui.RED), ("50-64", lambda v: 50 <= v < 65, ui.AMBER),
              ("65-74", lambda v: 65 <= v < 75, ui.TEAL), ("75-84", lambda v: 75 <= v < 85, ui.TEAL),
              ("85-100", lambda v: v >= 85, ui.TEAL)]
    grade_cols = ui.columns([(b, sum(1 for s in studs if s["StudentId"] in avg_mark and f(avg_mark[s["StudentId"]])), c)
                             for b, f, c in bands_] +
                            [("Not graded", sum(1 for s in studs if s["StudentId"] not in avg_mark), ui.GREY)],
                            width=470, height=240, bar_ratio=0.6, top=22)

    order = sorted(studs, key=lambda s: (-risk[s["StudentId"]]["score"], s["AttendancePct"] or 101))
    rows = [[s["StudentId"], s["Course"], "" if s["AttendancePct"] is None else f"{s['AttendancePct']:.2f}",
             "" if s["StudentId"] not in avg_mark else f"{avg_mark[s['StudentId']]:.1f}",
             risk[s["StudentId"]]["tier"], risk[s["StudentId"]]["score"]] for s in order[:19]]

    def colour(col, v):
        if col == 2 and v:
            return band(float(v), 70, 80)
        if col == 4:
            return {"AT RISK": ui.RED, "MEDIUM RISK": "#FDE6D2"}.get(v)
        return None
    tbl = ui.table(["Student", "Course", "Attendance", "Average grade", "Risk tier", "Risk score"], rows,
                   numeric=(5,), cell_colour=colour)
    body = [ui.card("Risk level distribution", donut, area="a"),
            ui.card("At-risk % by course", course_bars, "Medium or at risk, as a share of the course's students",
                    area="b"),
            ui.card("Attendance distribution", att_dist, area="c"),
            ui.card("Grade distribution", grade_cols, "Average mark per student", area="d"),
            ui.card("Priority contact list", tbl, "Highest score first, then lowest attendance", area="e")]
    return page(md, "Students at Risk", "", "Risk", "", kpis, body, "1fr 1fr 1.25fr", "1fr 1fr",
                "'a b e' 'c d e'", topbar=("Attendance + Grade + Login Recency",
                                           [("Course", "All"), ("Risk Level", "All"), ("Nationality", "All")]))


# ------------------------------------------------ 7. engagement

SEGMENT_COLOURS = {"Active": ui.TEAL, "Slipping": ui.LIGHT_AMBER, "At risk": ui.AMBER, "Disengaged": ui.RED,
                   "Never accessed": ui.DARK_RED}


def engagement_page(md):
    cur = md.enrolments(md.current)
    s = m.engagement_summary(cur)
    seg_students = defaultdict(set)
    for e in cur:
        seg_students[m.engagement_segment(e["DaysSinceLastAccess"])].add(e["StudentId"])
    kpis = [("Students active in ≥1 subject (≤7 days)", str(s["active_students"]), "", ui.TEAL),
            ("Students slipping in ≥1 subject (8-14 days)", str(len(seg_students["Slipping"])), "", ui.AMBER),
            ("Students needing contact (≥1 subject)", str(s["needs_contact_students"]), "", ui.AMBER),
            ("Units below engagement threshold", str(len(s["units_below_threshold"])), "fewer than 85% active",
             "#111827")]

    units = defaultdict(Counter)
    for e in cur:
        units[e["SubjectCode"]][m.engagement_segment(e["DaysSinceLastAccess"])] += 1
    weakest = sorted(units.items(), key=lambda kv: kv[1]["Active"] / sum(kv[1].values()))[:10]
    series = list(SEGMENT_COLOURS.items())
    mix = ui.legend([(f"{n} enrolments", c) for n, c in series]) + ui.stacked_100(
        [(subject_label(md.current, u), [c[n] for n, _ in series]) for u, c in weakest], series,
        width=1330, bar_h=22, gap=5, label_w=150)

    need = [e for e in cur if m.engagement_segment(e["DaysSinceLastAccess"]) in m.NEEDS_CONTACT]
    need.sort(key=lambda e: -(e["DaysSinceLastAccess"] if e["DaysSinceLastAccess"] is not None else 999))
    rows = [[e["StudentId"], subject_label(md.current, e["SubjectCode"]), m.engagement_segment(e["DaysSinceLastAccess"]),
             "never" if e["DaysSinceLastAccess"] is None else e["DaysSinceLastAccess"], label(md.current)]
            for e in need[:7]]
    tbl = ui.table(["Student", "Subject", "Engagement segment", "Last access (days)", "Term"], rows, numeric=(3,),
                   cell_colour=lambda col, v: SEGMENT_COLOURS.get(v) if col == 2 else None)
    counts = Counter(m.engagement_segment(e["DaysSinceLastAccess"]) for e in cur)
    dist = ui.columns([(n, counts[n], c) for n, c in sorted(SEGMENT_COLOURS.items(), key=lambda x: -counts[x[0]])],
                      width=640, height=250, bar_ratio=0.62, top=22)
    body = [ui.card("Engagement mix: weakest 10 units (ranked by active %)", mix, area="a"),
            ui.card("Priority contact list: at risk, disengaged or never accessed", tbl, area="b"),
            ui.card("Engagement segment distribution (all subject enrolments)", dist, area="c")]
    return page(md, f"Engagement & Risk - {label(md.current)}", "Who has gone quiet, and which unit needs a nudge",
                "Engagement", "Scope: current enrolments in the selected trimester; days since last access are "
                "counted to the refresh date, so inactivity rises after the trimester ends.", kpis, body,
                "1.15fr 1fr", "1.05fr 1fr", "'a a' 'b c'", [("Course", md.courses)], kpi_style="top")


# ------------------------------------------------ 8. assessment

TIMING = [(">=7d early", "≥ 7d early", "#9ED9CC"), ("1-7d early", "1-7d early", "#5DB5A3"),
          ("<1d early", "<1d early", ui.TEAL), ("<1d late", "<1d late", ui.LIGHT_AMBER),
          ("1-7d late", "1-7d late", ui.AMBER), (">=7d late", "≥ 7d late", ui.RED)]


def assessment_page(md):
    subs = md.t["submissions"]
    assigns = md.t["assignments"]
    f = m.assessment_funnel(subs)
    kpis = [("Assessments due", f"{f['due']:,}", "", ui.TEAL),
            ("Submission rate", f"{f['submission_rate']:.1%}", "", ui.TEAL),
            ("Late (of submitted)", f"{f['late_rate']:.1%}", "", ui.AMBER),
            ("Graded rate (of submitted)", f"{f['graded_rate']:.1%}", "", ui.RED)]
    fun = ui.funnel([("Assessments due", f["due"]), ("Assessments submitted", f["submitted"]),
                     ("On time submissions", f["on_time"]), ("Graded submissions", f["graded"])],
                    width=760, bar_h=44, gap=12, label_w=200, top=12)

    buckets = Counter(m.timing_bucket(x["DaysLate"]) for x in subs if x["Status"] == "submitted")
    timing = ui.columns([(lab, buckets[k], c) for k, lab, c in TIMING], width=680, height=250, bar_ratio=0.62,
                        fmt="{:,}", top=24)

    by = defaultdict(list)
    for x in subs:
        by[x["SubjectCode"]].append(x)
    rows = []
    for u, xs in by.items():
        g = m.assessment_funnel(xs)
        rows.append([subject_label(md.current, u), g["due"], g["submission_rate"], g["late_rate"],
                     g["graded_rate"], g["submitted"] - g["graded"]])
    rows.sort(key=lambda r: -r[5])

    def colour(col, v):
        if col == 2:
            return ui.blend(ui.RED, (1 - v) * 1.6)
        if col == 3:
            return ui.blend(ui.AMBER, v * 1.6)
        if col == 4:
            return ui.blend(ui.RED, (1 - v) * 1.1)
        return None
    shown = [[r[0], r[1], f"{r[2]:.1%}", f"{r[3]:.1%}", f"{r[4]:.1%}", r[5]] for r in rows[:9]]
    tbl = ui.table(["Subject", "Due", "Submit %", "Late %", "Graded %", "Not graded"], shown, numeric=(1, 5),
                   cell_colour=lambda col, v: colour(col, float(v.rstrip("%")) / 100) if col in (2, 3, 4) else None,
                   dark=True, total=["Total", f"{f['due']:,}", f"{f['submission_rate']:.1%}", f"{f['late_rate']:.1%}",
                                     f"{f['graded_rate']:.1%}", f["submitted"] - f["graded"]])
    types = Counter(a["Type"] for a in assigns)
    parts = [("Total quizzes", types["quiz"], ui.NAVY), ("Total assignments", types["assign"], ui.TEAL)]
    gaps = m.config_gaps(assigns)
    donut = (f'<div style="display:flex;align-items:center">{ui.donut(parts, size=250, width=380, with_count=True)}'
             f'<div>{"".join(f"<div class=legend><i style=background:{c}></i>{n}</div>" for n, _, c in parts)}</div></div>'
             f'<div class="legend" style="margin-top:2px"><b>LMS set-up gaps:</b> {gaps["cutoff_missing"]} without a '
             f'cut-off date · {gaps["zero_grade_max"]} with a zero maximum grade · {gaps["due_date_missing"]} without '
             f'a due date</div>')
    body = [ui.card("Assessment funnel", fun, area="a"),
            ui.card("Submission timing distribution", timing, area="b"),
            ui.card("Subject follow-up", tbl, area="c"),
            ui.card("Total quizzes and total assignments", donut, area="d")]
    slicers = [("Course", md.courses), ("Assessment type", ["Assignment", "Quiz"]),
               ("Year", ["2023", "2024", "2025", "2026"], ("2026",)), ("Trimester", ["T1", "T2", "T3"], ("T2",))]
    return page(md, "Assessment", "From assessment due to submitted, on time and graded: the full funnel",
                "Assessment", "", kpis, body, "1.15fr 1fr", "1fr 1.2fr", "'a b' 'c d'", slicers, kpi_style="top")


# ------------------------------------------------ 9. EFTSL

def eftsl_page(md):
    en = md.enrolments()
    terms = md.terms
    total = sum(m.eftsl(e["CreditPoints"]) for e in en)
    st_terms = {(e["StudentId"], e["Term"]) for e in en}
    by_term = defaultdict(float)
    for e in en:
        by_term[e["Term"]] += m.eftsl(e["CreditPoints"])
    cur_students = len({e["StudentId"] for e in en if e["Term"] == md.current})
    change = by_term[md.current] / by_term[md.previous] - 1
    kpis = [("Total EFTSL", f"{total:.2f}", "", ui.DARK),
            ("Students", f"{len(md.students):,}", f"{len(st_terms):,} student-trimesters", ui.DARK),
            ("EFTSL per student", f"{total / len(st_terms):.2f}", "per student-trimester", ui.DARK),
            (f"Latest · {label(md.current)}", f"{by_term[md.current]:.2f}",
             f"{'▲' if change >= 0 else '▼'} {abs(change):.1%} vs {label(md.previous)} · {cur_students} students",
             ui.DARK)]

    series = [(c, COURSE_COLOURS[c]) for c in md.courses]
    by_tc = defaultdict(float)
    for e in en:
        by_tc[(e["Term"], e["Course"])] += m.eftsl(e["CreditPoints"])
    stack = ui.legend(series) + ui.stacked_cols(
        [(label(t), [by_tc[(t, c)] for c in md.courses]) for t in terms], series, width=760, height=290,
        fmt="{:.2f}", two_line_labels=True, bar_ratio=0.68, top=24, bottom=44, gridlines=(25, 50, 75))

    cohort_t = defaultdict(float)
    for e in en:
        cohort_t[(e["Cohort"], m.terms_since(e["Cohort"], e["Term"]))] += m.eftsl(e["CreditPoints"])
    steps = list(range(8))
    palette = ["#E2E8EE", "#CBD5E0", "#B6C2CF", "#9FADBD", "#8E9BAD", "#A9DCD2", "#7CCAB9", "#4FAE9C", ui.TEAL,
               ui.DARK]
    lines = []
    for i, co in enumerate(terms):
        t0 = cohort_t[(co, 0)]
        vals = [cohort_t[(co, k)] / t0 if (co, k) in cohort_t else None for k in steps]
        if sum(v is not None for v in vals) >= 2:
            lines.append((label(co), vals, palette[i], False, None))
    retention = ui.lines(lines, [f"T+{k}" for k in steps], width=640, height=300, vmin=0, vmax=1.15, top=12,
                         bottom=30, left=48, right=20, end_labels=False, gridlines=(0, 0.5, 1.0))
    retention = retention.replace(">T+", ">T+")
    leg = "".join(f'<div class="legend" style="margin:1px 0"><i style="background:{c}"></i>{n}</div>'
                  for n, _, c, _, _ in lines)
    retention = (f'<div style="display:grid;grid-template-columns:1fr 90px;align-items:center">{retention}'
                 f'<div>{leg}</div></div>')

    mx = max(v for v in by_tc.values())
    cells = defaultdict(float)
    for e in en:
        cells[(e["Cohort"], e["Term"])] += m.eftsl(e["CreditPoints"])
    cmax = max(cells.values())
    rows = []
    for co in terms:
        rows.append([label(co)] + [cells.get((co, t)) for t in terms] + [sum(cells.get((co, t), 0) for t in terms)])

    def colour(col, v):
        if 1 <= col <= len(terms) and isinstance(v, float):
            return ui.blend(ui.TEAL, 0.12 + 0.8 * v / cmax)
        return None
    head = ["Cohort"] + [label(t) for t in terms] + ["Total"]
    tbl = ui.table(head, [[r[0]] + [("" if v is None else f"{v:.2f}") for v in r[1:-1]] + [f"{r[-1]:.2f}"]
                          for r in rows], numeric=tuple(range(1, len(head))),
                   cell_colour=lambda col, v: colour(col, float(v)) if v and 1 <= col <= len(terms) else None,
                   total=["Total"] + [f"{by_term[t]:.2f}" for t in terms] + [f"{total:.2f}"])
    tbl = tbl.replace("<table>", '<table style="font-size:13px">')

    subj = defaultdict(float)
    for e in en:
        subj[e["SubjectCode"]] += m.eftsl(e["CreditPoints"])
    top_subj = ui.hbars([(s, v, ui.TEAL) for s, v in sorted(subj.items(), key=lambda kv: -kv[1])[:10]],
                        width=760, bar_h=20, gap=7, label_w=80, fmt="{:.2f}")
    res = defaultdict(float)
    for e in en:
        res[e["Result"]] += m.eftsl(e["CreditPoints"])
    order = ["HD", "D", "CR", "P", "F", "AF", "WW", "Not graded"]
    colours = {"F": ui.RED, "AF": ui.RED, "WW": ui.AMBER, "Not graded": ui.GREY}
    res_bars = ui.hbars([(g, res[g], colours.get(g, ui.TEAL)) for g in order], width=760, bar_h=20, gap=7,
                        label_w=90, fmt="{:.2f}")

    body = [ui.card("EFTSL by trimester and course", stack, area="a"),
            ui.card("Cohort load retention (% of T0)", retention,
                    "EFTSL at each trimester since start, as a % of the cohort's first trimester", area="b"),
            ui.card("Cohort matrix", tbl, area="c", chips=("By Trimester", "EFTSL")),
            ui.card("Top 10 subjects by EFTSL", top_subj, area="d"),
            ui.card("EFTSL by result", res_bars, area="e")]
    slicers = [("Course", md.courses), ("Cohort", [label(t) for t in terms]), ("Trimester", [label(t) for t in terms])]
    return page(md, "EFTSL Overview", "Equivalent full-time student load by trimester, cohort and course", "EFTSL",
                "", kpis, body, "1fr 1fr", "380px 400px 1fr", "'a b' 'c c' 'd e'", slicers, kpi_style="top",
                height=1290)


PAGES = [("01_definitions", definitions_page), ("02_enrolment", enrolment_page), ("03_grade", grade_page),
         ("04_survey", survey_page), ("05_attendance", attendance_page), ("06_risk", risk_page),
         ("07_engagement", engagement_page), ("08_assessment", assessment_page), ("09_eftsl", eftsl_page)]


def main(only=None):
    md = Model(warehouse.read_model(warehouse.build()))
    for name, build in PAGES:
        if only and name not in only:
            continue
        ui.save_png(build(md), OUT / "html" / f"{name}.html", OUT / f"{name}.png")


if __name__ == "__main__":
    main(sys.argv[1:])
