from datetime import date
from io import BytesIO
import csv
import os
import sqlite3
from functools import wraps

from flask import (
    Blueprint, jsonify, render_template, current_app, request, redirect,
    url_for, flash, send_file, session, abort
)
from werkzeug.security import check_password_hash

from models.analysis import AccidentAnalysis
from models.prediction import AccidentPrediction

main = Blueprint("main", __name__)


def _database():
    return current_app.extensions["roadsafe_db"]


def _filtered_records():
    """Return individual incident records matching safe, parameterised filters."""
    clauses, values = [], []
    filters = {
        "state": ("state", "contains"),
        "accident_type": ("accident_type", "contains"),
        "cause": ("cause", "contains"),
        "date_from": ("accident_date", "from"),
        "date_to": ("accident_date", "to"),
    }
    for key, (column, mode) in filters.items():
        value = request.args.get(key, "").strip()
        if not value:
            continue
        if mode == "contains":
            clauses.append(f"LOWER(COALESCE({column}, '')) LIKE ?")
            values.append(f"%{value.lower()}%")
        elif mode == "from":
            clauses.append(f"{column} >= ?")
            values.append(value)
        else:
            clauses.append(f"{column} <= ?")
            values.append(value)
    sql = "SELECT * FROM accidents"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY accident_date DESC, id DESC"
    with _database().session() as conn:
        return conn.execute(sql, values).fetchall()


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_app.testing:
            return view(*args, **kwargs)
        if not session.get("roadsafe_admin"):
            return redirect(url_for("main.admin_login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@main.route("/")
def dashboard():
    return render_template("index.html")


@main.route("/api/accidents")
def accidents():
    return jsonify([dict(record) for record in _filtered_records()])


@main.route("/api/health")
def health():
    return jsonify({"status": "online", "application": "ROADSAFE", "database": "connected"})


@main.route("/records")
def records():
    all_records = _filtered_records()
    return render_template("records.html", records=all_records, filters=request.args)


@main.route("/records/add", methods=["GET", "POST"])
@admin_required
def add_record():
    if request.method == "POST":
        data = request.form
        state = data.get("state", "").strip()
        accident_date = data.get("accident_date", "").strip()
        try:
            if not state or not data.get("data_source", "").strip():
                raise ValueError
            date.fromisoformat(accident_date)
            fatalities = int(data.get("fatalities", "0"))
            injuries = int(data.get("injuries", "0"))
            if fatalities < 0 or injuries < 0:
                raise ValueError
        except ValueError:
            flash("Enter a state, source, valid date and non-negative whole casualty numbers.", "error")
            return redirect(url_for("main.add_record"))
        with _database().session() as conn:
            conn.execute("""INSERT INTO accidents (
                state,lga,accident_date,accident_time,road_location,accident_type,
                cause,weather,vehicle_type,fatalities,injuries,latitude,longitude,data_source
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                state, data.get("lga", "").strip(), accident_date,
                data.get("accident_time", "").strip(), data.get("road_location", "").strip(),
                data.get("accident_type", "").strip(), data.get("cause", "").strip(),
                data.get("weather", "").strip(), data.get("vehicle_type", "").strip(),
                fatalities, injuries, None, None, data.get("data_source", "").strip()
            ))
        flash("Accident record added successfully.", "success")
        return redirect(url_for("main.records"))
    return render_template("record_form.html", record=None, title="Add Accident Record")


@main.route("/records/edit/<int:record_id>", methods=["GET", "POST"])
@admin_required
def edit_record(record_id):
    with _database().session() as conn:
        record = conn.execute("SELECT * FROM accidents WHERE id=?", (record_id,)).fetchone()
    if record is None:
        return "Record not found", 404
    if request.method == "POST":
        data = request.form
        try:
            date.fromisoformat(data.get("accident_date", ""))
            fatalities, injuries = int(data.get("fatalities", "0")), int(data.get("injuries", "0"))
            if fatalities < 0 or injuries < 0 or not data.get("state", "").strip() or not data.get("data_source", "").strip():
                raise ValueError
        except ValueError:
            flash("Invalid state, date, source or casualty numbers.", "error")
            return redirect(url_for("main.edit_record", record_id=record_id))
        with _database().session() as conn:
            conn.execute("""UPDATE accidents SET state=?,lga=?,accident_date=?,accident_time=?,
                road_location=?,accident_type=?,cause=?,weather=?,vehicle_type=?,fatalities=?,
                injuries=?,data_source=? WHERE id=?""", (
                data.get("state", "").strip(), data.get("lga", "").strip(), data.get("accident_date"),
                data.get("accident_time", "").strip(), data.get("road_location", "").strip(),
                data.get("accident_type", "").strip(), data.get("cause", "").strip(),
                data.get("weather", "").strip(), data.get("vehicle_type", "").strip(),
                fatalities, injuries, data.get("data_source", "").strip(), record_id
            ))
        flash("Accident record updated successfully.", "success")
        return redirect(url_for("main.records"))
    return render_template("record_form.html", record=record, title="Edit Accident Record")


@main.route("/records/delete/<int:record_id>", methods=["POST"])
@admin_required
def delete_record(record_id):
    with _database().session() as conn:
        conn.execute("DELETE FROM accidents WHERE id=?", (record_id,))
    flash("Accident record deleted.", "success")
    return redirect(url_for("main.records"))


@main.route("/records/export.csv")
@admin_required
def export_records_csv():
    rows = _filtered_records()
    import io
    text_stream = io.StringIO()
    fields = ["id", "state", "lga", "accident_date", "accident_time", "road_location", "accident_type", "cause", "weather", "vehicle_type", "fatalities", "injuries", "data_source"]
    writer = csv.DictWriter(text_stream, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow({key: row[key] for key in fields})
    return send_file(BytesIO(text_stream.getvalue().encode("utf-8-sig")), mimetype="text/csv", as_attachment=True, download_name="roadsafe-incident-records.csv")


@main.route("/records/export.xlsx")
@admin_required
def export_records_xlsx():
    from openpyxl import Workbook
    rows = _filtered_records()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Incident Records"
    fields = ["id", "state", "lga", "accident_date", "accident_time", "road_location", "accident_type", "cause", "weather", "vehicle_type", "fatalities", "injuries", "data_source"]
    sheet.append([name.replace("_", " ").title() for name in fields])
    for row in rows:
        sheet.append([row[key] for key in fields])
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        letter = column[0].column_letter
        sheet.column_dimensions[letter].width = min(max(max(len(str(cell.value or "")) for cell in column) + 2, 12), 32)
    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return send_file(buffer, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name="roadsafe-incident-records.xlsx")


@main.route("/records/export.pdf")
@admin_required
def export_records_pdf():
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import landscape, A4
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
    except ImportError:
        abort(503, description="PDF export dependency is not installed. Install requirements.txt again.")
    rows = _filtered_records()
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), rightMargin=24, leftMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    data = [["ID", "State", "Date", "Type", "Fatalities", "Injuries", "Source"]]
    data.extend([[r["id"], r["state"], r["accident_date"], r["accident_type"] or "-", r["fatalities"], r["injuries"], r["data_source"] or "-"] for r in rows])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#14253e")), ("TEXTCOLOR", (0,0), (-1,0), colors.white), ("GRID", (0,0), (-1,-1), .35, colors.HexColor("#dce3ec")), ("FONTSIZE", (0,0), (-1,-1), 8), ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f3f5f8")]), ("PADDING", (0,0), (-1,-1), 6)]))
    doc.build([Paragraph("ROADSAFE – Accident Incident Records", styles["Title"]), Paragraph(f"Exported records: {len(rows)}. These are user-entered incident records, not the official aggregated quarterly dataset.", styles["BodyText"]), Spacer(1, 12), table])
    buffer.seek(0)
    return send_file(buffer, mimetype="application/pdf", as_attachment=True, download_name="roadsafe-incident-records.pdf")


@main.route("/api/quarterly")
def quarterly_api():
    year = request.args.get("year", "").strip()
    state = request.args.get("state", "").strip()
    clauses, params = [], []
    if year:
        if not year.isdigit() or len(year) != 4:
            return jsonify({"error": "Year must be a four-digit value."}), 400
        clauses.append("quarter LIKE ?")
        params.append(f"% {year}")
    if state:
        clauses.append("LOWER(state) LIKE ?")
        params.append(f"%{state.lower()}%")
    sql = "SELECT quarter,state,total_cases,fatal_crashes,serious_crashes,minor_crashes,number_injured,number_killed,total_casualty,people_involved FROM quarterly_state_statistics"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY quarter,state"
    with _database().session() as conn:
        rows = [dict(row) for row in conn.execute(sql, params).fetchall()]
    totals = {}
    states = {}
    for row in rows:
        q = row["quarter"]
        totals[q] = totals.get(q, 0) + row["total_cases"]
        states[row["state"]] = states.get(row["state"], 0) + row["total_cases"]
    return jsonify({"records": rows, "quarter_totals": totals, "top_states": sorted([{"state": k, "total_cases": v} for k, v in states.items()], key=lambda x: x["total_cases"], reverse=True)[:10], "source_note": "Official NBS/FRSC quarterly aggregates by state; not individual geocoded crash locations."})


@main.route("/api/analysis")
def analysis_api():
    analysis = AccidentAnalysis(_database())
    analysis.load_data()
    individual = {"summary": analysis.get_summary(), "by_state": analysis.accidents_by_state(), "by_cause": analysis.accidents_by_cause(), "monthly_trends": analysis.monthly_trends()}
    analysis.load_quarterly_data("Q3 2024")
    quarterly = {"quarter": "Q3 2024", "summary": analysis.quarterly_summary(), "by_state": analysis.quarterly_by_state(), "crash_types": analysis.quarterly_crash_types()}
    return jsonify({"individual_records": individual, "official_quarterly_statistics": quarterly, "historical_trends": analysis.quarterly_trends()})


@main.route("/analysis")
def analysis_page():
    return render_template("analysis.html")


@main.route("/prediction")
def prediction_page():
    return render_template("prediction.html")


@main.route("/api/predictions")
def predictions_api():
    model = AccidentPrediction(_database())
    forecasts = model.forecast_all_states()
    backtest = model.backtest()
    for item in forecasts:
        delta = item["predicted_cases"] - item["historical_average"]
        item["change_from_average"] = round(delta, 2)
        item["change_percent"] = round((delta / item["historical_average"] * 100), 1) if item["historical_average"] else None
        item["explanation"] = (f"The trend model estimates {item['predicted_cases']:,} cases, "
            f"{abs(item['change_percent'] or 0):.1f}% {'above' if delta >= 0 else 'below'} "
            f"the state's historical quarterly average. This is a statistical estimate, not a certainty.")
    return jsonify({"forecasts": forecasts, "backtest": backtest,
        "forecast_basis": "Historical data from Q4 2020 to Q3 2024",
        "forecast_period": "Next quarter after Q3 2024",
        "methodology": "A simple linear trend fitted to each state's quarterly total-case history. Forecasts are clipped at zero.",
        "limitations": ["The source contains 16 historical quarters only.", "No traffic-volume or population exposure denominator is included.", "The risk band compares the estimate with that state's own historical average; it is not an absolute safety rating.", "MAE is average absolute error in crash cases, not percentage accuracy." ]})




@main.route("/prediction/export.pdf")
def export_prediction_pdf():
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import landscape, A4
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
    except ImportError:
        abort(503, description="PDF export dependency is not installed.")

    forecasts = AccidentPrediction(_database()).forecast_all_states()
    backtest = AccidentPrediction(_database()).backtest()

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4),
                            rightMargin=24, leftMargin=24,
                            topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()

    data = [["State", "Predicted Cases", "Historical Average",
             "Trend / Quarter", "Risk Level", "Quarters"]]

    for item in forecasts:
        data.append([
            item["state"], item["predicted_cases"],
            item["historical_average"], item["trend_per_quarter"],
            item["risk_level"], item["historical_quarters"]
        ])

    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#14253e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), .35, colors.HexColor("#dce3ec")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f3f5f8")]),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))

    story = [
        Paragraph("ROADSAFE – State Accident Prediction Report", styles["Title"]),
        Paragraph("Forecast period: Next quarter after Q3 2024", styles["Heading2"]),
        Paragraph(f"States analysed: {len(forecasts)} | Test predictions: {backtest['test_predictions']}", styles["BodyText"]),
        Paragraph(f"Model MAE: {backtest['model_mae']} | Baseline MAE: {backtest['baseline_mae']}", styles["BodyText"]),
        Spacer(1, 12),
        table,
        Spacer(1, 16),
        Paragraph("Methodology", styles["Heading2"]),
        Paragraph("A linear trend is fitted to each state's quarterly accident history from Q4 2020 to Q3 2024. Forecasts are clipped at zero.", styles["BodyText"]),
        Spacer(1, 8),
        Paragraph("Limitations", styles["Heading2"]),
        Paragraph("The source contains only 16 historical quarters. Traffic-volume and population exposure are not included. Risk bands compare estimates with each state's own historical average. MAE measures average absolute error in accident cases, not percentage accuracy. Forecasts are estimates, not certainties.", styles["BodyText"])
    ]

    doc.build(story)
    buffer.seek(0)
    return send_file(buffer, mimetype="application/pdf",
                     as_attachment=True,
                     download_name="roadsafe-state-prediction-report.pdf")

@main.route("/admin")
@admin_required
def admin_dashboard():
    records = [dict(r) for r in _database().get_all_accidents()]
    fatalities = sum(int(r.get("fatalities") or 0) for r in records)
    injuries = sum(int(r.get("injuries") or 0) for r in records)
    states = len({r.get("state") for r in records if r.get("state")})

    latest_records = sorted(
        records,
        key=lambda r: str(r.get("accident_date") or ""),
        reverse=True
    )[:8]

    return render_template(
        "admin_dashboard.html",
        total_records=len(records),
        total_fatalities=fatalities,
        total_injuries=injuries,
        states=states,
        latest_records=latest_records,
    )


@main.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        stored_hash = os.environ.get("ROADSAFE_ADMIN_PASSWORD_HASH", "")
        password = request.form.get("password", "")
        if stored_hash and check_password_hash(stored_hash, password):
            session.clear()
            session["roadsafe_admin"] = True
            destination = request.args.get("next", "")
            if not destination.startswith("/") or destination.startswith("//"):
                destination = url_for("main.admin_dashboard")
            return redirect(destination)
        flash("Invalid administrator credentials or admin password is not configured.", "error")
    return render_template("admin_login.html")


@main.route("/admin/logout", methods=["POST"])
def admin_logout():
    session.pop("roadsafe_admin", None)
    return redirect(url_for("main.dashboard"))
