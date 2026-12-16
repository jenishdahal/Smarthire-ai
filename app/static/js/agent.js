(function () {
  var log = document.getElementById("chatLog");
  if (!log) return;
  var form = document.getElementById("chatForm"), input = document.getElementById("chatInput"), send = document.getElementById("chatSend");
  var convId = log.dataset.conv ? parseInt(log.dataset.conv, 10) : null;
  var jobSel = document.getElementById("ctxJob"), candSel = document.getElementById("ctxCand");
  var esc = function (s) { var d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; };
  function fmt(t) {  // escape first, then allow **bold**, *italic* and "- " bullets
    var s = esc(t).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
    return s.split("\n").map(function (l) { return /^- /.test(l) ? "&bull; " + l.slice(2) : l; }).join("<br>");
  }
  function bar(v) { var c = v >= 70 ? "high" : v >= 45 ? "mid" : "low"; return '<div class="sbar ' + c + '"><div class="track"><div class="fill" style="width:' + v + '%"></div></div><span class="val">' + v.toFixed(1) + '%</span></div>'; }
  function chips(a, cls) { return (a || []).map(function (s) { return '<span class="chip ' + cls + '">' + esc(s) + "</span>"; }).join(""); }
  function table(p) {
    if (!p) return "";
    var rows = p.rows || [];
    if (p.type === "ranking" || p.type === "recommendations") {
      var rec = p.type === "recommendations";
      return '<div class="table-responsive"><table class="table table-sm"><thead><tr><th>#</th><th>' + (rec ? "Job" : "Candidate") + '</th><th>Score</th><th>' + (p.show_missing ? "Missing required" : "Matched skills") + "</th><th></th></tr></thead><tbody>" +
        rows.map(function (r, i) {
          var name = rec ? '<a href="/jobs/' + r.job_id + '">' + esc(r.job_title) + "</a>" : '<a href="/candidates/' + r.candidate_id + '">' + esc(r.name) + "</a>";
          return "<tr><td>" + (i + 1) + "</td><td>" + name + "</td><td>" + bar(r.final_score) + "</td><td>" +
            (p.show_missing ? chips(r.missing_skills, "miss") : chips((r.matched_skills || []).slice(0, 5), "ok")) +
            '</td><td>' + (r.result_id ? '<a href="/matching/result/' + r.result_id + '">Why?</a>' : "") + "</td></tr>";
        }).join("") + "</tbody></table></div>";
    }
    if (p.type === "candidates") {
      return '<div class="table-responsive"><table class="table table-sm"><thead><tr><th>Candidate</th><th>Exp.</th><th>Skills</th></tr></thead><tbody>' +
        rows.map(function (r) { return '<tr><td><a href="/candidates/' + r.id + '">' + esc(r.name) + "</a></td><td>" + (r.experience_years == null ? "?" : r.experience_years + " y") + "</td><td>" + chips((r.skills || []).slice(0, 6), "") + "</td></tr>"; }).join("") + "</tbody></table></div>";
    }
    if (p.type === "jobs") {
      return '<div class="table-responsive"><table class="table table-sm"><thead><tr><th>Job</th><th>Status</th><th>Required skills</th></tr></thead><tbody>' +
        rows.map(function (r) { return '<tr><td><a href="/jobs/' + r.id + '">' + esc(r.title) + "</a></td><td>" + esc(r.status) + "</td><td>" + chips(r.required_skills.slice(0, 5), "") + "</td></tr>"; }).join("") + "</tbody></table></div>";
    }
    if (p.type === "explanation" && p.row) {
      var r = p.row;
      return '<div class="mt-2"><a class="btn btn-sm btn-outline-primary" href="/matching/result/' + r.result_id + '">Open full explanation</a></div>';
    }
    return "";
  }
  function add(role, html, meta) {
    var d = document.createElement("div"); d.className = "msg " + (role === "user" ? "user" : "bot");
    d.innerHTML = html + (meta ? '<div class="meta">' + meta + "</div>" : ""); log.appendChild(d); log.scrollTop = log.scrollHeight; return d;
  }
  function botHtml(m) {
    var trace = (m.tool_calls || []).map(function (t) { return esc(t.tool) + (t.ok ? " ✓" : " ✗") + " " + t.ms + "ms"; }).join(" → ");
    return add("bot", fmt(m.reply) + table(m.payload), '<span class="pill pill-gray">' + esc(m.mode) + "</span>" + (trace ? ' <span class="tool-trace">tools: ' + trace + "</span>" : ""));
  }
  if (log.dataset.conv) {
    fetch("/agent/api/conversation/" + log.dataset.conv).then(function (r) { return r.json(); }).then(function (c) {
      c.messages.forEach(function (m) { if (m.role === "user") add("user", esc(m.content)); else botHtml({ reply: m.content, payload: m.payload, tool_calls: m.tool_calls, mode: m.mode }); });
    });
  }
  function post(text) {
    add("user", esc(text)); input.value = ""; send.disabled = true;
    var wait = add("bot", '<span class="spin"></span> Working with approved tools...');
    fetch("/agent/api/message", { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": SH.csrf, "X-Requested-With": "fetch" },
      body: JSON.stringify({ message: text, conversation_id: convId, job_id: jobSel.value || null, candidate_id: candSel.value || null }) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (r) {
        wait.remove();
        if (!r.ok) { add("bot", '<span class="text-danger">' + esc(r.j.error || "Request failed") + "</span>"); return; }
        convId = r.j.conversation_id; log.dataset.conv = convId; botHtml(r.j);
        if (r.j.context) { if (r.j.context.job_id) jobSel.value = r.j.context.job_id; if (r.j.context.candidate_id) candSel.value = r.j.context.candidate_id; }
      })
      .catch(function () { wait.remove(); add("bot", '<span class="text-danger">Network error. Please try again.</span>'); })
      .finally(function () { send.disabled = false; input.focus(); });
  }
  form.addEventListener("submit", function (e) { e.preventDefault(); var t = input.value.trim(); if (t) post(t); });
  input.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } });
  document.querySelectorAll(".suggest").forEach(function (b) { b.addEventListener("click", function () { input.value = b.dataset.q; input.focus(); }); });
  var del = document.getElementById("delConv");
  if (del) del.addEventListener("click", function () {
    fetch("/agent/api/conversation/" + del.dataset.id + "/delete", { method: "POST", headers: { "X-CSRFToken": SH.csrf, "X-Requested-With": "fetch" } }).then(function () { location.href = "/agent/"; });
  });
})();
