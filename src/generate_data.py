"""Synthetic academic dataset for the demo.

Ten trimesters of a made-up provider (T2 2023 to T2 2026): students join in
cohorts, take one to four subjects a trimester, pass, fail, withdraw or drop out,
and the current trimester (T2 2026) also has attendance, LMS activity and
assessment data. Nothing here comes from a real institution.

The data is written the way it reaches the warehouse in the real set-up:

sample-data/lms/      tables the LMS pipeline has already loaded into SQL
  lms_activity.csv      StudentId, SubjectCode, Term, DaysSinceLastAccess (blank = never)
  lms_assignments.csv   AssignId, SubjectCode, Term, Type, DueDate, CutoffDate, GradeMax
  lms_submissions.csv   StudentId, AssignId, SubjectCode, Status, DaysLate, GradingStatus
  lms_survey.csv        ResponseId, Term, SubjectCode, Category, QuestionNo, Question, Answer (1-5, anonymous)

sample-data/inbox/    student-system exports, dropped into the inbox folder
  student_list_T2_2026.csv      Student ID, Course Code, Gender, Date of Birth (dd/mm/yyyy),
                                Nationality, Commencement Period
  subject_results_<term>.csv    Student ID, Unit Code, Study Period, Mark, Grade, Credit Points
                                (one export per trimester; blank grade = not graded yet)
  attendance_T2_2026.csv        Student ID, Study Period, Attendance %

The exports carry the usual problems on purpose: test accounts, repeated rows,
codes in lower case with stray spaces, and a row without a student ID.
GradingStatus follows the LMS marking-workflow idea: notgraded / graded / released.
Configuration gaps (no cut-off date, zero max grade, no due date) are seeded on
purpose so the data-quality checks have something to find.
"""

import csv
import random
import sys
from datetime import date, timedelta
from pathlib import Path

TERMS = ["T2 2023", "T3 2023", "T1 2024", "T2 2024", "T3 2024",
         "T1 2025", "T2 2025", "T3 2025", "T1 2026", "T2 2026"]
TERM = TERMS[-1]                 # the current trimester
COHORT_SIZE = [26, 30, 40, 44, 42, 56, 62, 60, 82, 88]

# course -> subjects in study order, subjects needed to finish
COURSES = {
    "BIT": (["ICT101", "ICT102", "ICT103", "ICT104", "ICT201", "ICT202", "ICT203", "ICT204",
             "ICT301", "ICT302", "ICT303", "ICT304"], 24),
    "GCA": (["DAT401", "DAT402", "DAT403", "DAT404"], 4),
    "GDA": (["DAT401", "DAT402", "DAT403", "DAT404", "DAT405", "DAT406", "DAT407", "DAT408"], 8),
    "MBA": (["MGT501", "MGT502", "MGT503", "FIN504", "MGT505", "MGT506", "MKT507", "MGT508",
             "MGT509", "MGT510", "MGT511", "MGT512"], 12),
    "MDA": (["DAT401", "DAT402", "DAT403", "DAT404", "DAT405", "DAT406", "DAT407", "DAT408",
             "DAT409", "DAT410", "DAT411", "DAT650"], 11),
}
COURSE_MIX = {"BIT": 2, "GCA": 1, "GDA": 1.5, "MBA": 2, "MDA": 6}
CAPSTONE = {"DAT650": 12}        # credit points; every other subject is 6
NATIONALITIES = {"India": 30, "Nepal": 17, "Vietnam": 8, "Philippines": 7, "Colombia": 7, "Pakistan": 6,
                 "Sri Lanka": 5, "Brazil": 4, "Thailand": 4, "Bangladesh": 4, "Kenya": 3, "Indonesia": 3}

