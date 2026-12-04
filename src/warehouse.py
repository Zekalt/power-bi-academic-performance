"""Loads the demo warehouse: LMS tables plus student-system exports from the inbox.

Each export goes through the same steps as in the SQL Server design
(sql/tsql_reference/): check the columns, skip a file that was already loaded,
copy it as text into staging, then let one SQL statement per table clean it and
replace that trimester's rows. Bad rows are kept in rejected_rows with a reason,
and every file gets a line in load_log. The functions named load_* stand in for
the stored procedures.
"""

import csv
import hashlib
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "sql" / "schema_sqlite.sql"
TEST_ACCOUNT_PREFIX = "TEST"
CURRENT_TERM, AS_OF = "T2 2026", "2026-10-22"   # what the report's refresh would set

# export file name prefix -> (staging table, export header -> staging column)
EXPORTS = {
    "student_list": ("stg_student_list", {"Student ID": "StudentID", "Course Code": "CourseCode",
                                          "Gender": "Gender", "Date of Birth": "BirthDate",
                                          "Nationality": "Nationality",
                                          "Commencement Period": "CommencementPeriod"}),
    "subject_results": ("stg_subject_results", {"Student ID": "StudentID", "Unit Code": "UnitCode",
                                                "Study Period": "StudyPeriod", "Mark": "Mark",
                                                "Grade": "Grade", "Credit Points": "CreditPoints"}),
    "attendance": ("stg_attendance", {"Student ID": "StudentID", "Study Period": "StudyPeriod",
                                      "Attendance %": "AttendancePct"}),
}

LMS_TABLES = ["lms_activity", "lms_assignments", "lms_submissions", "lms_survey"]
PERIOD = "'T[1-3] [0-9][0-9][0-9][0-9]'"


def iso(col):
    """dd/mm/yyyy text -> ISO date text. Read day first: 03/07 is 3 July, never 7 March."""
    return f"substr(TRIM({col}), 7, 4) || '-' || substr(TRIM({col}), 4, 2) || '-' || substr(TRIM({col}), 1, 2)"


def bad_date(col):
    return (f"(TRIM(COALESCE({col}, '')) NOT GLOB '[0-3][0-9]/[01][0-9]/[12][0-9][0-9][0-9]' "
            f"OR date({iso(col)}) IS NOT {iso(col)})")


# Shared cleaning: trimmed upper-case keys, test accounts and repeated keys marked.
# {key} is the column list that identifies a row in the export.
CLEAN = """
WITH s AS (
    SELECT *, UPPER(TRIM(COALESCE(StudentID, ''))) AS Sid
    FROM {stg} WHERE LoadId = :load
), k AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY {key} ORDER BY RowNo) AS Rn FROM s
)
"""

