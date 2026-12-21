import pandas as pd
import sqlite3
from pathlib import Path
from contextlib import closing


class AccidentAnalysis:
    def __init__(self, db_path=None):
        self.database = db_path if hasattr(db_path, "read_dataframe") else None
        self.db_path = Path(db_path) if db_path and self.database is None else Path(__file__).parent.parent / "data" / "roadsafe.db"
        self.data = pd.DataFrame()
        self.quarterly_data = pd.DataFrame()

    # INDIVIDUAL ACCIDENT RECORDS

    def load_data(self):
        if self.database:
            self.data = self.database.read_dataframe(
                "SELECT * FROM accidents"
            )
        else:
            with closing(sqlite3.connect(self.db_path)) as connection:
                self.data = pd.read_sql_query(
                    "SELECT * FROM accidents", connection
                )

        if not self.data.empty:
            self.data["accident_date"] = pd.to_datetime(
                self.data["accident_date"], errors="coerce"
            )

        return self.data

    def get_summary(self):
        if self.data.empty:
            return {
                "total_accidents": 0,
                "total_fatalities": 0,
                "total_injuries": 0,
                "states_covered": 0,
                "average_fatalities": 0
            }

        return {
            "total_accidents": len(self.data),
            "total_fatalities": int(self.data["fatalities"].sum()),
            "total_injuries": int(self.data["injuries"].sum()),
            "states_covered": int(self.data["state"].nunique()),
            "average_fatalities": round(
                float(self.data["fatalities"].mean()), 2
            )
        }

    def accidents_by_state(self):
        if self.data.empty:
            return {}
        return self.data["state"].value_counts().to_dict()

    def accidents_by_cause(self):
        if self.data.empty:
            return {}
        return (
            self.data["cause"].fillna("Unknown")
            .value_counts().to_dict()
        )

    def monthly_trends(self):
        if self.data.empty:
            return {}

        valid_dates = self.data.dropna(subset=["accident_date"])

        return (
            valid_dates["accident_date"]
            .dt.to_period("M")
            .astype(str)
            .value_counts()
            .sort_index()
            .to_dict()
        )

    # OFFICIAL QUARTERLY STATISTICS

    def load_quarterly_data(self, quarter=None):
        query = "SELECT * FROM quarterly_state_statistics"
        params = []

        if quarter:
            query += " WHERE quarter = ?"
            params.append(quarter)

        query += " ORDER BY state"

        if self.database:
            self.quarterly_data = self.database.read_dataframe(
                query, params
            )
        else:
            with closing(sqlite3.connect(self.db_path)) as connection:
                self.quarterly_data = pd.read_sql_query(
                    query, connection, params=params
                )

        return self.quarterly_data

    def quarterly_summary(self):
        if self.quarterly_data.empty:
            return {
                "total_cases": 0,
                "fatal_crashes": 0,
                "serious_crashes": 0,
                "minor_crashes": 0,
                "number_injured": 0,
                "number_killed": 0,
                "total_casualty": 0,
                "people_involved": 0,
                "states_covered": 0
            }

        columns = [
            "total_cases", "fatal_crashes", "serious_crashes",
            "minor_crashes", "number_injured", "number_killed",
            "total_casualty", "people_involved"
        ]

        summary = {
            column: int(self.quarterly_data[column].sum())
            for column in columns
        }

        summary["states_covered"] = int(
            self.quarterly_data["state"].nunique()
        )

        return summary

    def quarterly_by_state(self):
        if self.quarterly_data.empty:
            return {}

        return (
            self.quarterly_data
            .set_index("state")["total_cases"]
            .sort_values(ascending=False)
            .to_dict()
        )

    def quarterly_crash_types(self):
        if self.quarterly_data.empty:
            return {}

        return {
            "Fatal": int(self.quarterly_data["fatal_crashes"].sum()),
            "Serious": int(self.quarterly_data["serious_crashes"].sum()),
            "Minor": int(self.quarterly_data["minor_crashes"].sum())
        }



    def quarterly_trends(self):
        data = self.load_quarterly_data()

        if data.empty:
            return {}

        quarter_order = {
            quarter: index for index, quarter in enumerate([
                "Q4 2020", "Q1 2021", "Q2 2021", "Q3 2021",
                "Q4 2021", "Q1 2022", "Q2 2022", "Q3 2022",
                "Q4 2022", "Q1 2023", "Q2 2023", "Q3 2023",
                "Q4 2023", "Q1 2024", "Q2 2024", "Q3 2024"
            ])
        }

        totals = data.groupby("quarter")["total_cases"].sum()
        totals = totals.sort_index(
            key=lambda index: index.map(quarter_order)
        )

        return totals.to_dict()

if __name__ == "__main__":
    analysis = AccidentAnalysis()

    analysis.load_data()
    print("INDIVIDUAL ACCIDENT SUMMARY")
    print(analysis.get_summary())

    analysis.load_quarterly_data("Q3 2024")
    print("\nOFFICIAL Q3 2024 SUMMARY")
    print(analysis.quarterly_summary())

    print("\nCRASH TYPES")
    print(analysis.quarterly_crash_types())

    print("\nTOP STATES")
    print(analysis.quarterly_by_state())