SURVEY_Q = [(1, "Unit content", "The learning outcomes of this unit were clear"),
            (2, "Unit content", "The unit content was relevant to my course"),
            (3, "Unit content", "The learning materials helped me understand the unit"),
            (5, "Unit content", "Overall, how would you rate this unit?"),
            (6, "Assessment", "The assessments matched the learning outcomes"),
            (8, "Assessment", "The workload of the assessments was reasonable"),
            (11, "Assessment", "Feedback on my assessments was useful and on time"),
            (13, "Assessment", "Overall, how would you rate the assessments?"),
            (14, "Lecturer", "The lecturer explained concepts clearly"),
            (16, "Lecturer", "The lecturer was well prepared"),
            (19, "Lecturer", "The lecturer encouraged questions"),
            (21, "Lecturer", "Overall, how would you rate your lecturer?"),
            (22, "Tutor", "The tutor helped me understand the material"),
            (24, "Tutor", "The tutorial activities were useful"),
            (27, "Tutor", "The tutor was approachable"),
            (29, "Tutor", "Overall, how would you rate your tutor?")]


def term_start(term):
    tri, year = term.split()
    return date(int(year), {"T1": 3, "T2": 7, "T3": 11}[tri], 1)


def band(mark):
    for cut, g in ((85, "HD"), (75, "D"), (65, "CR"), (50, "P")):
        if mark >= cut:
            return g
    return "F"


def _students(rng):
    """Cohorts joining each trimester, with the attributes the student list carries."""
    students, n = [], 0
    for ti, size in enumerate(COHORT_SIZE):
        for _ in range(size):
            n += 1
            course = rng.choices(list(COURSE_MIX), weights=list(COURSE_MIX.values()))[0]
            start_age = max(17, round(rng.gauss(21, 2.5))) if course == "BIT" else max(21, round(rng.gauss(28, 5.5)))
            dob = term_start(TERMS[ti]) - timedelta(days=365 * start_age + rng.randint(1, 360))
            students.append({"StudentId": f"STU{n:05d}", "Course": course,
                             "Gender": rng.choices("MF", weights=[58, 42])[0], "BirthDate": dob,
                             "Nationality": rng.choices(list(NATIONALITIES), weights=list(NATIONALITIES.values()))[0],
                             "CohortTerm": TERMS[ti], "_term_index": ti,
                             "_engaged": rng.betavariate(3, 1.4)})
    return students


def _results(rng, students):
    """Each student's subjects, trimester by trimester, until they finish or leave."""
    difficulty = {s: rng.uniform(-6, 5) for subjects, _ in COURSES.values() for s in subjects}
    drift = {t: rng.uniform(-2.5, 2.5) for t in TERMS}
    results = []
    for st in students:
        subjects, needed = COURSES[st["Course"]]
        passed, failed_last = [], False
        eng = st["_engaged"]
        for ti in range(st["_term_index"], len(TERMS)):
            term = TERMS[ti]
            if ti > st["_term_index"]:
                if rng.random() < 0.05 + 0.12 * (1 - eng) + (0.15 if failed_last else 0):
                    break                                   # left the course
                if rng.random() < 0.05:
                    continue                                # took a trimester off
            todo = [s for s in subjects if s not in passed] or subjects
            load = min(len(todo), needed - len(passed),
                       rng.choices([1, 2, 3, 4], weights=[10, 28, 52, 10])[0])
            if load <= 0:
                break                                       # course finished
            failed_last = False
            for subj in todo[:load]:
                cp = CAPSTONE.get(subj, 6)
                r = {"StudentId": st["StudentId"], "SubjectCode": subj, "Term": term,
                     "Mark": None, "Grade": None, "CreditPoints": cp}
                if term == TERM and rng.random() < 0.15:
                    pass                                    # current trimester, not graded yet
                elif rng.random() < 0.02 + 0.04 * (1 - eng):
                    r["Grade"] = "WW"                       # withdrew without academic penalty
                elif rng.random() < 0.01 + 0.08 * (1 - eng) ** 2:
                    r["Grade"] = "AF"                       # absent fail: never sat the final work
                else:
                    mark = round(min(100, max(12, rng.gauss(47 + 33 * eng + difficulty[subj] + drift[term], 10))))
                    r["Mark"], r["Grade"] = mark, band(mark)
                if r["Grade"] in ("F", "AF"):
                    failed_last = True
                elif r["Grade"] not in (None, "WW"):
                    passed.append(subj)
                results.append(r)
    return results


