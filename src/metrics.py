"""Reference implementation of the academic dashboard's rules.

Mirrors the Power Query / DAX logic in dax/ so it can be unit-tested.
"""

from collections import Counter, defaultdict
from datetime import date

# ------------------------------------------------ 1. composite risk score (0-9)

def attendance_flag(pct):
    if pct is None:
        return 0
    return 3 if pct < 70 else 2 if pct < 80 else 0


def grade_flag(worst_mark):
    """Worst graded subject. Not graded yet = neutral (0), not 'high risk'."""
    if worst_mark is None:
        return 0
    return 3 if worst_mark < 50 else 2 if worst_mark < 65 else 0


def login_flag(days_since_access):
    """Never accessed counts as the worst case."""
    if days_since_access is None:
        return 3
    return 3 if days_since_access > 30 else 2 if days_since_access > 7 else 0


def risk_tier(score):
    return "AT RISK" if score >= 7 else "MEDIUM RISK" if score >= 3 else "LOW RISK"


def student_risk(students, enrolments):
    """Per student: login recency uses the MOST RECENT access across all subjects."""
    marks, access = defaultdict(list), defaultdict(list)
    for e in enrolments:
        if e["Mark"] is not None:
            marks[e["StudentId"]].append(e["Mark"])
        access[e["StudentId"]].append(e["DaysSinceLastAccess"])
    out = {}
    for s in students:
        sid = s["StudentId"]
        seen = [d for d in access[sid] if d is not None]
        recent = min(seen) if seen else None
        flags = (attendance_flag(s["AttendancePct"]),
                 grade_flag(min(marks[sid]) if marks[sid] else None),
                 login_flag(recent))
        out[sid] = {"flags": flags, "score": sum(flags), "tier": risk_tier(sum(flags))}
    return out


# ------------------------------------------------ 2. engagement (per subject enrolment)

def engagement_segment(days):
    if days is None:
        return "Never accessed"
    if days <= 7:
        return "Active"
    if days <= 14:
        return "Slipping"
    if days <= 30:
        return "At risk"
    return "Disengaged"


NEEDS_CONTACT = {"At risk", "Disengaged", "Never accessed"}


def engagement_summary(enrolments, unit_threshold=0.85):
    seg_rows = Counter()
    students_by_seg = defaultdict(set)
    unit_rows = defaultdict(Counter)
    for e in enrolments:
        seg = engagement_segment(e["DaysSinceLastAccess"])
        seg_rows[seg] += 1
        students_by_seg[seg].add(e["StudentId"])
        unit_rows[e["SubjectCode"]][seg] += 1
    needs_contact = set().union(*(students_by_seg[s] for s in NEEDS_CONTACT))
    below = [u for u, c in unit_rows.items() if c["Active"] / sum(c.values()) < unit_threshold]
    return {"rows_by_segment": dict(seg_rows),
            "active_students": len(students_by_seg["Active"]),
            "needs_contact_students": len(needs_contact),
            "units_below_threshold": sorted(below)}


# ------------------------------------------------ 3. assessment funnel

def timing_bucket(days_late):
    if days_late is None:
        return None
    if days_late <= -7:
        return ">=7d early"
    if days_late <= -1:
        return "1-7d early"
    if days_late <= 0:
        return "<1d early"
    if days_late <= 1:
        return "<1d late"
    if days_late <= 7:
        return "1-7d late"
    return ">=7d late"


def assessment_funnel(submissions, count_released_as_graded=True):
    due = len(submissions)
    submitted = [s for s in submissions if s["Status"] == "submitted"]
    on_time = [s for s in submitted if s["DaysLate"] is not None and s["DaysLate"] <= 0]
    graded_states = {"graded", "released"} if count_released_as_graded else {"graded"}
    graded = [s for s in submitted if s["GradingStatus"] in graded_states]
    return {"due": due, "submitted": len(submitted), "on_time": len(on_time), "graded": len(graded),
            "submission_rate": len(submitted) / due if due else None,
            "late_rate": 1 - len(on_time) / len(submitted) if submitted else None,
            "graded_rate": len(graded) / len(submitted) if submitted else None}


# ------------------------------------------------ 4. LMS configuration gaps (data quality)

def config_gaps(assignments):
    return {"cutoff_missing": sum(1 for a in assignments if a["CutoffDate"] is None),
            "zero_grade_max": sum(1 for a in assignments if a["GradeMax"] == 0),
            "due_date_missing": sum(1 for a in assignments if a["DueDate"] is None),
            "assignments": len(assignments)}


# ------------------------------------------------ 5. grade bands and survey score

GRADE_BANDS = [(85, "HD"), (75, "D"), (65, "CR"), (50, "P")]


def grade_band(mark):
    """HD 85+, D 75-84, CR 65-74, P 50-64, F below 50. No mark = not graded."""
    if mark is None:
        return "Not graded"
    for cut, band in GRADE_BANDS:
        if mark >= cut:
            return band
    return "F"


def result_grade(mark, grade):
    """AF and WW come from the student system with no mark; everything else is banded from the mark."""
    return grade if grade in ("AF", "WW") else grade_band(mark)


PASS_GRADES = ("HD", "D", "CR", "P")


def grade_rates(enrolments):
    """Progression, fail and withdrawal share one base (HD to WW, AF left out); AF rate counts AF in its base."""
    c = Counter(result_grade(e["Mark"], e["Grade"]) for e in enrolments)
    base = sum(c[g] for g in PASS_GRADES) + c["F"] + c["WW"]
    if not base:
        return None
    return {"progression": sum(c[g] for g in PASS_GRADES) / base, "fail": c["F"] / base,
            "withdrawal": c["WW"] / base, "af": c["AF"] / (base + c["AF"]),
            "graded": base + c["AF"], "not_graded": c["Not graded"]}


def survey_score(answer):
    """5-point answer to a 0-100 score: 1 -> 0, 2 -> 25, 3 -> 50, 4 -> 75, 5 -> 100."""
    return (answer - 1) * 25


def survey_sentiment(answer):
    return "Positive" if answer >= 4 else "Neutral" if answer == 3 else "Negative"


# ------------------------------------------------ 6. terms, age and load

def term_key(term):
    """'T2 2026' -> 20262, so trimesters sort in time order."""
    tri, year = term.split()
    return int(year) * 10 + int(tri[1])


def term_start(term):
    tri, year = term.split()
    return date(int(year), {"T1": 3, "T2": 7, "T3": 11}[tri], 1)


def terms_since(cohort, term):
    """T+n: trimesters since the cohort's first one (T+0 = the first trimester)."""
    a, b = term_key(cohort), term_key(term)
    return (b // 10 - a // 10) * 3 + (b % 10 - a % 10)


def age_at(birth, on):
    birth, on = date.fromisoformat(str(birth)), date.fromisoformat(str(on))
    return on.year - birth.year - ((on.month, on.day) < (birth.month, birth.day))


def age_group(age):
    if age < 20:
        return "<20"
    for hi, label in ((24, "20-24"), (29, "25-29"), (34, "30-34"), (39, "35-39")):
        if age <= hi:
            return label
    return "40+"


def eftsl(credit_points):
    """Equivalent full-time student load: 48 credit points = 1.0."""
    return credit_points / 48
