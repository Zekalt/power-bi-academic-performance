import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import metrics as m  # noqa: E402
from generate_data import generate, to_typed  # noqa: E402


def enr(sid, subj, mark=None, days=None):
    return {"StudentId": sid, "SubjectCode": subj, "Mark": mark, "DaysSinceLastAccess": days}


class RiskTests(unittest.TestCase):

    def test_flag_boundaries(self):
        self.assertEqual([m.attendance_flag(x) for x in (69.9, 70, 79.9, 80, None)], [3, 2, 2, 0, 0])
        self.assertEqual([m.grade_flag(x) for x in (49, 50, 64, 65, None)], [3, 2, 2, 0, 0])
        self.assertEqual([m.login_flag(x) for x in (None, 31, 30, 8, 7, 0)], [3, 3, 2, 2, 0, 0])

    def test_tiers(self):
        self.assertEqual([m.risk_tier(x) for x in (9, 7, 6, 3, 2, 0)],
                         ["AT RISK", "AT RISK", "MEDIUM RISK", "MEDIUM RISK", "LOW RISK", "LOW RISK"])

    def test_one_high_flag_alone_is_not_at_risk(self):
        students = [{"StudentId": "A", "AttendancePct": 50}]
        r = m.student_risk(students, [enr("A", "X", 80, 2)])["A"]
        self.assertEqual((r["score"], r["tier"]), (3, "MEDIUM RISK"))

    def test_login_uses_most_recent_access_across_subjects(self):
        students = [{"StudentId": "A", "AttendancePct": 90}]
        r = m.student_risk(students, [enr("A", "X", 80, 40), enr("A", "Y", 80, 3)])["A"]
        self.assertEqual(r["flags"][2], 0)

    def test_grade_flag_uses_worst_subject_and_ignores_ungraded(self):
        students = [{"StudentId": "A", "AttendancePct": 90}]
        r = m.student_risk(students, [enr("A", "X", 90, 1), enr("A", "Y", 55, 1), enr("A", "Z", None, 1)])["A"]
        self.assertEqual(r["flags"][1], 2)


class EngagementTests(unittest.TestCase):

    def test_segments(self):
        self.assertEqual([m.engagement_segment(d) for d in (None, 0, 7, 8, 14, 15, 30, 31)],
                         ["Never accessed", "Active", "Active", "Slipping", "Slipping", "At risk", "At risk", "Disengaged"])

    def test_student_counted_once_for_needs_contact(self):
        rows = [enr("A", "X", days=40), enr("A", "Y", days=None), enr("B", "X", days=1)]
        s = m.engagement_summary(rows)
        self.assertEqual(s["needs_contact_students"], 1)
        self.assertEqual(s["active_students"], 1)

    def test_units_below_threshold_is_unit_grain(self):
        rows = [enr(str(i), "X", days=1) for i in range(9)] + [enr("z", "X", days=20)]   # 90% active
        rows += [enr(str(i), "Y", days=1) for i in range(8)] + [enr("y", "Y", days=20), enr("w", "Y")]  # 80%
        self.assertEqual(m.engagement_summary(rows)["units_below_threshold"], ["Y"])


class AssessmentTests(unittest.TestCase):

    def test_timing_buckets(self):
        self.assertEqual([m.timing_bucket(d) for d in (-9, -3, 0, 1, 3, 10, None)],
                         [">=7d early", "1-7d early", "<1d early", "<1d late", "1-7d late", ">=7d late", None])

    def test_released_counts_as_graded_only_when_asked(self):
        subs = [{"Status": "submitted", "DaysLate": 0, "GradingStatus": g} for g in ("graded", "released", "notgraded")]
        subs.append({"Status": "new", "DaysLate": None, "GradingStatus": "notgraded"})
        with_rel = m.assessment_funnel(subs, True)
        without = m.assessment_funnel(subs, False)
        self.assertEqual((with_rel["due"], with_rel["submitted"], with_rel["graded"]), (4, 3, 2))
        self.assertEqual(without["graded"], 1)

    def test_funnel_is_monotonic_on_synthetic_data(self):
        t = to_typed(generate())
        f = m.assessment_funnel(t["submissions"])
        self.assertTrue(f["due"] >= f["submitted"] >= f["on_time"])
        self.assertTrue(f["submitted"] >= f["graded"])