def generate(seed=21):
    rng = random.Random(seed)
    students = _students(rng)
    results = sorted(_results(rng, students), key=lambda r: TERMS.index(r["Term"]))
    current = [r for r in results if r["Term"] == TERM]
    current_ids = {r["StudentId"] for r in current}
    engaged = {s["StudentId"]: s["_engaged"] for s in students}

    for s in students:   # attendance exists for current students only, and a few have none recorded
        e = s.pop("_engaged")
        s.pop("_term_index")
        s["AttendancePct"] = None
        if s["StudentId"] in current_ids and rng.random() > 0.04:
            s["AttendancePct"] = round(min(100, max(20, rng.gauss(60 + 35 * e, 8))), 1)

    # current trimester LMS data: last access per enrolment, assessments and submissions
    assignments, submissions, aid = [], [], 9000
    assign_by_subject = {}
    for subj in sorted({r["SubjectCode"] for r in current}):
        assign_by_subject[subj] = []
        for k, kind in enumerate(["quiz", "assign", "assign", "quiz", "assign"][:rng.choice([3, 4, 5])]):
            aid += 1
            due = date(2026, 7, 20) + timedelta(days=14 * k + rng.randint(0, 6))
            assignments.append({
                "AssignId": aid, "SubjectCode": subj, "Term": TERM, "Type": kind,
                "DueDate": None if rng.random() < 0.06 else due,
                "CutoffDate": None if rng.random() < 0.30 else due + timedelta(days=7),
                "GradeMax": 0 if rng.random() < 0.08 else 100,
            })
            assign_by_subject[subj].append(aid)

    activity = []
    for r in current:
        e = engaged[r["StudentId"]]
        never = rng.random() < 0.015
        days = None if never else max(0, int(rng.expovariate(1 / (3 + 45 * (1 - e) ** 2))))
        activity.append({"StudentId": r["StudentId"], "SubjectCode": r["SubjectCode"], "Term": TERM,
                         "DaysSinceLastAccess": days})
        for a in assign_by_subject[r["SubjectCode"]]:
            submitted = rng.random() < 0.45 + 0.5 * e
            days_late, grading = None, "notgraded"
            if submitted:
                lo, hi = rng.choices([(-14, -7), (-7, -1), (-1, 0), (0, 1), (1, 7), (7, 14)],
                                     weights=[8, 26, 44, 9, 9, 4])[0]
                days_late = round(rng.uniform(lo, hi), 1)
                grading = rng.choices(["graded", "released", "notgraded"], weights=[52, 22, 26])[0]
            submissions.append({"StudentId": r["StudentId"], "AssignId": a, "SubjectCode": r["SubjectCode"],
                                "Status": "submitted" if submitted else "new",
                                "DaysLate": days_late, "GradingStatus": grading})

    # anonymous end-of-trimester survey: about a third of enrolments respond, no student id kept
    survey, rid = [], 0
    unit_bias = {s: rng.uniform(-0.55, 0.35) for subjects, _ in COURSES.values() for s in subjects}
    term_mood = {t: rng.uniform(-0.25, 0.25) for t in TERMS}
    cat_bias = {"Unit content": 0, "Assessment": -0.1, "Lecturer": 0.1, "Tutor": 0.05}
    for r in results:
        if rng.random() > 0.33:
            continue
        rid += 1
        for qno, category, question in SURVEY_Q:
            mood = 4.28 + unit_bias[r["SubjectCode"]] + term_mood[r["Term"]] + cat_bias[category]
            answer = min(5, max(1, round(rng.gauss(mood, 0.85))))
            survey.append({"ResponseId": rid, "Term": r["Term"], "SubjectCode": r["SubjectCode"],
                           "Category": category, "QuestionNo": qno, "Question": question, "Answer": answer})

    enrolments = []
    act = {(a["StudentId"], a["SubjectCode"]): a["DaysSinceLastAccess"] for a in activity}
    for r in results:
        enrolments.append(dict(r, DaysSinceLastAccess=act.get((r["StudentId"], r["SubjectCode"]))
                               if r["Term"] == TERM else None))
    return {"students": students, "enrolments": enrolments, "activity": activity,
            "assignments": assignments, "submissions": submissions, "survey": survey}


