# Academic performance and early-warning dashboard

A nine-page Power BI report that brings enrolments, grades, surveys, attendance, LMS activity, assessment progress and student load together. It flags students who may need support.

*I built the original in 2026 as a data analyst at a Sydney higher-education provider. The report and its data are confidential, and I haven't quoted any of the institution's results here. The page images are exported from my real Power BI report. Before exporting, I pointed every query at anonymised copies of the sources (the student-system exports and the LMS database): student IDs, names, staff accounts, emails and comments are replaced, about 8% of students are removed and grades and survey counts are shifted, so no figure on these pages is real. The repo also has a generated dataset, a small SQL warehouse that loads it the way the real data arrives, the rules in SQL views, DAX and Power Query, and a tested Python version of the same rules.*

## Why it was needed

Academic leadership wanted one place to see how students were doing and who needed help. Grades, surveys, attendance and LMS activity each came from a separate export, and LMS login data couldn't be matched reliably to student records. Once the [LMS pipeline](https://github.com/Zekalt/moodle-data-integration-automation) was loading Moodle data into SQL, that gap closed, and login activity could finally be used.

## The pages

**Definitions.** Every metric on one page, with the shared red, amber and green colour scale.

**Enrolment.** Headcount for the trimester against the one before, new and continuing students, the course mix, students by subject and study load.

**Grade.** Progression, fail, AF (absent fail) and withdrawal rates, grade distribution, rates by age group and course, and the trend by intake cohort. AF is kept out of the progression base and gets its own rate, so a student who never sat the final work doesn't look the same as one who sat it and failed. Age is calculated at course start, not today, so historic reports don't drift.

**Survey.** The anonymous end-of-trimester survey scored 0 to 100, by category, subject, question and term, with 80 as the reference line.

**Attendance.** Attendance bands, by course, age group and gender, and the lowest attendance first.

**Risk.** Each student gets three flags, scored 0, 2 or 3:
- attendance: below 70% scores 3, below 80% scores 2
- their weakest subject mark: below 50 scores 3, below 65 scores 2
- days since they last logged in to the LMS: more than 30, or never, scores 3; more than 7 scores 2

A total of 7 or more means "at risk" and 3 or more means "medium". One bad signal on its own puts a student at medium, not at risk. That keeps the outreach list short enough to act on.

**Engagement.** Measured per subject, not per student, so someone active in one unit but absent from another is still picked up. The segments are Active (last access within 7 days), Slipping (within 14), At risk (within 30), Disengaged, and Never accessed. "Students needing contact" counts each student once, however many units they're flagged in. A separate count shows how many units have fewer than 85% of students active.

**Assessment.** A funnel from due, to submitted, to on time, to graded, how early or late work comes in, a follow-up table by subject, and checks on the LMS set-up.

**EFTSL.** Student load (48 credit points = 1.0 EFTSL) by trimester and course, a cohort matrix, how much of each cohort's first-trimester load is still there one, two or more trimesters later, and load by subject and result.

## Two definitions worth a closer look

- **What counts as graded.** Marks finalised through the LMS marking workflow show as `released`, not `graded`. A measure that only counts `graded` undercounts marked work, so the graded rate here counts both. I proposed the definition change for sign-off before it went into the report.
- **LMS set-up checks.** The report counts assignments with no cut-off date, a zero maximum grade or no due date. They affect late-work rules and the gradebook, so the list goes to the LMS team to fix at the source.

I documented every page's DAX and Power Query in a build guide for whoever maintains the report next.

## How the data gets in

The report doesn't open spreadsheets. Everything reaches it through SQL Server, from two directions:

- **LMS data** (logins, assignments, submissions and the survey) is loaded every day by the [LMS pipeline](https://github.com/Zekalt/moodle-data-integration-automation).
- **Student-system data** (the student list, subject results and attendance) arrives as exports. Each export is saved to one inbox folder, and a loader takes it from there:
  1. It checks the columns. A file with a missing column is refused and nothing changes.
  2. It skips a file that has already been loaded, by comparing a fingerprint of its content.
  3. It copies the file as it is into a staging table.
  4. It cleans the rows in SQL. Dates of birth come as dd/mm/yyyy text and are read day first (read month first, 3 July quietly becomes 7 March). Codes are trimmed and put in upper case, test accounts and repeated rows are dropped, and rows it can't use (no student ID, a mark that isn't a number, an unknown grade, an impossible date) go to a rejected-rows table with the reason.
  5. It writes the model inside one transaction. A results export replaces only the trimester it holds, so a corrected export replaces the old one instead of being added to it, and earlier trimesters stay as they were.

Every file gets a line in the load log: rows read, loaded, ignored and rejected.

```mermaid
flowchart LR
    LMS[(LMS)] -- daily pipeline --> L[lms tables]
    EXP[Student-system exports] --> IN[Inbox folder] --> LD{{Loader}}
    LD --> STG[stg tables<br/>raw text] --> M[dim and fact tables]
    LD --> LOG[(load log and<br/>rejected rows)]
    L --> V[vw_ views<br/>grade band, engagement, risk score, age, EFTSL]
    M --> V --> PBI[Power BI]
```

