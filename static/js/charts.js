// Charts are rebuilt from the JSON blob the server drops into the page, so an
// HTMX swap of the dashboard partial is all it takes to refresh them.
(function () {
  const instances = {};
  const INK = "#3b6ea5";
  const PALETTE = [
    "#3b6ea5", "#5b8c5a", "#c07b3e", "#8a5fa8", "#4f9aa8",
    "#b3574d", "#7d8b3f", "#a8628a", "#5f7d9a", "#8c7350",
  ];

  function readData() {
    const node = document.getElementById("chart-data");
    if (!node) return null;
    try {
      return JSON.parse(node.textContent);
    } catch (err) {
      console.error("Could not read chart data", err);
      return null;
    }
  }

  function draw(canvasId, config) {
    const canvas = document.getElementById(canvasId);
    if (instances[canvasId]) {
      instances[canvasId].destroy();
      delete instances[canvasId];
    }
    if (canvas) instances[canvasId] = new Chart(canvas, config);
  }

  function measure(rows, valueColumn) {
    return valueColumn
      ? rows.map((row) => row.total ?? 0)
      : rows.map((row) => row.count);
  }

  function render() {
    const data = readData();
    if (!data || typeof Chart === "undefined") return;

    const series = data.time_series || {};
    const buckets = series.buckets || [];
    if (buckets.length) {
      draw("chart-series", {
        type: "line",
        data: {
          labels: buckets.map((row) => row.bucket),
          datasets: [{
            label: series.value_column || "rows",
            data: measure(buckets, series.value_column),
            borderColor: INK,
            backgroundColor: "rgba(59, 110, 165, 0.15)",
            fill: true,
            tension: 0.25,
            pointRadius: buckets.length > 60 ? 0 : 3,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: { y: { beginAtZero: true } },
        },
      });
    }

    const breakdown = data.breakdown || {};
    const slices = breakdown.slices || [];
    if (slices.length) {
      draw("chart-breakdown", {
        type: "bar",
        data: {
          labels: slices.map((row) => row.label),
          datasets: [{
            label: breakdown.value_column || "rows",
            data: measure(slices, breakdown.value_column),
            backgroundColor: slices.map((_, i) => PALETTE[i % PALETTE.length]),
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          indexAxis: slices.length > 6 ? "y" : "x",
          plugins: { legend: { display: false } },
          scales: { x: { beginAtZero: true } },
        },
      });
    }
  }

  document.addEventListener("DOMContentLoaded", render);
  document.body.addEventListener("htmx:afterSwap", render);
})();
