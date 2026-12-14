import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from openpyxl import load_workbook
from app.database import Database

FILE = "data/raw/Road Transport Data Q3 2024.xlsx"

COLUMNS = [
    1, 11, 22, 33, 44, 55, 66, 77,
    88, 99, 110, 121, 132, 143, 154, 165
]

SOURCE = "NBS Road Transport Statistics (FRSC)"

wb = load_workbook(FILE, data_only=True)
ws = wb.active

records = []

for col in COLUMNS:
    quarter = str(ws.cell(1, col).value).strip()

    for row in range(4, 41):
        state = ws.cell(row, col).value

        if not state:
            continue

        values = [
            ws.cell(row, col + offset).value
            for offset in range(1, 9)
        ]

        if not all(isinstance(v, (int, float)) for v in values):
            raise ValueError(
                f"Invalid data: {quarter}, {state}, {values}"
            )

        records.append((quarter, state, *values, SOURCE))

wb.close()

db = Database()
db.initialize()

with db.session() as conn:
    conn.executemany("""
        INSERT INTO quarterly_state_statistics (
            quarter, state, fatal_crashes, serious_crashes,
            minor_crashes, total_cases, number_injured,
            number_killed, total_casualty, people_involved,
            data_source
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(quarter, state) DO UPDATE SET
            fatal_crashes = excluded.fatal_crashes,
            serious_crashes = excluded.serious_crashes,
            minor_crashes = excluded.minor_crashes,
            total_cases = excluded.total_cases,
            number_injured = excluded.number_injured,
            number_killed = excluded.number_killed,
            total_casualty = excluded.total_casualty,
            people_involved = excluded.people_involved,
            data_source = excluded.data_source
    """, records)

    count = conn.execute(
        "SELECT COUNT(*) FROM quarterly_state_statistics"
    ).fetchone()[0]

    quarters = conn.execute(
        "SELECT COUNT(DISTINCT quarter) FROM quarterly_state_statistics"
    ).fetchone()[0]

print("Import completed successfully.")
print("Records processed:", len(records))
print("Records in database:", count)
print("Quarters in database:", quarters)
