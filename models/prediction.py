import sqlite3
from pathlib import Path
from contextlib import closing

import numpy as np
import pandas as pd


class AccidentPrediction:
    QUARTERS = [
        "Q4 2020", "Q1 2021", "Q2 2021", "Q3 2021",
        "Q4 2021", "Q1 2022", "Q2 2022", "Q3 2022",
        "Q4 2022", "Q1 2023", "Q2 2023", "Q3 2023",
        "Q4 2023", "Q1 2024", "Q2 2024", "Q3 2024"
    ]

    def __init__(self, db_path=None):
        self.database = (
            db_path if hasattr(db_path, "read_dataframe") else None
        )
        self.db_path = (
            Path(db_path)
            if db_path and self.database is None
            else Path(__file__).parent.parent / "data" / "roadsafe.db"
        )

    def load_data(self):
        if self.database:
            data = self.database.read_dataframe(
                "SELECT * FROM quarterly_state_statistics"
            )
        else:
            with closing(sqlite3.connect(self.db_path)) as conn:
                data = pd.read_sql_query(
                    "SELECT * FROM quarterly_state_statistics",
                    conn
                )

        if data.empty:
            data["quarter_number"] = pd.Series(dtype="float64")
            return data

        quarter_map = {
            quarter: index
            for index, quarter in enumerate(self.QUARTERS)
        }

        data["quarter_number"] = data["quarter"].map(quarter_map)

        return data.sort_values(["state", "quarter_number"])

    @staticmethod
    def _forecast_from_history(state, history, periods=1):
        history = history.dropna(
            subset=["quarter_number", "total_cases"]
        )

        if len(history) < 4:
            return None

        x = history["quarter_number"].to_numpy(dtype=float)
        y = history["total_cases"].to_numpy(dtype=float)

        slope, intercept = np.polyfit(x, y, 1)

        next_quarter = int(x.max()) + periods

        prediction = max(
            0,
            int(round(slope * next_quarter + intercept))
        )

        average = float(y.mean())

        if prediction >= average * 1.5:
            risk = "Very High"
        elif prediction >= average * 1.2:
            risk = "High"
        elif prediction >= average * 0.8:
            risk = "Moderate"
        else:
            risk = "Low"

        return {
            "state": state,
            "predicted_cases": prediction,
            "historical_average": round(average, 2),
            "trend_per_quarter": round(float(slope), 2),
            "risk_level": risk,
            "historical_quarters": len(history)
        }

    def forecast_state(self, state, periods=1):
        data = self.load_data()

        if data.empty:
            return None

        history = data[data["state"] == state].copy()

        return self._forecast_from_history(
            state, history, periods
        )

    def forecast_all_states(self):
        data = self.load_data()

        if data.empty:
            return []

        results = []

        for state, history in data.groupby("state", sort=True):
            result = self._forecast_from_history(
                state, history
            )

            if result:
                results.append(result)

        return sorted(
            results,
            key=lambda item: item["predicted_cases"],
            reverse=True
        )

    def backtest(self):
        data = self.load_data()

        if data.empty:
            return {
                "test_predictions": 0,
                "model_mae": 0,
                "baseline_mae": 0,
                "model_better_than_baseline": False
            }

        actual = []
        predicted = []
        baseline_errors = []

        for state, group in data.groupby("state"):
            group = group.sort_values("quarter_number")

            if len(group) < 8:
                continue

            train = group.iloc[:-4]
            test = group.iloc[-4:]

            x_train = train["quarter_number"].to_numpy(dtype=float)
            y_train = train["total_cases"].to_numpy(dtype=float)

            slope, intercept = np.polyfit(
                x_train, y_train, 1
            )

            forecasts = np.maximum(
                0,
                slope * test["quarter_number"].to_numpy(dtype=float)
                + intercept
            )

            test_actual = test["total_cases"].to_numpy(dtype=float)

            actual.extend(test_actual)
            predicted.extend(forecasts)

            baseline = float(train["total_cases"].mean())

            baseline_errors.extend(
                np.abs(test_actual - baseline)
            )

        actual = np.array(actual)
        predicted = np.array(predicted)

        if len(actual) == 0:
            return {
                "test_predictions": 0,
                "model_mae": 0,
                "baseline_mae": 0,
                "model_better_than_baseline": False
            }

        mae = float(np.mean(np.abs(actual - predicted)))
        baseline_mae = float(np.mean(baseline_errors))

        return {
            "test_predictions": len(actual),
            "model_mae": round(mae, 2),
            "baseline_mae": round(baseline_mae, 2),
            "model_better_than_baseline": mae < baseline_mae
        }


if __name__ == "__main__":
    model = AccidentPrediction()

    print("\nROADSAFE STATE FORECASTS")
    for result in model.forecast_all_states()[:10]:
        print(result)

    print("\nBACKTEST RESULTS")
    print(model.backtest())
