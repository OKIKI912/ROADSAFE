from models.analysis import AccidentAnalysis
from flask import Blueprint, jsonify, render_template, current_app, request, redirect, url_for, flash
from datetime import date

main = Blueprint("main", __name__)


@main.route("/")
def dashboard():
    return render_template("index.html")


@main.route("/api/accidents")
def accidents():
    database = current_app.extensions["roadsafe_db"]
    records = database.get_all_accidents()
    return jsonify([dict(record) for record in records])


@main.route("/api/health")
def health():
    return jsonify({
        "status": "online",
        "application": "ROADSAFE",
        "database": "connected"
    })


@main.route("/records")
def records():
    database = current_app.extensions["roadsafe_db"]
    all_records = database.get_all_accidents()
    return render_template("records.html", records=all_records)


@main.route("/records/add", methods=["GET", "POST"])
def add_record():
    if request.method == "POST":
        data = request.form

        state = data.get("state", "").strip()
        accident_date = data.get("accident_date", "").strip()
        fatalities = data.get("fatalities", "0").strip()
        injuries = data.get("injuries", "0").strip()

        if not state or not accident_date:
            flash("State and accident date are required.", "error")
            return redirect(url_for("main.add_record"))

        try:
            date.fromisoformat(accident_date)
            fatalities = int(fatalities)
            injuries = int(injuries)

            if fatalities < 0 or injuries < 0:
                raise ValueError

        except ValueError:
            flash("Enter a valid date and non-negative whole numbers.", "error")
            return redirect(url_for("main.add_record"))

        database = current_app.extensions["roadsafe_db"]

        with database.session() as conn:
            conn.execute("""
                INSERT INTO accidents (
                    state, lga, accident_date, accident_time,
                    road_location, accident_type, cause, weather,
                    vehicle_type, fatalities, injuries,
                    latitude, longitude, data_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                state,
                data.get("lga", "").strip(),
                accident_date,
                data.get("accident_time", "").strip(),
                data.get("road_location", "").strip(),
                data.get("accident_type", "").strip(),
                data.get("cause", "").strip(),
                data.get("weather", "").strip(),
                data.get("vehicle_type", "").strip(),
                fatalities,
                injuries,
                None,
                None,
                data.get("data_source", "").strip()
            ))

        flash("Accident record added successfully.", "success")
        return redirect(url_for("main.records"))

    return render_template("record_form.html", record=None, title="Add Accident Record")


@main.route("/records/edit/<int:record_id>", methods=["GET", "POST"])
def edit_record(record_id):
    database = current_app.extensions["roadsafe_db"]

    with database.session() as conn:
        record = conn.execute(
            "SELECT * FROM accidents WHERE id = ?", (record_id,)
        ).fetchone()

    if record is None:
        return "Record not found", 404

    if request.method == "POST":
        data = request.form

        try:
            date.fromisoformat(data.get("accident_date", ""))
            fatalities = int(data.get("fatalities", "0"))
            injuries = int(data.get("injuries", "0"))

            if fatalities < 0 or injuries < 0:
                raise ValueError

        except ValueError:
            flash("Invalid date or casualty numbers.", "error")
            return redirect(url_for("main.edit_record", record_id=record_id))

        state = data.get("state", "").strip()

        if not state:
            flash("State is required.", "error")
            return redirect(url_for("main.edit_record", record_id=record_id))

        with database.session() as conn:
            conn.execute("""
                UPDATE accidents SET
                    state=?, lga=?, accident_date=?, accident_time=?,
                    road_location=?, accident_type=?, cause=?, weather=?,
                    vehicle_type=?, fatalities=?, injuries=?, data_source=?
                WHERE id=?
            """, (
                state,
                data.get("lga", "").strip(),
                data.get("accident_date"),
                data.get("accident_time", "").strip(),
                data.get("road_location", "").strip(),
                data.get("accident_type", "").strip(),
                data.get("cause", "").strip(),
                data.get("weather", "").strip(),
                data.get("vehicle_type", "").strip(),
                fatalities,
                injuries,
                data.get("data_source", "").strip(),
                record_id
            ))

        flash("Accident record updated successfully.", "success")
        return redirect(url_for("main.records"))

    return render_template("record_form.html", record=record, title="Edit Accident Record")


@main.route("/records/delete/<int:record_id>", methods=["POST"])
def delete_record(record_id):
    database = current_app.extensions["roadsafe_db"]

    with database.session() as conn:
        conn.execute("DELETE FROM accidents WHERE id = ?", (record_id,))

    flash("Accident record deleted.", "success")
    return redirect(url_for("main.records"))


@main.route("/api/analysis")
def analysis_api():
    analysis = AccidentAnalysis()

    analysis.load_data()
    individual = {
        "summary": analysis.get_summary(),
        "by_state": analysis.accidents_by_state(),
        "by_cause": analysis.accidents_by_cause(),
        "monthly_trends": analysis.monthly_trends()
    }

    analysis.load_quarterly_data("Q3 2024")

    quarterly = {
        "quarter": "Q3 2024",
        "summary": analysis.quarterly_summary(),
        "by_state": analysis.quarterly_by_state(),
        "crash_types": analysis.quarterly_crash_types()
    }

    historical_trends = analysis.quarterly_trends()

    return jsonify({
        "individual_records": individual,
        "official_quarterly_statistics": quarterly,
        "historical_trends": historical_trends
    })


@main.route("/analysis")
def analysis_page():
    return render_template("analysis.html")


# ROAD ACCIDENT PREDICTION

from models.prediction import AccidentPrediction


@main.route("/prediction")
def prediction_page():
    return render_template("prediction.html")


@main.route("/api/predictions")
def predictions_api():
    model = AccidentPrediction()

    return jsonify({
        "forecasts": model.forecast_all_states(),
        "backtest": model.backtest(),
        "forecast_basis": "Historical data from Q4 2020 to Q3 2024",
        "forecast_period": "Next quarter after Q3 2024"
    })
