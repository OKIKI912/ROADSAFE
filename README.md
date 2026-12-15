# ROADSAFE
### Nigerian Road Accident Data Analysis and Prediction System

ROADSAFE is a Python-based web application for analysing Nigerian road accident statistics, visualising historical trends, managing accident records and generating experimental forecasts.

## Features
- Interactive accident statistics dashboard.
- Official quarterly road accident data analysis.
- State-by-state comparisons.
- Historical trend visualisation.
- Experimental accident prediction using linear regression.
- Accident record management (Create, Read, Update and Delete).
- Input validation and exception handling.
- SQLite database integration.
- REST API endpoints.
- Automated software testing.
- Searchable incident register with state, type, cause and date filters.
- Filter-aware CSV, Excel and PDF exports.
- Quarterly comparison API and year-over-year comparison controls.
- Top 10 state ranking and expanded forecast explanations.
- Password-hash-based administrator sign-in for incident-record changes.

## Technologies
- Python and Flask
- SQLite
- NumPy and Pandas
- OpenPyXL
- HTML, CSS and JavaScript

## Data Source
Quarterly statistics were obtained from the National Bureau of Statistics (NBS) Road Transport Statistics Q3 2024 publication, sourced from the Federal Road Safety Corps (FRSC).

Source: https://microdata.nigerianstat.gov.ng/index.php/catalog/164/downloads

The dataset contains state-level quarterly statistics from Q4 2020 to Q3 2024. Aggregate statistics are stored separately from individual accident records.

## Prediction Methodology
ROADSAFE uses a simple linear regression trend model to estimate accident cases for the next quarter using historical statistics.

The model is evaluated using a historical holdout test and Mean Absolute Error (MAE), compared with a historical-average baseline.

Predictions are experimental estimates, not guaranteed outcomes or real-time forecasts.

## Installation
Clone the repository:

    git clone YOUR_GITHUB_REPOSITORY_URL
    cd roadsafe

Create and activate a virtual environment:

    python -m venv venv
    source venv/bin/activate

Install dependencies:

    pip install -r requirements.txt

Import quarterly statistics:

    python scripts/import_quarterly.py

## Run the Application

    python run.py

Open http://127.0.0.1:5000/ in your browser.

## Application Pages
- Dashboard: /
- Accident Records: /records
- Data Analysis: /analysis
- Predictions: /prediction

## Additional Features and Administration

Incident records can be filtered on `/records` and exported as CSV, Excel or PDF. The exports apply the same active filters. The official aggregate data can be queried at `/api/quarterly?year=2024` and `/api/quarterly?state=Lagos`. The endpoint returns quarter totals and the top 10 states for the selected range.

Record creation, editing and deletion require administrator sign-in outside automated tests. Configure `ROADSAFE_ADMIN_PASSWORD_HASH` in the deployment environment with a Werkzeug password hash; never store a plain-text password in source control. Generate a hash locally with:

```bash
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash(input('New admin password: ')))"
```

Set the printed value as `ROADSAFE_ADMIN_PASSWORD_HASH`, and ensure `SECRET_KEY` is a long random secret. The login page is `/admin/login`.

The NBS/FRSC source contains quarterly state aggregates, not individual crash coordinates. Consequently, state comparisons must not be presented as precise crash-location mapping. The forecast is a historical trend estimate and its MAE is an error measured in cases, not an accuracy percentage.

## API Endpoints
- /api/health
- /api/accidents
- /api/analysis
- /api/predictions

## Run Automated Tests

    python -m unittest discover -s tests -v

## Database
ROADSAFE uses SQLite to store individual accident records and official quarterly state statistics. The database is automatically initialized when the application starts.

## Academic Project
Developed as an academic software development project for Computer Science with Electronics. Intended for educational, analytical and research purposes.