PROCEDURES = {
    "stg_student_list": {
        "target": "dim_student",
        "key": "Sid",
        "checks": [("Sid = ''", "missing student ID"),
                   ("TRIM(COALESCE(CourseCode, '')) = ''", "missing course code"),
                   (bad_date("BirthDate"), "date of birth is not a valid dd/mm/yyyy date"),
                   (f"TRIM(COALESCE(CommencementPeriod, '')) NOT GLOB {PERIOD}", "unknown commencement period")],
        "replace": "DELETE FROM dim_student WHERE StudentId IN (SELECT Sid FROM good)",
        "insert": f"""INSERT INTO dim_student (StudentId, Course, Gender, BirthDate, Nationality, CohortTerm, LoadId)
                     SELECT Sid, UPPER(TRIM(CourseCode)), UPPER(TRIM(Gender)), {iso("BirthDate")},
                            TRIM(Nationality), TRIM(CommencementPeriod), :load
                     FROM good ORDER BY RowNo""",
    },
    "stg_subject_results": {
        "target": "fact_result",
        "key": "Sid, UPPER(TRIM(UnitCode)), TRIM(StudyPeriod)",
        "checks": [("Sid = ''", "missing student ID"),
                   ("TRIM(COALESCE(UnitCode, '')) = ''", "missing unit code"),
                   (f"TRIM(StudyPeriod) NOT GLOB {PERIOD}", "unknown study period"),
                   ("TRIM(COALESCE(Mark, '')) <> '' AND (TRIM(Mark) GLOB '*[^0-9.]*' "
                    "OR CAST(TRIM(Mark) AS REAL) > 100)", "mark is not a number from 0 to 100"),
                   ("UPPER(TRIM(COALESCE(Grade, ''))) NOT IN ('', 'HD', 'D', 'CR', 'P', 'F', 'AF', 'WW')",
                    "unknown grade"),
                   ("TRIM(COALESCE(CreditPoints, '')) = '' OR TRIM(CreditPoints) GLOB '*[^0-9]*'",
                    "credit points are not a whole number")],
        "replace": "DELETE FROM fact_result WHERE Term IN (SELECT DISTINCT TRIM(StudyPeriod) FROM good)",
        "insert": """INSERT INTO fact_result (StudentId, SubjectCode, Term, Mark, Grade, CreditPoints, LoadId)
                     SELECT Sid, UPPER(TRIM(UnitCode)), TRIM(StudyPeriod), NULLIF(TRIM(Mark), ''),
                            NULLIF(UPPER(TRIM(Grade)), ''), CAST(TRIM(CreditPoints) AS INTEGER), :load
                     FROM good ORDER BY RowNo""",
    },
    "stg_attendance": {
        "target": "fact_attendance",
        "key": "Sid, TRIM(StudyPeriod)",
        "checks": [("Sid = ''", "missing student ID"),
                   (f"TRIM(StudyPeriod) NOT GLOB {PERIOD}", "unknown study period"),
                   ("TRIM(COALESCE(AttendancePct, '')) GLOB '*[^0-9.]*' "
                    "OR CAST(AttendancePct AS REAL) > 100", "attendance is not a percentage")],
        "replace": "DELETE FROM fact_attendance WHERE Term IN (SELECT DISTINCT TRIM(StudyPeriod) FROM good)",
        "insert": """INSERT INTO fact_attendance (StudentId, Term, AttendancePct, LoadId)
                     SELECT Sid, TRIM(StudyPeriod), CAST(NULLIF(TRIM(AttendancePct), '') AS REAL), :load
                     FROM good ORDER BY RowNo""",
    },
}


def connect(path=":memory:"):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    if not conn.execute("SELECT 1 FROM report_settings").fetchone():
        with conn:
            conn.execute("INSERT INTO report_settings VALUES (?, ?)", (CURRENT_TERM, AS_OF))
    return conn


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _blank_to_none(row):
    return {k: (None if v == "" else v) for k, v in row.items()}


def load_lms(conn, folder):
    """The LMS tables arrive already loaded by the pipeline; here they come from CSV."""
    for table in LMS_TABLES:
        with (Path(folder) / f"{table}.csv").open(encoding="utf-8", newline="") as f:
            rows = [_blank_to_none(r) for r in csv.DictReader(f)]
        cols = list(rows[0])
        with conn:
            conn.execute(f"DELETE FROM {table}")
            conn.executemany(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                             [tuple(r[c] for c in cols) for r in rows])


def export_type(path):
    name = Path(path).stem
    return next((k for k in EXPORTS if name.startswith(k)), None)


