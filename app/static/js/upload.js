(function () {
  var dz = document.getElementById("dropzone"), input = document.getElementById("fileInput");
  if (!dz) return;
  var list = document.getElementById("queue"), btn = document.getElementById("startBtn"), files = [];
  var esc = function (s) { var d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; };
  function render() {
    list.innerHTML = files.map(function (f, i) {
      return '<tr id="row' + i + '"><td class="text-break">' + esc(f.file.name) + '<div class="small text-muted">' + (f.file.size / 1024).toFixed(0) + ' KB</div></td>' +
        '<td style="min-width:150px"><div class="progress" style="height:6px"><div class="progress-bar" style="width:' + f.pct + '%"></div></div></td>' +
        '<td class="small" data-status>' + f.html + '</td></tr>';
    }).join("");
    btn.disabled = !files.some(function (f) { return !f.done; });
    document.getElementById("queueCard").classList.toggle("d-none", !files.length);
  }
  function add(fs) {
    Array.prototype.forEach.call(fs, function (file) { files.push({ file: file, pct: 0, done: false, html: '<span class="pill pill-gray">Queued</span>' }); });
    render();
  }
  dz.addEventListener("click", function () { input.click(); });
  dz.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); } });
  input.addEventListener("change", function () { add(input.files); input.value = ""; });
  ["dragenter", "dragover"].forEach(function (ev) { dz.addEventListener(ev, function (e) { e.preventDefault(); dz.classList.add("drag"); }); });
  ["dragleave", "drop"].forEach(function (ev) { dz.addEventListener(ev, function (e) { e.preventDefault(); dz.classList.remove("drag"); }); });
  dz.addEventListener("drop", function (e) { add(e.dataTransfer.files); });

  var pillFor = { ok: "pill-green", duplicate: "pill-amber", needs_ocr: "pill-amber", failed: "pill-red", rejected: "pill-red" };
  var labelFor = { ok: "Processed", duplicate: "Duplicate", needs_ocr: "OCR required", failed: "Failed", rejected: "Rejected" };
  function send(i) {
    return new Promise(function (resolve) {
      var f = files[i]; if (f.done) return resolve();
      var fd = new FormData(); fd.append("resumes", f.file);
      var x = new XMLHttpRequest(); x.open("POST", document.getElementById("uploadForm").action);
      x.setRequestHeader("X-CSRFToken", SH.csrf); x.setRequestHeader("X-Requested-With", "fetch");
      f.html = '<span class="spin"></span> Uploading...'; render();
      x.upload.onprogress = function (e) { if (e.lengthComputable) { f.pct = Math.round(e.loaded / e.total * 100); render(); } };
      x.onload = function () {
        f.done = true; f.pct = 100;
        try {
          var r = JSON.parse(x.responseText).results[0];
          f.html = '<span class="pill ' + pillFor[r.status] + '">' + labelFor[r.status] + '</span> <span class="text-muted">' + esc(r.message) + '</span>' +
            (r.candidate_id ? ' <a href="/candidates/' + r.candidate_id + '">Open profile</a>' : "");
        } catch (e) { f.html = '<span class="pill pill-red">Error</span> Unexpected server response (try reloading the page).'; }
        render(); resolve();
      };
      x.onerror = function () { f.done = true; f.html = '<span class="pill pill-red">Failed</span> Network error.'; render(); resolve(); };
      x.send(fd);
    });
  }
  btn.addEventListener("click", function () {
    btn.disabled = true;
    var chain = Promise.resolve();
    files.forEach(function (f, i) { chain = chain.then(function () { return send(i); }); });
    chain.then(function () { document.getElementById("doneNote").classList.remove("d-none"); });
  });
})();
