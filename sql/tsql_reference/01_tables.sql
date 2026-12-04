-- SQL Server version of the warehouse layers. Reference only: this file has not
-- been run in this repository; sql/schema_sqlite.sql is what the demo and tests use.

CREATE SCHEMA stg;
GO
CREATE SCHEMA model;
GO
CREATE SCHEMA rpt;     -- views for Power BI; the report's SQL login can read only this schema
GO
CREATE SCHEMA etl;
GO

CREATE TABLE etl.LoadLog (
    LoadId        INT IDENTITY PRIMARY KEY,
    FileName      NVARCHAR(260) NOT NULL,
    FileHash      CHAR(64)      NOT NULL,
    ExportType    NVARCHAR(50)  NULL,
    Status        VARCHAR(10)   NOT NULL,       -- LOADED / SKIPPED / FAILED
    RowsRead      INT NULL,
    RowsLoaded    INT NULL,
    RowsIgnored   INT NULL,
    RowsRejected  INT NULL,
    Message       NVARCHAR(4000) NULL,
    LoadedAt      DATETIME2(0)  NOT NULL DEFAULT SYSDATETIME()
);
CREATE INDEX IX_LoadLog_Hash ON etl.LoadLog (FileHash, Status);

CREATE TABLE etl.RejectedRows (
    LoadId   INT NOT NULL REFERENCES etl.LoadLog (LoadId),
    RowNo    INT NOT NULL,
    Reason   NVARCHAR(200) NOT NULL,
    RowData  NVARCHAR(MAX) NOT NULL              -- the raw row as JSON
);

-- staging: the export as it arrived, everything as text
CREATE TABLE stg.SubjectResults (
    LoadId       INT NOT NULL,
    RowNo        INT NOT NULL,
    StudentID    NVARCHAR(50)  NULL,
    UnitCode     NVARCHAR(50)  NULL,
    StudyPeriod  NVARCHAR(50)  NULL,
    Mark         NVARCHAR(50)  NULL,
    Grade        NVARCHAR(10)  NULL,
    CreditPoints NVARCHAR(10)  NULL
);
-- stg.StudentList and stg.Attendance follow the same pattern

CREATE TABLE etl.ReportSettings (
    CurrentTerm  NVARCHAR(10) NOT NULL,          -- the trimester the operational pages show
    AsOfDate     DATE NOT NULL
);

CREATE TABLE model.DimStudent (
    StudentId    NVARCHAR(20) PRIMARY KEY,
    Course       NVARCHAR(20) NOT NULL,
    Gender       NVARCHAR(10) NULL,
    BirthDate    DATE NULL,                      -- read from dd/mm/yyyy with TRY_CONVERT(DATE, x, 103)
    Nationality  NVARCHAR(100) NULL,
    CohortTerm   NVARCHAR(10) NOT NULL,          -- commencement period
    LoadId       INT NOT NULL
);

CREATE TABLE model.FactResult (
    Seq          INT IDENTITY PRIMARY KEY,
    StudentId    NVARCHAR(20) NOT NULL,
    SubjectCode  NVARCHAR(20) NOT NULL,
    Term         NVARCHAR(10) NOT NULL,
    Mark         DECIMAL(5, 2) NULL,             -- NULL = not graded yet, or AF / WW
    Grade        NVARCHAR(10) NULL,              -- HD D CR P F AF WW
    CreditPoints INT NOT NULL,
    LoadId       INT NOT NULL,
    CONSTRAINT UQ_FactResult UNIQUE (StudentId, SubjectCode, Term)
);

CREATE TABLE model.FactAttendance (
    StudentId      NVARCHAR(20) NOT NULL,
    Term           NVARCHAR(10) NOT NULL,
    AttendancePct  DECIMAL(5, 2) NULL,
    LoadId         INT NOT NULL,
    CONSTRAINT PK_FactAttendance PRIMARY KEY (StudentId, Term)
);

-- lms.* tables come from the LMS pipeline (see the moodle-data-integration-automation repo)
