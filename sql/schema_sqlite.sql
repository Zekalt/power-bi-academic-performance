-- Demo warehouse (SQLite). Same layers as the SQL Server design in tsql_reference/:
--   lms_   tables the LMS pipeline has already loaded
--   stg_   student-system exports exactly as they arrived, all text
--   dim_ / fact_   cleaned model, rebuilt per trimester by the load procedures
--   vw_    the only objects Power BI reads; the business rules live here
--   load_log, rejected_rows   what happened to every file and every bad row

-- ---------------------------------------------------------------- LMS (from the pipeline)
CREATE TABLE IF NOT EXISTS lms_activity (
    StudentId            TEXT NOT NULL,
    SubjectCode          TEXT NOT NULL,
    Term                 TEXT NOT NULL,
    DaysSinceLastAccess  INTEGER,          -- NULL = never accessed
    PRIMARY KEY (StudentId, SubjectCode, Term)
);

CREATE TABLE IF NOT EXISTS lms_assignments (
    AssignId     INTEGER PRIMARY KEY,
    SubjectCode  TEXT NOT NULL,
    Term         TEXT NOT NULL,
    Type         TEXT NOT NULL,      -- assign / quiz
    DueDate      TEXT,
    CutoffDate   TEXT,
    GradeMax     INTEGER
);

