(function () {
  var el = document.getElementById("chart-data");
  if (!el || !window.Chart) return;
  var d = JSON.parse(el.textContent);
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.color = "#667192";
  var grid = { color: "#eef1fa" };
  new Chart(document.getElementById("distChart"), {
    type: "bar",
    data: { labels: d.dist_labels, datasets: [{ label: "Candidate-job matches", data: d.dist_values,
      backgroundColor: ["#c9d3f7", "#a9baf5", "#7f98f2", "#4c74ff", "#7c5cff"], borderRadius: 8 }] },
    options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 }, grid: grid }, x: { grid: { display: false }, title: { display: true, text: "Final score range (%)" } } } }
  });
  new Chart(document.getElementById("jobChart"), {
    type: "bar",
    data: { labels: d.job_labels, datasets: [
      { label: "Avg score %", data: d.job_avg, backgroundColor: "#2f5bea", borderRadius: 6 },
      { label: "Candidates matched", data: d.job_matched, backgroundColor: "#b7a5ff", borderRadius: 6 }] },
    options: { plugins: { legend: { position: "bottom" } }, scales: { y: { beginAtZero: true, grid: grid }, x: { grid: { display: false } } } }
  });
  new Chart(document.getElementById("reviewChart"), {
    type: "doughnut",
    data: { labels: d.review_labels, datasets: [{ data: d.review_values, backgroundColor: ["#f2b04c", "#4c74ff", "#27b384", "#b9c2e0"], borderWidth: 0 }] },
    options: { cutout: "68%", plugins: { legend: { position: "bottom" } } }
  });
})();
