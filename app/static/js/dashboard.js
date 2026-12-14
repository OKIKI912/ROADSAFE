document.getElementById("today").textContent =
    new Date().toLocaleDateString("en-NG", {
        weekday: "short",
        day: "numeric",
        month: "short",
        year: "numeric"
    });

let trendChart;
let causeChart;

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);
}


function makeCharts(trends, crashTypes) {
    if (typeof Chart === "undefined") return;

    const trendCanvas = document.getElementById("trendChart");
    const causeCanvas = document.getElementById("causeChart");

    if (!trendCanvas || !causeCanvas) return;

    if (trendChart) trendChart.destroy();
    if (causeChart) causeChart.destroy();

    const quarters = Object.keys(trends || {});
    const totals = Object.values(trends || {});

    trendChart = new Chart(trendCanvas, {
        type: "line",
        data: {
            labels: quarters.length ? quarters : ["No data"],
            datasets: [{
                label: "Official Accident Cases",
                data: quarters.length ? totals : [0],
                borderColor: "#2463eb",
                backgroundColor: "rgba(36,99,235,.10)",
                fill: true,
                tension: .35
            }]
        },
        options: {
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: { precision: 0 }
                }
            }
        }
    });

    const causes = Object.entries(crashTypes || {});

    causeChart = new Chart(causeCanvas, {
        type: "doughnut",
        data: {
            labels: causes.map(item => item[0]),
            datasets: [{
                data: causes.map(item => item[1]),
                backgroundColor: [
                    "#dc3545", "#2463eb", "#24a77a"
                ]
            }]
        },
        options: {
            maintainAspectRatio: false,
            plugins: { legend: { position: "bottom" } }
        }
    });
}

async function loadDashboard() {
    try {
        const [analysisResponse, recordsResponse, predictionResponse] =
            await Promise.all([
                fetch("/api/analysis"),
                fetch("/api/accidents"),
                fetch("/api/predictions")
            ]);

        if (!analysisResponse.ok || !recordsResponse.ok ||
            !predictionResponse.ok) {
            throw new Error("Could not load dashboard data");
        }

        const analysis = await analysisResponse.json();
        const records = await recordsResponse.json();
        const predictions = await predictionResponse.json();

        const official = analysis.official_quarterly_statistics;
        const summary = official.summary;
        const individual = analysis.individual_records.summary;

        document.getElementById("total").textContent =
            Number(summary.total_cases).toLocaleString();

        document.getElementById("fatalities").textContent =
            Number(summary.number_killed).toLocaleString();

        document.getElementById("injuries").textContent =
            Number(summary.number_injured).toLocaleString();

        document.getElementById("states").textContent =
            summary.states_covered;

        const stateList = document.getElementById("stateList");
        const states = Object.entries(official.by_state || {})
            .sort((a, b) => b[1] - a[1])
            .slice(0, 8);

        stateList.innerHTML = states.map(([name, count]) => `
            <p style="display:flex;justify-content:space-between;
            border-bottom:1px solid #eee;padding:9px 2px;font-size:12px">
                <span>${escapeHTML(name)}</span>
                <strong>${Number(count).toLocaleString()}</strong>
            </p>
        `).join("");

        const body = document.getElementById("recordsBody");

        body.innerHTML = records.length
            ? records.slice(0, 8).map(record => `
                <tr>
                    <td>${escapeHTML(record.state)}</td>
                    <td>${escapeHTML(record.accident_date)}</td>
                    <td>${escapeHTML(record.accident_type || "—")}</td>
                    <td>${escapeHTML(record.cause || "—")}</td>
                    <td>${Number(record.fatalities || 0)}</td>
                </tr>
            `).join("")
            : '<tr><td colspan="5">No individual records added yet.</td></tr>';

        const predictionBox = document.querySelector(".prediction-box");

        predictionBox.innerHTML = `
            <div class="prediction-symbol">◈</div>
            <h3>Road Risk Intelligence</h3>
            <p>Experimental forecasts are available for
            ${predictions.forecasts.length} states.</p>
            <p>Model MAE: ${predictions.backtest.model_mae} cases</p>
            <a href="/prediction" style="display:inline-block;margin-top:12px;
            padding:10px 18px;background:#2463eb;color:white;
            border-radius:8px;text-decoration:none">
                View Predictions →
            </a>
        `;

        makeCharts(analysis.historical_trends, official.crash_types);

    } catch (error) {
        console.error("Dashboard error:", error);
        document.getElementById("total").textContent = "Error";
    }
}

loadDashboard();
