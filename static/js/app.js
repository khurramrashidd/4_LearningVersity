/* PadhaiDost front end, shared by every page: theme, confirm, share, read aloud,
   Google sign-in (Firebase), synced-copy delete, report boxes and the PWA. */
(function () {
  "use strict";
  document.documentElement.classList.add("js");
  var PD = window.PD || { lang: "en", speech: "en-IN", i18n: {} };
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var SPEECH = { en: "en-IN", hi: "hi-IN", ur: "ur-IN" };

  function toast(msg) {
    var t = $("[data-toast]"); if (!t || !msg) return;
    t.textContent = msg; t.hidden = false;
    clearTimeout(toast._t); toast._t = setTimeout(function () { t.hidden = true; }, 3200);
  }
  function esc(s) { var d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; }
  function postJSON(url, body) {
    return fetch(url, { method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRF": PD.csrf }, body: JSON.stringify(body || {}) })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, status: r.status, j: j }; });
      });
  }
  function store(key, value) {
    try {
      if (value === undefined) return JSON.parse(localStorage.getItem(key) || "null");
      if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, JSON.stringify(value));
    } catch (e) { /* private mode or full storage */ }
    return null;
  }
  function voiceFor(code) {
    if (!("speechSynthesis" in window)) return null;
    var want = (SPEECH[code] || code || "en-IN").toLowerCase(), two = want.slice(0, 2);
    var voices = window.speechSynthesis.getVoices();
    return voices.filter(function (v) { return v.lang.replace("_", "-").toLowerCase() === want; })[0] ||
      voices.filter(function (v) { return v.lang.toLowerCase().indexOf(two) === 0; })[0] ||
      (two === "ur" ? voices.filter(function (v) { return v.lang.toLowerCase().indexOf("hi") === 0; })[0] : null) || null;
  }
  function speak(text, code) {
    if (!("speechSynthesis" in window) || !text) { toast(PD.i18n.noVoice); return false; }
    var synth = window.speechSynthesis; synth.cancel();
    var u = new SpeechSynthesisUtterance(text), v = voiceFor(code || PD.lang);
    u.lang = SPEECH[code] || PD.speech; if (v) u.voice = v; u.rate = 0.9;
    synth.speak(u); return true;
  }
  window.PDUI = { toast: toast, esc: esc, postJSON: postJSON, store: store, speak: speak, $: $, $$: $$ };

  /* ---------------- theme */
  $$("[data-theme-toggle]").forEach(function (b) {
    b.addEventListener("click", function () {
      var now = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = now;
      try { localStorage.setItem("pd_theme", now); } catch (e) { /* ignore */ }
      document.dispatchEvent(new CustomEvent("pd:theme"));
    });
  });

  /* ---------------- confirm before a destructive form is sent */
  document.addEventListener("submit", function (e) {
    var f = e.target.closest("[data-confirm]");
    if (f && !window.confirm(f.dataset.confirm)) e.preventDefault();
  }, true);

  /* ---------------- share */
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-share]"); if (!b) return;
    var url = b.dataset.shareUrl || location.href, text = b.dataset.shareText || "";
    if (navigator.share) {
      navigator.share({ title: document.title, text: text, url: url }).catch(function () {});
    } else if (navigator.clipboard) {
      navigator.clipboard.writeText((text ? text + " " : "") + url).then(function () { toast(PD.i18n.copied); });
    }
  });

  /* ---------------- read aloud: data-speak holds the text, data-speak-lang its language */
  if ("speechSynthesis" in window) window.speechSynthesis.getVoices();
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-speak]"); if (!b) return;
    speak(b.dataset.speak, b.dataset.speakLang || PD.lang);
  });

  /* ---------------- report boxes open on demand */
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-report-open]"); if (!b) return;
    var box = b.parentNode.querySelector("[data-report-box]"); if (box) { box.hidden = !box.hidden; b.setAttribute("aria-expanded", String(!box.hidden)); }
  });

  /* ---------------- profile: delete the synced copy */
  var delRec = $("[data-records-delete]");
  if (delRec) delRec.addEventListener("click", function () {
    if (!window.confirm(PD.i18n.confirmDelete)) return;
    postJSON("/me/records/delete", {}).then(function (r) {
      if (r.ok) { store("pd_sync", null); toast(PD.i18n.syncOff); delRec.hidden = true; }
    });
  });

  /* ---------------- Google sign-in (Firebase Authentication) */
  var gBtn = $("[data-google-signin]");
  if (gBtn) gBtn.addEventListener("click", function () {
    if (!window.firebase || !window.PD_FIREBASE) return;
    if (!window.firebase.apps.length) window.firebase.initializeApp(window.PD_FIREBASE);
    var provider = new window.firebase.auth.GoogleAuthProvider();
    provider.setCustomParameters({ prompt: "select_account" });
    window.firebase.auth().signInWithPopup(provider)
      .then(function (cred) { return cred.user.getIdToken(); })
      .then(function (token) { return postJSON("/auth/google", { token: token, next: gBtn.dataset.next }); })
      .then(function (r) { if (r.ok) location.href = r.j.next || "/dashboard"; else toast(r.j.error || "Error"); })
      .catch(function (err) { if (!err || err.code !== "auth/popup-closed-by-user") toast((err && err.message) || "Error"); });
  });

  /* ---------------- PWA */
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () { navigator.serviceWorker.register("/sw.js").catch(function () {}); });
  }
  var deferred = null, installBtn = $("[data-install]");
  window.addEventListener("beforeinstallprompt", function (e) { e.preventDefault(); deferred = e; if (installBtn) installBtn.hidden = false; });
  if (installBtn) installBtn.addEventListener("click", function () {
    if (!deferred) return; deferred.prompt(); deferred.userChoice.finally(function () { deferred = null; installBtn.hidden = true; });
  });
})();
