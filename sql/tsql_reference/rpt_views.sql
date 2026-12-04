-- The views Power BI reads. Reference only: not run in this repository;
-- the SQLite versions in sql/schema_sqlite.sql are tested against src/metrics.py.

CREATE OR ALTER VIEW rpt.vw_Enrolment AS
SELECT r.StudentId, r.SubjectCode, r.Term, r.Mark, r.Grade, r.CreditPoints,
       r.CreditPoints / 48.0 AS EFTSL, a.DaysSinceLastAccess,
       CASE WHEN r.Grade IN ('AF', 'WW') THEN r.Grade
            WHEN r.Mark IS NULL THEN 'Not graded'
            WHEN r.Mark >= 85 THEN 'HD' WHEN r.Mark >= 75 THEN 'D'
            WHEN r.Mark >= 65 THEN 'CR' WHEN r.Mark >= 50 THEN 'P' ELSE 'F' END AS GradeBand,
       CASE WHEN r.Term <> (SELECT CurrentTerm FROM etl.ReportSettings) THEN NULL
            WHEN a.DaysSinceLastAccess IS NULL THEN 'Never accessed'
            WHEN a.DaysSinceLastAccess <= 7  THEN 'Active'
            WHEN a.DaysSinceLastAccess <= 14 THEN 'Slipping'
            WHEN a.DaysSinceLastAccess <= 30 THEN 'At risk'
            ELSE 'Disengaged' END AS EngagementSegment
FROM model.FactResult r
LEFT JOIN lms.Activity a
       ON a.StudentId = r.StudentId AND a.SubjectCode = r.SubjectCode AND a.Term = r.Term;
GO

-- students enrolled in the current trimester; no attendance record counts as 0, never accessed as 3
CREATE OR ALTER VIEW rpt.vw_StudentRisk AS
WITH cur AS (SELECT * FROM rpt.vw_Enrolment WHERE Term = (SELECT CurrentTerm FROM etl.ReportSettings)),
     g AS (SELECT StudentId, MIN(Mark) AS WorstMark FROM cur WHERE Mark IS NOT NULL GROUP BY StudentId),
     a AS (SELECT StudentId, MIN(DaysSinceLastAccess) AS RecentDays FROM cur GROUP BY StudentId),
     f AS (SELECT s.StudentId,
                  CASE WHEN t.AttendancePct IS NULL THEN 0
                       WHEN t.AttendancePct < 70 THEN 3 WHEN t.AttendancePct < 80 THEN 2 ELSE 0 END AS AttendanceFlag,
                  CASE WHEN g.WorstMark IS NULL THEN 0
                       WHEN g.WorstMark < 50 THEN 3 WHEN g.WorstMark < 65 THEN 2 ELSE 0 END AS GradeFlag,
                  CASE WHEN a.RecentDays IS NULL THEN 3
                       WHEN a.RecentDays > 30 THEN 3 WHEN a.RecentDays > 7 THEN 2 ELSE 0 END AS LoginFlag
           FROM (SELECT DISTINCT StudentId FROM cur) s
           LEFT JOIN model.FactAttendance t
                  ON t.StudentId = s.StudentId AND t.Term = (SELECT CurrentTerm FROM etl.ReportSettings)
           LEFT JOIN g ON g.StudentId = s.StudentId
           LEFT JOIN a ON a.StudentId = s.StudentId)
SELECT StudentId, AttendanceFlag, GradeFlag, LoginFlag,
       AttendanceFlag + GradeFlag + LoginFlag AS RiskScore,
       CASE WHEN AttendanceFlag + GradeFlag + LoginFlag >= 7 THEN 'AT RISK'
            WHEN AttendanceFlag + GradeFlag + LoginFlag >= 3 THEN 'MEDIUM RISK'
            ELSE 'LOW RISK' END AS RiskTier
FROM f;
GO

-- Power BI's SQL login: read the views, nothing else
-- GRANT SELECT ON SCHEMA::rpt TO powerbi_reader;
