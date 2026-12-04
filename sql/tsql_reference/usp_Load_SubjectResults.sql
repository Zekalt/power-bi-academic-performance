-- Cleans one staged subject-results export and replaces that trimester in the model.
-- The loader has already checked the columns, skipped repeat files, written the
-- rows to stg.SubjectResults and opened the etl.LoadLog row.
-- Reference only: not run in this repository (src/warehouse.py does the same in SQLite).

CREATE OR ALTER PROCEDURE etl.usp_Load_SubjectResults
    @LoadId INT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @TestPrefix NVARCHAR(10) = N'TEST', @read INT, @loaded INT, @rejected INT;

    SELECT  s.RowNo,
            UPPER(LTRIM(RTRIM(ISNULL(s.StudentID, N''))))  AS StudentId,
            UPPER(LTRIM(RTRIM(ISNULL(s.UnitCode, N''))))   AS SubjectCode,
            LTRIM(RTRIM(s.StudyPeriod))                    AS Term,
            NULLIF(LTRIM(RTRIM(s.Mark)), N'')              AS MarkText,
            NULLIF(UPPER(LTRIM(RTRIM(s.Grade))), N'')      AS Grade,
            TRY_CAST(LTRIM(RTRIM(s.CreditPoints)) AS INT)  AS CreditPoints,
            s.StudentID AS RawStudentID, s.UnitCode AS RawUnitCode,
            s.StudyPeriod AS RawStudyPeriod, s.Mark AS RawMark, s.Grade AS RawGrade,
            CAST(NULL AS NVARCHAR(200))                    AS Reason,
            CAST(NULL AS INT)                              AS Rn
    INTO    #rows
    FROM    stg.SubjectResults s
    WHERE   s.LoadId = @LoadId;

    UPDATE #rows SET Reason =
        CASE WHEN StudentId = N''   THEN N'missing student ID'
             WHEN SubjectCode = N'' THEN N'missing unit code'
             WHEN Term NOT LIKE N'T[1-3] [0-9][0-9][0-9][0-9]' THEN N'unknown study period'
             WHEN MarkText IS NOT NULL AND (TRY_CAST(MarkText AS DECIMAL(5, 2)) IS NULL
                  OR TRY_CAST(MarkText AS DECIMAL(5, 2)) NOT BETWEEN 0 AND 100)
                  THEN N'mark is not a number from 0 to 100'
             WHEN Grade IS NOT NULL AND Grade NOT IN (N'HD', N'D', N'CR', N'P', N'F', N'AF', N'WW')
                  THEN N'unknown grade'
             WHEN CreditPoints IS NULL THEN N'credit points are not a whole number'
        END;

    -- first occurrence wins when the export repeats a row
    WITH k AS (SELECT Rn, ROW_NUMBER() OVER (PARTITION BY StudentId, SubjectCode, Term ORDER BY RowNo) AS n
               FROM #rows)
    UPDATE k SET Rn = n;

    BEGIN TRANSACTION;

        INSERT INTO etl.RejectedRows (LoadId, RowNo, Reason, RowData)
        SELECT @LoadId, RowNo, Reason,
               (SELECT RawStudentID AS StudentID, RawUnitCode AS UnitCode, RawStudyPeriod AS StudyPeriod,
                       RawMark AS Mark, RawGrade AS Grade FOR JSON PATH, WITHOUT_ARRAY_WRAPPER)
        FROM   #rows
        WHERE  Reason IS NOT NULL;

        -- the export holds the whole trimester, so replace it rather than append to it
        DELETE f
        FROM   model.FactResult f
        WHERE  f.Term IN (SELECT DISTINCT Term FROM #rows WHERE Reason IS NULL);

        INSERT INTO model.FactResult (StudentId, SubjectCode, Term, Mark, Grade, CreditPoints, LoadId)
        SELECT StudentId, SubjectCode, Term, TRY_CAST(MarkText AS DECIMAL(5, 2)), Grade, CreditPoints, @LoadId
        FROM   #rows
        WHERE  Reason IS NULL AND Rn = 1 AND StudentId NOT LIKE @TestPrefix + N'%'
        ORDER  BY RowNo;

        SET @loaded = @@ROWCOUNT;
        SELECT @read = COUNT(*), @rejected = COUNT(Reason) FROM #rows;

        UPDATE etl.LoadLog
        SET    RowsRead = @read, RowsLoaded = @loaded, RowsRejected = @rejected,
               RowsIgnored = @read - @loaded - @rejected
        WHERE  LoadId = @LoadId;

    COMMIT;
END;
