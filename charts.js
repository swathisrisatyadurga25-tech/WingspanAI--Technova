/* Chart.js renderer with clean HTML5 Canvas fallback if CDN is offline. */

const WingspanCharts = (() => {
  const instances = {};

  function hasChartJs() {
    return typeof window.Chart !== "undefined";
  }

  function destroy(id) {
    if (instances[id] && typeof instances[id].destroy === "function") {
      instances[id].destroy();
    }
    delete instances[id];
  }

  function drawFallbackLine(canvas, labels, datasets, maxY) {
    const ctx = canvas.getContext("2d");
    const rect = canvas.parentElement.getBoundingClientRect();
    const w = Math.max(260, rect.width || 400);
    const h = Math.max(180, rect.height || 220);
    canvas.width = w;
    canvas.height = h;
    ctx.clearRect(0, 0, w, h);

    const pad = { l: 42, r: 16, t: 16, b: 24 };
    const pw = w - pad.l - pad.r;
    const ph = h - pad.t - pad.b;

    const allVals = datasets.flatMap((d) => d.data || []);
    const yMax = maxY || Math.max(10, ...allVals, 1) * 1.15;

    ctx.strokeStyle = "#e2e8f0";
    ctx.fillStyle = "#64748b";
    ctx.font = "11px Segoe UI, sans-serif";
    for (let i = 0; i <= 4; i++) {
      const y = pad.t + (ph * i) / 4;
      ctx.beginPath();
      ctx.moveTo(pad.l, y);
      ctx.lineTo(pad.l + pw, y);
      ctx.stroke();
      ctx.fillText(Math.round(yMax * (1 - i / 4)), 6, y + 4);
    }

    datasets.forEach((ds) => {
      const data = ds.data || [];
      if (data.length < 2) return;
      ctx.strokeStyle = ds.borderColor;
      ctx.lineWidth = 2.2;
      ctx.beginPath();
      data.forEach((val, idx) => {
        const x = pad.l + (pw * idx) / Math.max(1, data.length - 1);
        const y = pad.t + ph * (1 - Math.min(yMax, Math.max(0, val)) / yMax);
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
    });
  }

  function renderLine(id, labels, datasets, maxY = 100) {
    const canvas = document.getElementById(id);
    if (!canvas) return;
    if (!hasChartJs()) {
      drawFallbackLine(canvas, labels, datasets, maxY);
      return;
    }
    if (instances[id]) {
      instances[id].data.labels = labels;
      instances[id].data.datasets = datasets;
      instances[id].update("none");
      return;
    }
    instances[id] = new Chart(canvas.getContext("2d"), {
      type: "line",
      data: { labels, datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        scales: {
          y: {
            beginAtZero: true,
            ...(maxY ? { max: maxY } : {}),
            grid: { color: "#e2e8f0" },
          },
          x: {
            grid: { display: false },
            ticks: { maxTicksLimit: 8 },
          },
        },
        plugins: {
          legend: { display: datasets.length > 1 },
        },
      },
    });
  }

  function renderDoughnut(id, statusCounts) {
    const canvas = document.getElementById(id);
    if (!canvas) return;
    const labels = ["Healthy", "Warning", "Critical", "Offline/Unknown"];
    const values = [
      statusCounts.healthy || 0,
      statusCounts.warning || 0,
      statusCounts.critical || 0,
      (statusCounts.offline || 0) + (statusCounts.unknown || 0),
    ];
    const colors = ["#10b981", "#f59e0b", "#ef4444", "#94a3b8"];

    if (!hasChartJs()) {
      const ctx = canvas.getContext("2d");
      const w = canvas.parentElement.clientWidth || 320;
      const h = canvas.parentElement.clientHeight || 220;
      canvas.width = w;
      canvas.height = h;
      ctx.clearRect(0, 0, w, h);
      const total = values.reduce((a, b) => a + b, 0) || 1;
      let start = -Math.PI / 2;
      values.forEach((v, i) => {
        const slice = (v / total) * Math.PI * 2;
        ctx.beginPath();
        ctx.moveTo(w / 2, h / 2);
        ctx.arc(w / 2, h / 2, Math.min(w, h) * 0.35, start, start + slice);
        ctx.fillStyle = colors[i];
        ctx.fill();
        start += slice;
      });
      return;
    }

    if (instances[id]) {
      instances[id].data.datasets[0].data = values;
      instances[id].update();
      return;
    }

    instances[id] = new Chart(canvas.getContext("2d"), {
      type: "doughnut",
      data: {
        labels,
        datasets: [{ data: values, backgroundColor: colors, borderWidth: 1 }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "bottom" } },
      },
    });
  }

  return { renderLine, renderDoughnut, destroy };
})();
