import csv
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import metrics as m  # noqa: E402
import warehouse as w  # noqa: E402
from generate_data import generate, to_typed  # noqa: E402

INBOX = ROOT / "sample-data" / "inbox"
RESULTS = INBOX / "subject_results_T2_2026.csv"
STUDENTS = INBOX / "student_list_T2_2026.csv"


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


class WarehouseTests(unittest.TestCase):

    def setUp(self):
        self.conn = w.build()
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.tmp)

    def write_copy(self, source, name, edit=None, drop_column=None):
        with source.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        if edit:
            edit(rows)
        cols = [c for c in rows[0] if c != drop_column]
        path = self.tmp / name
        with path.open("w", encoding="utf-8", newline="") as f:
            out = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            out.writeheader()
            out.writerows(rows)
        return path

    def current(self, t):
        rows = [e for e in t["enrolments"] if e["Term"] == w.CURRENT_TERM]
        ids = {e["StudentId"] for e in rows}
        return [s for s in t["students"] if s["StudentId"] in ids], rows

    def test_views_give_back_exactly_the_generated_data(self):
        self.assertEqual(w.read_model(self.conn), to_typed(generate()))

    def test_loading_the_same_files_again_changes_nothing(self):
        before = {t: count(self.conn, t) for t in ("dim_student", "fact_result", "fact_attendance")}
        statuses = [r["Status"] for r in w.load_inbox(self.conn, INBOX)]
        self.assertEqual(statuses, ["SKIPPED"] * len(list(INBOX.glob("*.csv"))))
        self.assertEqual({t: count(self.conn, t) for t in before}, before)

    def test_file_with_a_missing_column_is_refused_and_nothing_changes(self):
        before = count(self.conn, "fact_result")
        r = w.load_export(self.conn, self.write_copy(RESULTS, "subject_results_T2_2026_bad.csv", drop_column="Grade"))
        self.assertEqual(r["Status"], "FAILED")
        self.assertIn("Grade", r["Message"])
        self.assertEqual(count(self.conn, "fact_result"), before)

    def test_test_accounts_repeats_and_bad_rows_are_kept_out(self):
        log = {r["FileName"]: r for r in w.summary(self.conn)["log"]}["subject_results_T2_2026.csv"]
        self.assertEqual((log["RowsRead"], log["RowsLoaded"], log["RowsIgnored"], log["RowsRejected"]),
                         (669, 663, 5, 1))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM fact_result WHERE StudentId LIKE 'TEST%' "
                                           "OR SubjectCode <> UPPER(TRIM(SubjectCode))").fetchone()[0], 0)
        reasons = [r["Reason"] for r in w.summary(self.conn)["rejected"]]
        self.assertEqual(reasons, ["missing student ID"])

    def test_corrected_export_replaces_the_trimester_instead_of_adding(self):
        first = self.conn.execute("SELECT StudentId, SubjectCode FROM fact_result WHERE Term = 'T2 2026' "
                                  "ORDER BY Seq LIMIT 1").fetchone()
        other_terms = count(self.conn, "fact_result") - self.conn.execute(
            "SELECT COUNT(*) FROM fact_result WHERE Term = 'T2 2026'").fetchone()[0]

        def fix_mark(rows):
            for r in rows:
                if (r["Student ID"], r["Unit Code"]) == (first["StudentId"], first["SubjectCode"]):
                    r["Mark"], r["Grade"] = "77", "D"
            rows.append({"Student ID": "STU00001", "Unit Code": "DAT401", "Study Period": "T2 2026", "Mark": "abc",
                         "Grade": "", "Credit Points": "6"})
            rows.append({"Student ID": "STU00001", "Unit Code": "DAT402", "Study Period": "T2 2026", "Mark": "",
                         "Grade": "XX", "Credit Points": "6"})

        before = count(self.conn, "fact_result")
        r = w.load_export(self.conn, self.write_copy(RESULTS, "subject_results_T2_2026_v2.csv", edit=fix_mark))
        self.assertEqual(r["Status"], "LOADED")
        self.assertEqual(count(self.conn, "fact_result"), before)
        mark = self.conn.execute("SELECT Mark, Grade FROM fact_result WHERE StudentId = ? AND SubjectCode = ? "
                                 "AND Term = 'T2 2026'", (first["StudentId"], first["SubjectCode"])).fetchone()
        self.assertEqual(tuple(mark), (77, "D"))
        self.assertEqual(r["RowsRejected"], 3)  # the missing-ID row, the text mark and the unknown grade
        self.assertEqual(count(self.conn, "fact_result") - self.conn.execute(
            "SELECT COUNT(*) FROM fact_result WHERE Term = 'T2 2026'").fetchone()[0], other_terms)

    def test_dates_are_read_day_first_and_impossible_dates_rejected(self):
        def edit(rows):
            rows[:] = [dict(rows[0], **{"Student ID": "STU90001", "Date of Birth": "03/07/2001"}),
                       dict(rows[0], **{"Student ID": "STU90002", "Date of Birth": "31/02/2001"}),
                       dict(rows[0], **{"Student ID": "STU90003", "Date of Birth": "2001-07-03"})]
        r = w.load_export(self.conn, self.write_copy(STUDENTS, "student_list_extra.csv", edit=edit))
        self.assertEqual((r["RowsLoaded"], r["RowsRejected"]), (1, 2))
        dob = self.conn.execute("SELECT BirthDate FROM dim_student WHERE StudentId = 'STU90001'").fetchone()[0]
        self.assertEqual(dob, "2001-07-03")

    def test_sql_risk_view_matches_the_python_rules(self):
        students, enrolments = self.current(w.read_model(self.conn))
        py = m.student_risk(students, enrolments)
        for row in self.conn.execute("SELECT * FROM vw_student_risk"):
            r = py[row["StudentId"]]
            self.assertEqual((row["AttendanceFlag"], row["GradeFlag"], row["LoginFlag"]), r["flags"])
            self.assertEqual(row["RiskTier"], r["tier"])
        self.assertEqual(count(self.conn, "vw_student_risk"), len(py))

    def test_sql_bands_segments_and_gaps_match_the_python_rules(self):
        for row in self.conn.execute("SELECT Term, Mark, Grade, DaysSinceLastAccess, GradeBand, EngagementSegment "
                                     "FROM vw_enrolment"):
            self.assertEqual(row["GradeBand"], m.result_grade(row["Mark"], row["Grade"]))
            expected = m.engagement_segment(row["DaysSinceLastAccess"]) if row["Term"] == w.CURRENT_TERM else None
            self.assertEqual(row["EngagementSegment"], expected)
        gaps = self.conn.execute("SELECT SUM(CutoffMissing), SUM(ZeroGradeMax), SUM(DueDateMissing), COUNT(*) "
                                 "FROM vw_assignment").fetchone()
        g = m.config_gaps(w.read_model(self.conn)["assignments"])
        self.assertEqual(tuple(gaps), (g["cutoff_missing"], g["zero_grade_max"], g["due_date_missing"],
                                       g["assignments"]))

    def test_sql_age_terms_and_eftsl_match_the_python_rules(self):
        for row in self.conn.execute("SELECT BirthDate, CohortTerm, AgeAtStart, AgeGroup FROM vw_student"):
            age = m.age_at(row["BirthDate"], m.term_start(row["CohortTerm"]))
            self.assertEqual((row["AgeAtStart"], row["AgeGroup"]), (age, m.age_group(age)))
        for row in self.conn.execute("SELECT e.Term, s.CohortTerm, e.TermsSinceStart, e.TermKey, e.CreditPoints, "
                                     "e.EFTSL FROM vw_enrolment e JOIN vw_student s USING (StudentId)"):
            self.assertEqual(row["TermsSinceStart"], m.terms_since(row["CohortTerm"], row["Term"]))
            self.assertEqual(row["TermKey"], m.term_key(row["Term"]))
            self.assertAlmostEqual(row["EFTSL"], m.eftsl(row["CreditPoints"]))


if __name__ == "__main__":
    unittest.main()