Power BI reads only the `vw_` views. The rules for grade bands, engagement segments, the risk score, age at course start, T+n and EFTSL live in those views, so the report and anything else that reads the data get the same answer. In the original report the LMS side already came through SQL and the student-system exports were read by Power Query. This repo builds the next step, where the exports go through SQL as well.

## What's in the repo

- `src/generate_data.py`: a made-up provider over ten trimesters (T2 2023 to T2 2026): 530 students in five courses joining in cohorts, their subject results (including AF and WW), and for the current trimester attendance, LMS activity, assessments (with set-up gaps planted on purpose) and submissions, plus an anonymous survey for every trimester. It writes the LMS tables to `sample-data/lms/` and the student-system exports, one results file per trimester, to `sample-data/inbox/`. The current exports carry test accounts, repeated rows, untidy codes and one bad row
- `sql/schema_sqlite.sql`: the warehouse layers (staging, model, views, load log) used by the demo
- `src/warehouse.py`: the loader; its load steps stand in for the stored procedures
- `sql/tsql_reference/`: the same tables, the subject-results load procedure and the report views in T-SQL
- `src/metrics.py`: risk flags and tiers, engagement segments, the assessment funnel (with and without `released`), timing buckets, the set-up checks, grade bands and rates, survey scores, age at course start, T+n and EFTSL
- `dax/measures.dax`: the same rules as DAX and Power Query
- `src/render_pages.py`: builds the demo warehouse, reads the views and draws the 9 pages from the generated data into `output/rendered_pages/`

## How the report looks

These are the pages of my Power BI report, exported to PDF after the refresh on anonymised data described above. Layout, visuals and DAX are unchanged; only the data behind them is fake. Click any page to see it full size.

![Academic Performance page](screenshots/03_grade.png)

All 9 pages:

<table>
<tr><td width="50%"><a href="screenshots/01_definitions.png"><img src="screenshots/01_definitions.png" alt="Definitions page"></a><br><b>Definitions.</b> Rules for every page and the shared colour scale.</td><td width="50%"><a href="screenshots/02_enrolment.png"><img src="screenshots/02_enrolment.png" alt="Enrolment page"></a><br><b>Enrolment.</b> Headcount against last trimester, course mix, students by subject and study load.</td></tr>
<tr><td width="50%"><a href="screenshots/03_grade.png"><img src="screenshots/03_grade.png" alt="Grade page"></a><br><b>Grade.</b> Progression, fail, AF and withdrawal rates, by age group, course and cohort.</td><td width="50%"><a href="screenshots/04_survey.png"><img src="screenshots/04_survey.png" alt="Survey page"></a><br><b>Survey.</b> Anonymous survey scored 0 to 100, by category, subject, question and term.</td></tr>
<tr><td width="50%"><a href="screenshots/05_attendance.png"><img src="screenshots/05_attendance.png" alt="Attendance page"></a><br><b>Attendance.</b> Attendance bands, by course, age group and gender, and the lowest first.</td><td width="50%"><a href="screenshots/06_risk.png"><img src="screenshots/06_risk.png" alt="Risk page"></a><br><b>Risk.</b> The 0 to 9 risk score, the tiers and the priority contact list.</td></tr>
<tr><td width="50%"><a href="screenshots/07_engagement.png"><img src="screenshots/07_engagement.png" alt="Engagement page"></a><br><b>Engagement.</b> The weakest units by engagement mix and who needs contact first.</td><td width="50%"><a href="screenshots/08_assessment.png"><img src="screenshots/08_assessment.png" alt="Assessment page"></a><br><b>Assessment.</b> Due to submitted to graded, timing, subject follow-up and LMS set-up gaps.</td></tr>
<tr><td width="50%"><a href="screenshots/09_eftsl.png"><img src="screenshots/09_eftsl.png" alt="EFTSL page"></a><br><b>EFTSL.</b> Student load by trimester and course, the cohort matrix and load retention.</td><td width="50%"></td></tr>
</table>

## Try it

You need Python 3.10 or later. Playwright is only needed to render the page images.

```bash
python src/generate_data.py      # writes sample-data/lms and sample-data/inbox
python src/run_demo.py           # loads them into academic_demo.db and prints the load log
python -m unittest discover -s tests -v

pip install -r requirements.txt && playwright install chromium
python src/render_pages.py
```

The 30 tests check every threshold boundary, the grain rules (per subject vs per student), the funnel, the set-up counts, grade bands, AF and WW rates, survey scoring, age at course start, T+n and EFTSL. They also check the warehouse:
- the views give back exactly the data that was generated
- loading the same files again adds nothing
- a file with a missing column is refused and changes nothing
- test accounts, repeated rows and bad rows stay out of the model
- dates of birth are read day first and impossible dates are rejected
- a corrected export replaces its trimester instead of adding to it, and other trimesters stay as they were
- the risk score, grade bands, engagement segments, age groups, T+n and EFTSL in SQL match the Python rules for every row

The T-SQL files haven't been run in this repo. The SQLite versions are the tested ones.

## Worth knowing

- The thresholds (70% and 80% attendance, marks of 50 and 65, 7 and 30 days, 85% active, 80 on the survey) are agreed business rules, not statistical findings.
- An assessment that isn't graded in the LMS may have been marked somewhere else. The funnel shows what the LMS knows, nothing more.
- An ungraded subject counts as neutral in the risk score, not as a fail.