class DataQualityTests(unittest.TestCase):

    def test_config_gaps_found(self):
        t = to_typed(generate())
        g = m.config_gaps(t["assignments"])
        self.assertEqual(g["assignments"], len(t["assignments"]))
        self.assertGreater(g["cutoff_missing"], 0)
        self.assertEqual(g["cutoff_missing"], sum(1 for a in t["assignments"] if a["CutoffDate"] is None))

    def test_every_current_student_scored_once(self):
        t = to_typed(generate())
        current = [e for e in t["enrolments"] if e["Term"] == "T2 2026"]
        students = [s for s in t["students"] if s["StudentId"] in {e["StudentId"] for e in current}]
        risk = m.student_risk(students, current)
        self.assertEqual(len(risk), len(students))
        self.assertTrue(all(0 <= r["score"] <= 9 for r in risk.values()))


class GradeAndSurveyTests(unittest.TestCase):
    def test_grade_band_boundaries(self):
        self.assertEqual([m.grade_band(x) for x in (85, 84, 75, 74, 65, 64, 50, 49, None)],
                         ["HD", "D", "D", "CR", "CR", "P", "P", "F", "Not graded"])

    def test_af_and_ww_come_from_the_grade(self):
        self.assertEqual([m.result_grade(None, g) for g in ("AF", "WW", None)], ["AF", "WW", "Not graded"])
        self.assertEqual(m.result_grade(72, "CR"), "CR")

    def test_grade_rates_keep_af_out_of_the_progression_base(self):
        rows = [{"Mark": 90, "Grade": "HD"}, {"Mark": 55, "Grade": "P"}, {"Mark": 30, "Grade": "F"},
                {"Mark": None, "Grade": "WW"}, {"Mark": None, "Grade": "AF"}, {"Mark": None, "Grade": None}]
        r = m.grade_rates(rows)
        self.assertEqual((r["progression"], r["fail"], r["withdrawal"]), (2 / 4, 1 / 4, 1 / 4))
        self.assertEqual(r["af"], 1 / 5)
        self.assertEqual((r["graded"], r["not_graded"]), (5, 1))

    def test_survey_score_and_sentiment(self):
        self.assertEqual([m.survey_score(a) for a in (1, 2, 3, 4, 5)], [0, 25, 50, 75, 100])
        self.assertEqual([m.survey_sentiment(a) for a in (2, 3, 4)], ["Negative", "Neutral", "Positive"])

    def test_generated_survey_is_anonymous(self):
        t = generate()
        self.assertNotIn("StudentId", t["survey"][0])
        self.assertTrue(all(1 <= r["Answer"] <= 5 for r in t["survey"]))


class TermAgeLoadTests(unittest.TestCase):

    def test_terms_sort_and_count_from_the_cohort(self):
        self.assertEqual(m.term_key("T2 2026"), 20262)
        self.assertEqual([m.terms_since("T2 2025", t) for t in ("T2 2025", "T3 2025", "T1 2026", "T2 2026")],
                         [0, 1, 2, 3])

    def test_age_is_taken_on_the_day_and_grouped(self):
        self.assertEqual(m.age_at("2001-07-02", "2026-07-01"), 24)
        self.assertEqual(m.age_at("2001-07-01", "2026-07-01"), 25)
        self.assertEqual([m.age_group(a) for a in (19, 20, 24, 25, 34, 39, 40)],
                         ["<20", "20-24", "20-24", "25-29", "30-34", "35-39", "40+"])

    def test_eftsl(self):
        self.assertEqual((m.eftsl(6), m.eftsl(12), m.eftsl(48)), (0.125, 0.25, 1.0))


if __name__ == "__main__":
    unittest.main()
