(() => {
    const data = window.dashboardCharts;
    if (!data || !window.Chart) {
        return;
    }

    Chart.defaults.font.family = '"DM Sans", "Segoe UI", sans-serif';
    Chart.defaults.font.size = 9;
    Chart.defaults.color = "#8793a0";

    const yearCanvas = document.getElementById("year-chart");
    if (yearCanvas) {
        new Chart(yearCanvas, {
            type: "bar",
            data: {
                labels: data.years,
                datasets: [{
                    data: data.yearCounts,
                    backgroundColor: "#3d7195",
                    hoverBackgroundColor: "#285b7e",
                    borderRadius: 3,
                    maxBarThickness: 26,
                }],
            },
            options: {
                maintainAspectRatio: false,
                plugins: { legend: { display: false }, tooltip: { displayColors: false } },
                scales: {
                    x: { grid: { display: false }, border: { display: false } },
                    y: { beginAtZero: true, grid: { color: "#eff2f5" }, border: { display: false }, ticks: { precision: 0 } },
                },
            },
        });
    }

    const pdfCanvas = document.getElementById("pdf-chart");
    if (pdfCanvas) {
        new Chart(pdfCanvas, {
            type: "doughnut",
            data: {
                labels: data.statusLabels,
                datasets: [{
                    data: data.statusCounts,
                    backgroundColor: ["#398d70", "#d87a54"],
                    borderColor: "#fff",
                    borderWidth: 3,
                    hoverOffset: 4,
                }],
            },
            options: {
                maintainAspectRatio: false,
                cutout: "68%",
                plugins: {
                    legend: { position: "bottom", labels: { usePointStyle: true, pointStyle: "circle", boxWidth: 6, padding: 15 } },
                    tooltip: { callbacks: { label: (context) => `${context.label}: ${context.raw.toLocaleString("id-ID")}` } },
                },
            },
        });
    }
})();