def _log(conn, path, digest, kind, status, message="", **counts):
    cur = conn.execute(
        """INSERT INTO load_log (FileName, FileHash, ExportType, Status, RowsRead, RowsLoaded,
                                 RowsIgnored, RowsRejected, Message, LoadedAt)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (Path(path).name, digest, kind, status, counts.get("read"), counts.get("loaded"),
         counts.get("ignored"), counts.get("rejected"), message, _now()))
    return cur.lastrowid


def load_export(conn, path):
    """Load one export file. Returns its load_log row as a dict."""
    path = Path(path)
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    kind = export_type(path)

    if kind is None:
        return _result(conn, _log(conn, path, digest, None, "FAILED", "unknown export type"))
    if conn.execute("SELECT 1 FROM load_log WHERE FileHash = ? AND Status = 'LOADED'", (digest,)).fetchone():
        return _result(conn, _log(conn, path, digest, kind, "SKIPPED", "same file already loaded"))

    stg, columns = EXPORTS[kind]
    rows = list(csv.DictReader(raw.decode("utf-8-sig").splitlines()))
    header = list(rows[0]) if rows else []
    missing = [c for c in columns if c not in header]
    if missing:
        return _result(conn, _log(conn, path, digest, kind, "FAILED", "missing columns: " + ", ".join(missing),
                                  read=len(rows)))

    proc = PROCEDURES[stg]
    with conn:  # one transaction: the trimester is replaced completely or not at all
        load = _log(conn, path, digest, kind, "LOADED", read=len(rows))
        cols = list(columns.values())
        conn.executemany(
            f"INSERT INTO {stg} (LoadId, RowNo, {', '.join(cols)}) VALUES (?, ?, {', '.join('?' * len(cols))})",
            [(load, i, *(r[h] for h in columns)) for i, r in enumerate(rows, start=1)])

        clean = CLEAN.format(stg=stg, key=proc["key"])
        bad = " OR ".join(f"({c})" for c, _ in proc["checks"])
        reason = "CASE " + " ".join(f"WHEN {c} THEN '{r}'" for c, r in proc["checks"]) + " END"
        conn.execute(f"""INSERT INTO rejected_rows (LoadId, RowNo, Reason, RowData)
                         {clean} SELECT :load, RowNo, {reason}, json_object({', '.join(f"'{c}', {c}" for c in cols)})
                         FROM k WHERE {bad}""", {"load": load})
        good = (f"{clean}, good AS (SELECT * FROM k WHERE Rn = 1 AND NOT ({bad}) "
                f"AND Sid NOT LIKE '{TEST_ACCOUNT_PREFIX}%')")
        conn.execute(f"{good} {proc['replace']}", {"load": load})
        conn.execute(f"{good} {proc['insert']}", {"load": load})

        rejected = conn.execute("SELECT COUNT(*) FROM rejected_rows WHERE LoadId = ?", (load,)).fetchone()[0]
        loaded = conn.execute(f"SELECT COUNT(*) FROM {proc['target']} WHERE LoadId = ?", (load,)).fetchone()[0]
        conn.execute("UPDATE load_log SET RowsLoaded = ?, RowsRejected = ?, RowsIgnored = ? WHERE LoadId = ?",
                     (loaded, rejected, len(rows) - loaded - rejected, load))
    return _result(conn, load)


def _result(conn, load_id):
    return dict(conn.execute("SELECT * FROM load_log WHERE LoadId = ?", (load_id,)).fetchone())


def load_inbox(conn, folder):
    return [load_export(conn, p) for p in sorted(Path(folder).glob("*.csv"))]


def build(path=":memory:", data=ROOT / "sample-data"):
    conn = connect(path)
    load_lms(conn, Path(data) / "lms")
    load_inbox(conn, Path(data) / "inbox")
    return conn


def read_model(conn):
    """What Power BI sees: the vw_ views, in the shape metrics.py and the pages use."""
    def rows(sql):
        return [dict(r) for r in conn.execute(sql)]
    return {
        "students": rows("SELECT StudentId, Course, Gender, BirthDate, Nationality, CohortTerm, AttendancePct "
                         "FROM vw_student ORDER BY StudentId"),
        "enrolments": rows("SELECT StudentId, SubjectCode, Term, Mark, Grade, CreditPoints, DaysSinceLastAccess "
                           "FROM vw_enrolment ORDER BY TermKey, Seq"),
        "assignments": rows("SELECT AssignId, SubjectCode, Term, Type, DueDate, CutoffDate, GradeMax "
                            "FROM vw_assignment ORDER BY AssignId"),
        "submissions": rows("SELECT StudentId, AssignId, SubjectCode, Status, DaysLate, GradingStatus "
                            "FROM vw_submission ORDER BY RowId"),
        "survey": rows("SELECT ResponseId, Term, SubjectCode, Category, QuestionNo, Question, Answer "
                       "FROM vw_survey_answer ORDER BY RowId"),
    }


def summary(conn):
    return {"log": [dict(r) for r in conn.execute(
                "SELECT FileName, Status, RowsRead, RowsLoaded, RowsIgnored, RowsRejected, Message FROM load_log")],
            "rejected": [dict(r) for r in conn.execute("SELECT LoadId, RowNo, Reason, RowData FROM rejected_rows")]}
