(function () {
  var btn = document.getElementById("analyzeBtn");
  if (!btn) return;
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { var d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; };
  btn.addEventListener("click", function () {
    var out = $("analysisOut");
    btn.disabled = true; var old = btn.innerHTML; btn.innerHTML = '<span class="spin"></span> Analysing...';
    fetch(btn.dataset.url, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": SH.csrf, "X-Requested-With": "fetch" },
      body: JSON.stringify({ description: $("description").value, title: $("title").value }) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (r) {
        if (!r.ok) { out.innerHTML = '<div class="alert alert-warning mb-0">' + esc(r.j.error) + '</div>'; return; }
        var a = r.j;
        $("required_skills").value = a.required_skills.join(", ");
        $("preferred_skills").value = a.preferred_skills.join(", ");
        if (a.min_experience_years != null) $("min_experience_years").value = a.min_experience_years;
        if (a.education_level) $("required_education_level").value = a.education_level;
        if (a.education_field) $("required_education_field").value = a.education_field;
        if (a.certifications.length) $("required_certifications").value = a.certifications.join("\n");
        out.innerHTML = '<div class="alert alert-info mb-0"><strong>Requirements extracted.</strong> The fields below were filled in - review and edit them before saving. ' +
          'Only skills supported by the text are marked required; mentions elsewhere are listed as preferred.' +
          '<ul class="mb-0 mt-2 small">' + Object.keys(a.evidence.skills).slice(0, 8).map(function (k) { return "<li><strong>" + esc(k) + "</strong>: " + esc(a.evidence.skills[k]) + "</li>"; }).join("") + '</ul></div>';
      })
      .catch(function () { out.innerHTML = '<div class="alert alert-danger mb-0">Analysis failed. Please try again.</div>'; })
      .finally(function () { btn.disabled = false; btn.innerHTML = old; });
  });
})();