def to_typed(tables):
    """The shape warehouse.read_model() gives back: dates as ISO text, no LMS activity table."""
    def iso(v):
        return None if v is None else v.isoformat()
    return {
        "students": [dict(s, BirthDate=iso(s["BirthDate"])) for s in tables["students"]],
        "enrolments": tables["enrolments"],
        "assignments": [dict(a, DueDate=iso(a["DueDate"]), CutoffDate=iso(a["CutoffDate"]))
                        for a in tables["assignments"]],
        "submissions": tables["submissions"],
        "survey": tables["survey"],
    }


def _blank(v):
    return "" if v is None else v


def export_files(tables, seed=7):
    """Student-system exports with the header names and noise of a real export."""
    rng = random.Random(seed)
    students = [{"Student ID": s["StudentId"], "Course Code": s["Course"], "Gender": s["Gender"],
                 "Date of Birth": s["BirthDate"].strftime("%d/%m/%Y"), "Nationality": s["Nationality"],
                 "Commencement Period": s["CohortTerm"]} for s in tables["students"]]
    results = {t: [] for t in TERMS}
    for e in tables["enrolments"]:
        results[e["Term"]].append({"Student ID": e["StudentId"], "Unit Code": e["SubjectCode"],
                                   "Study Period": e["Term"], "Mark": _blank(e["Mark"]),
                                   "Grade": _blank(e["Grade"]), "Credit Points": e["CreditPoints"]})
    attendance = [{"Student ID": s["StudentId"], "Study Period": TERM, "Attendance %": s["AttendancePct"]}
                  for s in tables["students"] if s["AttendancePct"] is not None]

    # noise in the current exports: test accounts, repeated rows, untidy codes, a row with no student ID
    current = results[TERM]
    for k in (1, 2):
        sid = f"TEST{k:04d}"
        students.insert(rng.randrange(len(students)), {"Student ID": sid, "Course Code": "MDA", "Gender": "F",
                                                       "Date of Birth": "01/01/2000", "Nationality": "India",
                                                       "Commencement Period": TERM})
        current.insert(rng.randrange(len(current)), {"Student ID": sid, "Unit Code": "DAT401", "Study Period": TERM,
                                                     "Mark": 99, "Grade": "HD", "Credit Points": 6})
        attendance.insert(rng.randrange(len(attendance)), {"Student ID": sid, "Study Period": TERM,
                                                           "Attendance %": 100})
    for rows in (students, current, attendance):
        for r in rng.sample([r for r in rows if not r["Student ID"].startswith("TEST")], 3):
            rows.append(dict(r))
    for r in rng.sample(current, 12):
        r["Unit Code"] = " " + r["Unit Code"].lower() + " "
    current.append({"Student ID": "", "Unit Code": "DAT402", "Study Period": TERM, "Mark": 71, "Grade": "CR",
                    "Credit Points": 6})

    files = {f"student_list_{TERM.replace(' ', '_')}": students}
    for t in TERMS:
        files[f"subject_results_{t.replace(' ', '_')}"] = results[t]
    files[f"attendance_{TERM.replace(' ', '_')}"] = attendance
    return files


def lms_tables(tables):
    return {"lms_activity": [dict(a, DaysSinceLastAccess=_blank(a["DaysSinceLastAccess"]))
                             for a in tables["activity"]],
            "lms_assignments": [{k: _blank(v) for k, v in a.items()} for a in tables["assignments"]],
            "lms_submissions": [dict(s, DaysLate=_blank(s["DaysLate"])) for s in tables["submissions"]],
            "lms_survey": tables["survey"]}


def write_csv(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{path.parent.name}/{path.name}: {len(rows)} rows")


def write(tables, out_dir):
    out_dir = Path(out_dir)
    for old in list((out_dir / "inbox").glob("*.csv")) + list((out_dir / "lms").glob("*.csv")):
        old.unlink()
    for name, rows in lms_tables(tables).items():
        write_csv(rows, out_dir / "lms" / f"{name}.csv")
    for name, rows in export_files(tables).items():
        write_csv(rows, out_dir / "inbox" / f"{name}.csv")


if __name__ == "__main__":
    write(generate(), sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "sample-data")
