(function () {
  "use strict";
  var csrf = (document.querySelector('meta[name="csrf-token"]') || {}).content || "";
  window.SH = { csrf: csrf };

  // sidebar (mobile)
  var sb = document.getElementById("sidebar"), scrim = document.getElementById("scrim");
  document.querySelectorAll("[data-toggle-sidebar]").forEach(function (b) {
    b.addEventListener("click", function () { sb.classList.toggle("open"); scrim.classList.toggle("show"); });
  });
  if (scrim) scrim.addEventListener("click", function () { sb.classList.remove("open"); scrim.classList.remove("show"); });

  // confirmation dialog for destructive forms: <form data-confirm="...">
  var modalEl = document.getElementById("confirmModal"), pending = null;
  if (modalEl && window.bootstrap) {
    var modal = new bootstrap.Modal(modalEl);
    document.querySelectorAll("form[data-confirm]").forEach(function (f) {
      f.addEventListener("submit", function (e) {
        if (f.dataset.confirmed) return;
        e.preventDefault(); pending = f;
        modalEl.querySelector("[data-msg]").textContent = f.dataset.confirm;
        modal.show();
      });
    });
    modalEl.querySelector("[data-ok]").addEventListener("click", function () {
      if (pending) { pending.dataset.confirmed = "1"; modal.hide(); pending.requestSubmit ? pending.requestSubmit() : pending.submit(); }
    });
  }

  // loading state on submit: <form data-loading="Working...">
  document.querySelectorAll("form[data-loading]").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      if (e.defaultPrevented) return;
      var btn = f.querySelector('button[type="submit"],button:not([type])');
      if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spin"></span> ' + f.dataset.loading; }
    });
  });

  // auto-dismiss flash alerts
  document.querySelectorAll(".alert[data-auto]").forEach(function (a) {
    setTimeout(function () { a.classList.remove("show"); setTimeout(function () { a.remove(); }, 300); }, 6000);
  });

  // candidate compare checkboxes on results page
  var cmp = document.getElementById("compareBtn");
  if (cmp) {
    var boxes = document.querySelectorAll(".cmp-box");
    var update = function () {
      var ids = Array.prototype.filter.call(boxes, function (b) { return b.checked; }).map(function (b) { return b.value; });
      boxes.forEach(function (b) { if (!b.checked) b.disabled = ids.length >= 5; });
      cmp.classList.toggle("disabled", ids.length < 2);
      cmp.href = cmp.dataset.base + "&ids=" + ids.join(",");
      cmp.querySelector("span").textContent = ids.length;
    };
    boxes.forEach(function (b) { b.addEventListener("change", update); }); update();
  }
})();