CREATE TABLE IF NOT EXISTS lms_submissions (
    StudentId      TEXT NOT NULL,
    AssignId       INTEGER NOT NULL,
    SubjectCode    TEXT NOT NULL,
    Status         TEXT NOT NULL,
    DaysLate       REAL,             -- negative = early, NULL = not submitted
    GradingStatus  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lms_survey (              -- anonymous: no student id
    ResponseId   INTEGER NOT NULL,
    Term         TEXT NOT NULL,
    SubjectCode  TEXT NOT NULL,
    Category     TEXT NOT NULL,
    QuestionNo   INTEGER NOT NULL,
    Question     TEXT NOT NULL,
    Answer       INTEGER NOT NULL
);

-- ---------------------------------------------------------------- load control
CREATE TABLE IF NOT EXISTS report_settings (
    CurrentTerm  TEXT NOT NULL,      -- the trimester the operational pages show
    AsOfDate     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS load_log (
    LoadId        INTEGER PRIMARY KEY AUTOINCREMENT,
    FileName      TEXT NOT NULL,
    FileHash      TEXT NOT NULL,
    ExportType    TEXT,
    Status        TEXT NOT NULL,     -- LOADED / SKIPPED / FAILED
    RowsRead      INTEGER,
    RowsLoaded    INTEGER,
    RowsIgnored   INTEGER,           -- test accounts and repeated rows
    RowsRejected  INTEGER,
    Message       TEXT,
    LoadedAt      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rejected_rows (
    LoadId   INTEGER NOT NULL,
    RowNo    INTEGER NOT NULL,
    Reason   TEXT NOT NULL,
    RowData  TEXT NOT NULL
);

-- ---------------------------------------------------------------- staging (raw text)
CREATE TABLE IF NOT EXISTS stg_student_list (
    LoadId INTEGER NOT NULL, RowNo INTEGER NOT NULL,
    StudentID TEXT, CourseCode TEXT, Gender TEXT, BirthDate TEXT, Nationality TEXT, CommencementPeriod TEXT
);

CREATE TABLE IF NOT EXISTS stg_subject_results (
    LoadId INTEGER NOT NULL, RowNo INTEGER NOT NULL,
    StudentID TEXT, UnitCode TEXT, StudyPeriod TEXT, Mark TEXT, Grade TEXT, CreditPoints TEXT
);

CREATE TABLE IF NOT EXISTS stg_attendance (
    LoadId INTEGER NOT NULL, RowNo INTEGER NOT NULL,
    StudentID TEXT, StudyPeriod TEXT, AttendancePct TEXT
);

-- ---------------------------------------------------------------- model
CREATE TABLE IF NOT EXISTS dim_student (
    StudentId    TEXT PRIMARY KEY,
    Course       TEXT NOT NULL,
    Gender       TEXT,
    BirthDate    TEXT,                -- ISO date
    Nationality  TEXT,
    CohortTerm   TEXT NOT NULL,       -- first trimester of the course
    LoadId       INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_result (
    Seq          INTEGER PRIMARY KEY AUTOINCREMENT,   -- keeps the export's row order
    StudentId    TEXT NOT NULL,
    SubjectCode  TEXT NOT NULL,
    Term         TEXT NOT NULL,
    Mark         INTEGER,                             -- NULL = not graded yet, or AF / WW
    Grade        TEXT,                                -- HD D CR P F AF WW, NULL = not graded yet
    CreditPoints INTEGER NOT NULL,
    LoadId       INTEGER NOT NULL,
    UNIQUE (StudentId, SubjectCode, Term)
);

CREATE TABLE IF NOT EXISTS fact_attendance (
    StudentId      TEXT NOT NULL,
    Term           TEXT NOT NULL,
    AttendancePct  REAL,
    LoadId         INTEGER NOT NULL,
    PRIMARY KEY (StudentId, Term)
);

-- ---------------------------------------------------------------- views for Power BI
-- every trimester in the data, in time order, with its start date
CREATE VIEW IF NOT EXISTS vw_term AS
SELECT Term,
       CAST(substr(Term, 4) AS INTEGER) * 10 + CAST(substr(Term, 2, 1) AS INTEGER) AS TermKey,
       substr(Term, 4) || CASE substr(Term, 1, 2) WHEN 'T1' THEN '-03-01' WHEN 'T2' THEN '-07-01'
                                                  ELSE '-11-01' END AS TermStart
FROM (SELECT DISTINCT Term FROM fact_result);

-- one row per student; age is taken at the start of the course
CREATE VIEW IF NOT EXISTS vw_student AS
WITH s AS (
    SELECT d.*, substr(CohortTerm, 4) || CASE substr(CohortTerm, 1, 2) WHEN 'T1' THEN '-03-01'
                WHEN 'T2' THEN '-07-01' ELSE '-11-01' END AS CohortStart
    FROM dim_student d
), a AS (
    SELECT s.*, CAST(substr(CohortStart, 1, 4) AS INTEGER) - CAST(substr(BirthDate, 1, 4) AS INTEGER)
                - (substr(CohortStart, 6) < substr(BirthDate, 6)) AS AgeAtStart
    FROM s
)
SELECT a.StudentId, a.Course, a.Gender, a.BirthDate, a.Nationality, a.CohortTerm, a.AgeAtStart,
       CASE WHEN AgeAtStart < 20 THEN '<20' WHEN AgeAtStart <= 24 THEN '20-24'
            WHEN AgeAtStart <= 29 THEN '25-29' WHEN AgeAtStart <= 34 THEN '30-34'
            WHEN AgeAtStart <= 39 THEN '35-39' ELSE '40+' END AS AgeGroup,
       t.AttendancePct
FROM a
LEFT JOIN fact_attendance t ON t.StudentId = a.StudentId
                           AND t.Term = (SELECT CurrentTerm FROM report_settings);

-- one row per student per subject per trimester: the result from the student system,
-- the LMS last access for the current trimester, load in EFTSL, and T+n since the cohort started
CREATE VIEW IF NOT EXISTS vw_enrolment AS
SELECT r.Seq, r.StudentId, r.SubjectCode, r.Term, t.TermKey, r.Mark, r.Grade, r.CreditPoints,
       r.CreditPoints / 48.0 AS EFTSL,
       (t.TermKey / 10 - c.TermKey / 10) * 3 + (t.TermKey % 10 - c.TermKey % 10) AS TermsSinceStart,
       a.DaysSinceLastAccess,
       CASE WHEN r.Grade IN ('AF', 'WW') THEN r.Grade
            WHEN r.Mark IS NULL THEN 'Not graded'
            WHEN r.Mark >= 85 THEN 'HD' WHEN r.Mark >= 75 THEN 'D'
            WHEN r.Mark >= 65 THEN 'CR' WHEN r.Mark >= 50 THEN 'P' ELSE 'F' END AS GradeBand,
       CASE WHEN r.Term <> (SELECT CurrentTerm FROM report_settings) THEN NULL
            WHEN a.DaysSinceLastAccess IS NULL THEN 'Never accessed'
            WHEN a.DaysSinceLastAccess <= 7  THEN 'Active'
            WHEN a.DaysSinceLastAccess <= 14 THEN 'Slipping'
            WHEN a.DaysSinceLastAccess <= 30 THEN 'At risk'
            ELSE 'Disengaged' END AS EngagementSegment
FROM fact_result r
JOIN vw_term t ON t.Term = r.Term
LEFT JOIN dim_student s ON s.StudentId = r.StudentId
LEFT JOIN vw_term c ON c.Term = s.CohortTerm
LEFT JOIN lms_activity a
       ON a.StudentId = r.StudentId AND a.SubjectCode = r.SubjectCode AND a.Term = r.Term;

-- risk score 0-9 for students in the current trimester: attendance, weakest graded subject,
-- most recent LMS access across all subjects
CREATE VIEW IF NOT EXISTS vw_student_risk AS
WITH cur AS (SELECT * FROM vw_enrolment WHERE Term = (SELECT CurrentTerm FROM report_settings)),
     g AS (SELECT StudentId, MIN(Mark) AS WorstMark FROM cur WHERE Mark IS NOT NULL GROUP BY StudentId),
     a AS (SELECT StudentId, MIN(DaysSinceLastAccess) AS RecentDays FROM cur GROUP BY StudentId),
     f AS (SELECT s.StudentId,
                  CASE WHEN s.AttendancePct IS NULL THEN 0
                       WHEN s.AttendancePct < 70 THEN 3 WHEN s.AttendancePct < 80 THEN 2 ELSE 0 END AS AttendanceFlag,
                  CASE WHEN g.WorstMark IS NULL THEN 0
                       WHEN g.WorstMark < 50 THEN 3 WHEN g.WorstMark < 65 THEN 2 ELSE 0 END AS GradeFlag,
                  CASE WHEN a.RecentDays IS NULL THEN 3
                       WHEN a.RecentDays > 30 THEN 3 WHEN a.RecentDays > 7 THEN 2 ELSE 0 END AS LoginFlag
           FROM vw_student s
           JOIN (SELECT DISTINCT StudentId FROM cur) c ON c.StudentId = s.StudentId
           LEFT JOIN g ON g.StudentId = s.StudentId
           LEFT JOIN a ON a.StudentId = s.StudentId)
SELECT StudentId, AttendanceFlag, GradeFlag, LoginFlag,
       AttendanceFlag + GradeFlag + LoginFlag AS RiskScore,
       CASE WHEN AttendanceFlag + GradeFlag + LoginFlag >= 7 THEN 'AT RISK'
            WHEN AttendanceFlag + GradeFlag + LoginFlag >= 3 THEN 'MEDIUM RISK'
            ELSE 'LOW RISK' END AS RiskTier
FROM f;

CREATE VIEW IF NOT EXISTS vw_assignment AS
SELECT AssignId, SubjectCode, Term, Type, DueDate, CutoffDate, GradeMax,
       CASE WHEN CutoffDate IS NULL THEN 1 ELSE 0 END AS CutoffMissing,
       CASE WHEN GradeMax = 0 THEN 1 ELSE 0 END       AS ZeroGradeMax,
       CASE WHEN DueDate IS NULL THEN 1 ELSE 0 END    AS DueDateMissing
FROM lms_assignments;

CREATE VIEW IF NOT EXISTS vw_submission AS
SELECT rowid AS RowId, StudentId, AssignId, SubjectCode, Status, DaysLate, GradingStatus FROM lms_submissions;

CREATE VIEW IF NOT EXISTS vw_survey_answer AS
SELECT rowid AS RowId, ResponseId, Term, SubjectCode, Category, QuestionNo, Question, Answer,
       (Answer - 1) * 25 AS Score
FROM lms_survey;
