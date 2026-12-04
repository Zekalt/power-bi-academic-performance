"""Build the demo warehouse from sample-data/ and show what happened to each file.

Usage:  python src/run_demo.py            (writes academic_demo.db next to the repo)
"""

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import warehouse as w  # noqa: E402

DB = w.ROOT / "academic_demo.db"


def show_log(conn, title):
    print(title)
    for r in w.summary(conn)["log"]:
        n = {k: r[k] if r[k] is not None else "-" for k in ("RowsRead", "RowsLoaded", "RowsIgnored", "RowsRejected")}
        print(f"  {r['FileName']:<30} {r['Status']:<8} read {n['RowsRead']:>4}  loaded {n['RowsLoaded']:>4}  "
              f"ignored {n['RowsIgnored']:>2}  rejected {n['RowsRejected']}  {r['Message'] or ''}")


def main():
    DB.unlink(missing_ok=True)
    conn = w.build(DB)
    show_log(conn, "First load:")

    w.load_inbox(conn, w.ROOT / "sample-data" / "inbox")
    show_log(conn, "\nLoad log after loading the same inbox again (the repeats are SKIPPED, no new rows):")

    print("\nRejected rows:")
    for r in w.summary(conn)["rejected"]:
        print(f"  load {r['LoadId']} row {r['RowNo']}: {r['Reason']}  {r['RowData']}")

    print("\nWhat Power BI reads:")
    for view in ("vw_student", "vw_enrolment", "vw_student_risk", "vw_assignment", "vw_submission",
                 "vw_survey_answer"):
        print(f"  {view:<18} {conn.execute(f'SELECT COUNT(*) FROM {view}').fetchone()[0]:>5} rows")
    tiers = Counter(r[0] for r in conn.execute("SELECT RiskTier FROM vw_student_risk"))
    print("  risk tiers:", dict(sorted(tiers.items())))
    conn.close()
    print(f"\nDatabase written to {DB.name}")


if __name__ == "__main__":
    main()
