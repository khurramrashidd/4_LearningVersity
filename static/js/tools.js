/* PadhaiDost learning tools. Everything a learner makes (scores, streak days, tasks, focus
   sessions, flashcard decks and progress) is kept in this browser's localStorage; an
   optional private copy can be synced to the learner's account. */
(function () {
  "use strict";
  var PD = window.PD || { lang: "en", i18n: {} }, UI = window.PDUI;
  if (!UI) return;
  var $ = UI.$, $$ = UI.$$, esc = UI.esc, toast = UI.toast, postJSON = UI.postJSON;
  var KEYS = ["scores", "days", "tasks", "pomo", "decks", "fc"];

  function get(k, dflt) { var v = UI.store("pd_" + k); return v == null ? dflt : v; }
  function put(k, v) { UI.store("pd_" + k, v); scheduleSync(); }
  function json(id) { var n = document.getElementById(id); if (!n) return {}; try { return JSON.parse(n.textContent); } catch (e) { return {}; } }
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function dayStr(d) { d = d || new Date(); return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()); }
  function addDays(s, n) { var d = new Date(s + "T12:00:00"); d.setDate(d.getDate() + n); return dayStr(d); }
  function fmt(s, p) { return String(s || "").replace(/\{(\w+)\}/g, function (m, k) { return p && p[k] != null ? p[k] : m; }); }
  function shuffle(a) { for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)), t = a[i]; a[i] = a[j]; a[j] = t; } return a; }

  /* ================================================================ streak */
  function markDay() {
    var days = get("days", []), today = dayStr();
    if (days.indexOf(today) < 0) { days.push(today); days = days.slice(-400); put("days", days); }
  }
  function streak() {
    var set = {}; get("days", []).forEach(function (d) { set[d] = 1; });
    var d = dayStr(), n = 0;
    if (!set[d]) d = addDays(d, -1);
    while (set[d]) { n++; d = addDays(d, -1); }
    return n;
  }
  function paintStreak() {
    var n = streak();
    $$("[data-streak]").forEach(function (el) { el.textContent = n; });
    $$("[data-streak-chip]").forEach(function (el) { el.textContent = n ? (PD.i18n.streak || "") + ": " + n : ""; el.hidden = !n; });
    $$("[data-streak-line]").forEach(function (el) { el.textContent = n ? (PD.i18n.streak || "") + ": " + n : ""; });
    var strip = $("[data-week-strip]");
    if (strip) {
      var set = {}; get("days", []).forEach(function (x) { set[x] = 1; });
      var html = "";
      for (var i = 6; i >= 0; i--) {
        var ds = addDays(dayStr(), -i), d = new Date(ds + "T12:00:00");
        var label = d.toLocaleDateString(PD.lang === "en" ? "en-IN" : PD.lang + "-IN", { weekday: "narrow" });
        html += '<span class="' + (set[ds] ? "on" : "") + '" title="' + ds + '">' + esc(label) + "</span>";
      }
      strip.innerHTML = html;
    }
    var badges = $("[data-badges]");
    if (badges) {
      var labels = {}; try { labels = JSON.parse(badges.dataset.labels || "{}"); } catch (e) { labels = {}; }
      var best = bestStreak();
      badges.innerHTML = [3, 7, 30, 100].map(function (b) {
        return '<span class="badge-pill' + (best >= b ? " got" : "") + '">' + esc(labels[b] || b) + "</span>";
      }).join("");
    }
  }
  function bestStreak() {
    var days = get("days", []).slice().sort(), best = 0, run = 0, prev = "";
    days.forEach(function (d) { run = prev && addDays(prev, 1) === d ? run + 1 : 1; best = Math.max(best, run); prev = d; });
    return best;
  }

  /* ================================================================ scores */
  function saveScore(mode, score, total, extra) {
    var list = get("scores", []);
    var rec = { mode: mode, score: +score, total: +total, at: new Date().toISOString() };
    if (extra) Object.keys(extra).forEach(function (k) { rec[k] = extra[k]; });
    if (mode === "daily" && list.some(function (s) { return s.mode === "daily" && s.day === rec.day; })) return false;
    list.push(rec); put("scores", list.slice(-200)); markDay(); paintStreak(); return true;
  }
  var result = $("[data-result]");
  if (result) {
    var r = result.dataset;
    if (r.mode === "daily") saveScore("daily", r.score, r.total, { day: r.day || dayStr() });
    var sb = $("[data-save-score]", result);
    if (sb) {
      if (r.mode === "daily") sb.hidden = true;
      sb.addEventListener("click", function () { saveScore(r.mode || "practice", r.score, r.total); sb.disabled = true; toast(PD.i18n.saved); });
    }
  }

  /* ================================================================ quiz forms */
  $$("[data-quiz-form]").forEach(function (form) {
    if (form.dataset.instant) {
      form.addEventListener("change", function (e) {
        var input = e.target; if (!input.name || input.name.indexOf("a_") !== 0) return;
        var item = input.closest(".quiz-item"); if (!item || item.dataset.done) return;
        item.dataset.done = "1";
        postJSON("/api/check", { id: item.dataset.qid, i: +input.value, lang: PD.lang }).then(function (res) {
          var row = res.ok && res.j.results && res.j.results[0];
          if (!row) { item.dataset.done = ""; toast(PD.i18n.netFail); return; }
          showResult(item, row);
        }).catch(function () { item.dataset.done = ""; toast(PD.i18n.netFail); });
      });
    }
    if (form.dataset.mock !== undefined) {
      form.addEventListener("submit", function (e) {
        if (form.dataset.timeUp) return;
        var unanswered = $$(".quiz-item", form).filter(function (q) { return !$("input:checked", q); }).length;
        if (unanswered && !window.confirm(PD.i18n.mockAll)) e.preventDefault();
      });
    }
  });
  function showResult(item, row) {
    $$(".opt", item).forEach(function (lab) {
      var v = +$("input", lab).value;
      lab.classList.toggle("is-answer", v === row.answer);
      lab.classList.toggle("is-chosen", v === row.chosen);
      $("input", lab).disabled = true;
    });
    item.classList.add(row.ok ? "right" : "wrong");
    var fb = $("[data-feedback]", item);
    fb.innerHTML = "<b>" + esc(row.ok ? PD.i18n.right : PD.i18n.wrong) + "</b> " +
      (row.ok ? "" : esc(PD.i18n.answer) + " <b>" + esc(row.answer_text) + "</b>. ") + esc(row.explanation || "");
    fb.hidden = false;
  }

  /* timer for mock tests and timed class quizzes */
  var timer = $("[data-timer]");
  if (timer) {
    var mins = +timer.dataset.minutes || 0, left = $("[data-timer-left]", timer), form = $("[data-quiz-form]");
    if (mins > 0 && form) {
      var end = Date.now() + mins * 60000;
      var tick = function () {
        var s = Math.max(0, Math.round((end - Date.now()) / 1000));
        left.textContent = Math.floor(s / 60) + ":" + pad(s % 60);
        timer.classList.toggle("low", s <= 120);
        if (s <= 0) {
          clearInterval(iv); toast(PD.i18n.timeUp); form.dataset.timeUp = "1";
          if (form.requestSubmit) form.requestSubmit(); else form.submit();
        }
      };
      var iv = setInterval(tick, 1000); tick();
    } else if (mins <= 0) { timer.hidden = true; }
  }

  /* ================================================================ client-side question cards (trivia, AI) */
  function renderLocalQuiz(out, questions, mode) {
    if (!questions.length) { out.innerHTML = '<p class="empty">' + esc(PD.i18n.aiNone) + "</p>"; return; }
    out.innerHTML = questions.map(function (q, n) {
      var order = shuffle(q.options.map(function (_, i) { return i; }));
      return '<fieldset class="card quiz-item" data-local="' + n + '"><legend class="quiz-q-text"><span class="qnum">' + (n + 1) + "</span> " +
        esc(q.q) + '</legend><div class="opts">' + order.map(function (i) {
          return '<label class="opt"><input type="radio" name="l' + n + '" value="' + i + '"> <span>' + esc(q.options[i]) + "</span></label>";
        }).join("") + '</div><div class="quiz-feedback" data-feedback hidden></div></fieldset>';
    }).join("") + '<div class="card score-card" data-local-score hidden></div>';
    var done = 0, right = 0;
    out.onchange = function (e) {
      var input = e.target, item = input.closest("[data-local]"); if (!item || item.dataset.done) return;
      item.dataset.done = "1"; done++;
      var q = questions[+item.dataset.local], chosen = +input.value, ok = chosen === q.answer;
      if (ok) right++;
      showResult(item, { answer: q.answer, chosen: chosen, ok: ok, answer_text: q.options[q.answer], explanation: q.explanation });
      if (done === questions.length) {
        var box = $("[data-local-score]", out);
        box.innerHTML = '<p class="score-big">' + right + " / " + questions.length + "</p>";
        box.hidden = false; saveScore(mode, right, questions.length);
      }
    };
  }

  /* Open Trivia DB (free, English, no key) */
  var tGo = $("[data-trivia-go]");
  if (tGo) tGo.addEventListener("click", function () {
    var out = $("[data-trivia-out]"), cat = $("[data-trivia-cat]").value;
    tGo.disabled = true; out.innerHTML = '<p class="typing">' + esc(PD.i18n.loading) + "</p>";
    fetch("https://opentdb.com/api.php?amount=10&type=multiple&encode=url3986&category=" + encodeURIComponent(cat))
      .then(function (r) { return r.json(); })
      .then(function (j) {
        var d = function (s) { try { return decodeURIComponent(s); } catch (e) { return s; } };
        var qs = (j.results || []).map(function (x) {
          var opts = x.incorrect_answers.map(d).concat([d(x.correct_answer)]);
          return { q: d(x.question), options: opts, answer: opts.length - 1, explanation: "" };
        });
        renderLocalQuiz(out, qs, "trivia");
      })
      .catch(function () { out.innerHTML = '<p class="empty">' + esc(PD.i18n.netFail) + "</p>"; })
      .finally(function () { tGo.disabled = false; });
  });

  /* AI practice */
  var aiForm = $("[data-ai-practice]");
  if (aiForm) aiForm.addEventListener("submit", function (e) {
    e.preventDefault();
    var out = $("[data-ai-out]"), btn = $("button[type=submit]", aiForm), fd = new FormData(aiForm);
    btn.disabled = true; out.innerHTML = '<p class="typing">' + esc(PD.i18n.aiWorking) + "</p>";
    postJSON("/api/practice/ai", { topic: fd.get("topic"), level: fd.get("level"), n: +fd.get("n"), lang: PD.lang })
      .then(function (res) {
        var j = res.j || {};
        if (j.questions && j.questions.length) {
          renderLocalQuiz(out, j.questions.map(function (q) { return { q: q.q, options: q.options, answer: q.answer, explanation: q.explanation }; }), "ai");
          out.insertAdjacentHTML("afterbegin", '<p class="flash flash-info small">' + esc(PD.i18n.aiNote) + "</p>");
        } else if (j.fallback && j.fallback.length) {
          out.innerHTML = '<p class="flash flash-info small">' + esc(j.error || PD.i18n.aiNone) + '</p><form class="quiz-form" data-fallback>' +
            j.fallback.map(function (q, n) {
              return '<fieldset class="card quiz-item" data-qid="' + esc(q.id) + '"><legend class="quiz-q-text"><span class="qnum">' + (n + 1) +
                "</span> " + esc(q.q) + '</legend><div class="opts">' + q.opts.map(function (o) {
                  return '<label class="opt"><input type="radio" name="a_' + esc(q.id) + '" value="' + o.i + '"> <span>' + esc(o.text) + "</span></label>";
                }).join("") + '</div><div class="quiz-feedback" data-feedback hidden></div></fieldset>';
            }).join("") + "</form>";
          var ff = $("[data-fallback]", out);
          ff.addEventListener("change", function (ev) {
            var item = ev.target.closest(".quiz-item"); if (!item || item.dataset.done) return; item.dataset.done = "1";
            postJSON("/api/check", { id: item.dataset.qid, i: +ev.target.value, lang: PD.lang }).then(function (r) {
              var row = r.ok && r.j.results && r.j.results[0]; if (row) showResult(item, row);
            });
          });
        } else { out.innerHTML = '<p class="empty">' + esc(j.error || PD.i18n.aiNone) + "</p>"; }
      })
      .catch(function () { out.innerHTML = '<p class="empty">' + esc(PD.i18n.netFail) + "</p>"; })
      .finally(function () { btn.disabled = false; });
  });

  /* AI tutor */
  var tutorForm = $("[data-tutor-form]");
  if (tutorForm) tutorForm.addEventListener("submit", function (e) {
    e.preventDefault();
    var out = $("[data-tutor-out]"), crisis = $("[data-tutor-crisis]"), speakBtn = $("[data-speak-out]");
    var btn = $("button[type=submit]", tutorForm), fd = new FormData(tutorForm);
    btn.disabled = true; out.hidden = false; crisis.hidden = true; speakBtn.hidden = true;
    out.innerHTML = '<p class="typing">' + esc(PD.i18n.aiWorking) + "</p>";
    postJSON("/api/tutor", { question: fd.get("question"), mode: fd.get("mode"), level: fd.get("level"), lang: PD.lang })
      .then(function (res) {
        var j = res.j || {};
        if (j.crisis) { out.hidden = true; crisis.hidden = false; return; }
        if (!j.text) { out.innerHTML = '<p class="muted">' + esc(j.error || PD.i18n.aiNone) + "</p>"; return; }
        out.innerHTML = j.text.split(/\n+/).map(function (p) { return "<p>" + esc(p.replace(/^[*#\-\s]+/, "")) + "</p>"; }).join("");
        speakBtn.hidden = false; speakBtn.dataset.speak = out.textContent; speakBtn.dataset.speakLang = PD.lang;
        markDay(); paintStreak();
      })
      .catch(function () { out.innerHTML = '<p class="muted">' + esc(PD.i18n.netFail) + "</p>"; })
      .finally(function () { btn.disabled = false; });
  });

  /* ================================================================ planner */
  var PT = json("planner-text");
  var taskForm = $("[data-task-form]");
  function paintTasks() {
    var list = $("[data-task-list]"), done = $("[data-task-done]"); if (!list) return;
    var tasks = get("tasks", []), today = dayStr();
    var open = tasks.filter(function (t) { return !t.done; }).sort(function (a, b) { return (a.due || "9").localeCompare(b.due || "9"); });
    var row = function (t) {
      var late = !t.done && t.due && t.due < today;
      return '<li class="' + (late ? "late" : "") + '"><label class="checkline"><input type="checkbox" data-task="' + t.id + '"' + (t.done ? " checked" : "") + "> <span><b>" +
        esc(t.title) + "</b><small>" + esc((PT.subjects || {})[t.subject] || "") + (t.due ? " · " + esc(t.due === today ? PT.today : t.due) : "") +
        (late ? " · " + esc(PT.late) : "") + '</small></span></label><button class="iconbtn small-x" type="button" data-task-del="' + t.id + '" aria-label="' + esc(PT.del) + '">×</button></li>';
    };
    list.innerHTML = open.length ? open.map(row).join("") : '<li class="muted">' + esc(list.dataset.empty) + "</li>";
    done.innerHTML = tasks.filter(function (t) { return t.done; }).slice(-30).reverse().map(row).join("");
  }
  if (taskForm) {
    taskForm.addEventListener("submit", function (e) {
      e.preventDefault();
      var fd = new FormData(taskForm), title = String(fd.get("title") || "").trim(); if (!title) return;
      var tasks = get("tasks", []);
      tasks.push({ id: Date.now().toString(36), title: title.slice(0, 80), subject: fd.get("subject"), due: fd.get("due") || "", done: false });
      put("tasks", tasks.slice(-300)); taskForm.reset(); taskForm.querySelector("[name=due]").value = dayStr(); paintTasks();
    });
    document.addEventListener("change", function (e) {
      var id = e.target.dataset && e.target.dataset.task; if (!id) return;
      var tasks = get("tasks", []);
      tasks.forEach(function (t) { if (t.id === id) { t.done = e.target.checked; if (t.done) { t.doneAt = dayStr(); markDay(); } } });
      put("tasks", tasks); paintTasks(); paintStreak();
    });
    document.addEventListener("click", function (e) {
      var id = e.target.closest("[data-task-del]"); if (!id) return;
      put("tasks", get("tasks", []).filter(function (t) { return t.id !== id.dataset.taskDel; })); paintTasks();
    });
    paintTasks();
  }
  var scoreList = $("[data-score-list]");
  if (scoreList) {
    var sc = get("scores", []).slice(-12).reverse();
    scoreList.innerHTML = sc.length ? '<ul class="rows small">' + sc.map(function (s) {
      var pct = s.total ? Math.round(100 * s.score / s.total) : 0;
      return "<li><span>" + esc((PT.modes || {})[s.mode] || s.mode) + " · " + esc(String(s.at).slice(0, 10)) + "</span><b>" + s.score + "/" + s.total + " (" + pct + "%)</b></li>";
    }).join("") + "</ul>" : '<p class="muted">' + esc(scoreList.dataset.empty) + "</p>";
  }

  /* Pomodoro focus timer */
  var pomo = $("[data-pomo]");
  if (pomo) {
    var pTime = $("[data-pomo-time]", pomo), pLabel = $("[data-pomo-label]", pomo), pStart = $("[data-pomo-start]", pomo);
    var pFocus = $("[data-pomo-focus]", pomo), pBreak = $("[data-pomo-break]", pomo), pCount = $("[data-pomo-count]", pomo);
    var phase = "focus", remaining = (+pFocus.value || 25) * 60, running = null, endAt = 0;
    var count = function () { var p = get("pomo", {}); return p.day === dayStr() ? p.n : 0; };
    var show = function () {
      pTime.textContent = pad(Math.floor(remaining / 60)) + ":" + pad(remaining % 60);
      pLabel.textContent = phase === "focus" ? PT.focus : PT["break"];
      pomo.classList.toggle("on-break", phase !== "focus");
      pCount.textContent = count();
      pStart.lastChild.textContent = " " + (running ? PT.pause : PT.start);
    };
    var beep = function () {
      try { var a = new (window.AudioContext || window.webkitAudioContext)(), o = a.createOscillator(); o.frequency.value = 660; o.connect(a.destination); o.start(); setTimeout(function () { o.stop(); a.close(); }, 450); } catch (e) { /* no audio */ }
    };
    var finish = function () {
      clearInterval(running); running = null; beep();
      if (phase === "focus") {
        put("pomo", { day: dayStr(), n: count() + 1 }); markDay(); paintStreak();
        phase = "break"; remaining = (+pBreak.value || 5) * 60;
      } else { phase = "focus"; remaining = (+pFocus.value || 25) * 60; }
      toast(pLabel.textContent); show();
    };
    pStart.addEventListener("click", function () {
      if (running) { clearInterval(running); running = null; show(); return; }
      endAt = Date.now() + remaining * 1000;
      running = setInterval(function () {
        remaining = Math.max(0, Math.round((endAt - Date.now()) / 1000)); show();
        if (remaining <= 0) finish();
      }, 500);
      show();
    });
    $("[data-pomo-reset]", pomo).addEventListener("click", function () {
      clearInterval(running); running = null; phase = "focus"; remaining = (+pFocus.value || 25) * 60; show();
    });
    [pFocus, pBreak].forEach(function (inp) { inp.addEventListener("change", function () { if (!running) { remaining = ((phase === "focus" ? +pFocus.value : +pBreak.value) || 5) * 60; show(); } }); });
    show();
  }

  /* ================================================================ flashcards (Leitner boxes) */
  var stage = $("[data-fc-stage]");
  if (stage) {
    var FT = json("fc-text"), BUILTIN = json("fc-decks") || [], INTERVAL = [0, 1, 3, 7, 16, 35];
    var tr = function (v) { return v && typeof v === "object" ? (v[FT.lang] || v.en) : v; };
    var mine = function () { return get("decks", []); };
    var all = function () {
      return BUILTIN.map(function (d) { return { id: d.id, name: tr(d.name), cards: d.cards, builtin: true }; })
        .concat(mine().map(function (d) { return { id: d.id, name: d.name, cards: d.cards, builtin: false }; }));
    };
    var current = null, queue = [], showing = null;
    var progress = function () { return get("fc", {}); };
    var due = function (deck) {
      var p = progress()[deck.id] || {}, today = dayStr();
      return deck.cards.map(function (_, i) { return i; }).filter(function (i) { return !p[i] || p[i].due <= today; });
    };
    var paintDecks = function () {
      var list = $("[data-deck-list]");
      list.innerHTML = all().map(function (d) {
        return '<li><button type="button" class="deck-btn' + (current && current.id === d.id ? " on" : "") + '" data-deck="' + esc(d.id) + '"><b>' + esc(d.name) +
          "</b><small>" + esc(fmt(FT.cards, { n: d.cards.length })) + " · " + esc(fmt(FT.due, { n: due(d).length })) + (d.builtin ? "" : " · " + esc(FT.mine)) + "</small></button></li>";
      }).join("");
    };
    var nextCard = function () {
      var front = $("[data-fc-front]"), back = $("[data-fc-back]"), grade = $("[data-fc-grade]"), doneBox = $("[data-fc-done]"), card = $("[data-fc-card]");
      back.hidden = true; grade.hidden = true;
      if (!current) { card.hidden = true; doneBox.hidden = true; return; }
      $("[data-fc-info]").textContent = current.name + " · " + fmt(FT.due, { n: queue.length });
      if (!queue.length) { card.hidden = true; doneBox.hidden = !current.cards.length; return; }
      card.hidden = false; doneBox.hidden = true;
      showing = queue[0];
      var c = current.cards[showing];
      front.textContent = c.f; back.textContent = c.b;
    };
    var openDeck = function (id) {
      current = all().filter(function (d) { return d.id === id; })[0] || null;
      queue = current ? shuffle(due(current)) : [];
      $("[data-fc-edit]").hidden = !current || current.builtin;
      paintCards(); paintDecks(); nextCard();
    };
    var paintCards = function () {
      var ul = $("[data-card-list]"); if (!current || current.builtin) { ul.innerHTML = ""; return; }
      ul.innerHTML = current.cards.map(function (c, i) {
        return "<li><span><b>" + esc(c.f) + "</b> → " + esc(c.b) + '</span><button class="iconbtn small-x" type="button" data-card-del="' + i + '">×</button></li>';
      }).join("");
    };
    var grade = function (good) {
      if (!current || showing == null) return;
      var all_ = progress(), p = all_[current.id] || {}, box = (p[showing] || { box: 0 }).box;
      box = good ? Math.min(box + 1, INTERVAL.length - 1) : 0;
      p[showing] = { box: box, due: addDays(dayStr(), INTERVAL[box]) };
      all_[current.id] = p; put("fc", all_);
      queue.shift(); if (!good) queue.push(showing);
      markDay(); paintStreak(); paintDecks(); nextCard();
    };
    $("[data-fc-card]").addEventListener("click", function () {
      var back = $("[data-fc-back]"); back.hidden = !back.hidden; $("[data-fc-grade]").hidden = back.hidden;
      if (!back.hidden) UI.speak(back.textContent, /[\u0900-\u097f]/.test(back.textContent) ? "hi" : /[\u0600-\u06ff]/.test(back.textContent) ? "ur" : "en");
    });
    $("[data-fc-again]").addEventListener("click", function () { grade(false); });
    $("[data-fc-good]").addEventListener("click", function () { grade(true); });
    document.addEventListener("keydown", function (e) {
      if (/input|textarea|select/i.test(e.target.tagName)) return;
      if (e.key === " ") { e.preventDefault(); $("[data-fc-card]").click(); }
      if (e.key === "1") grade(false);
      if (e.key === "2") grade(true);
    });
    $("[data-deck-list]").addEventListener("click", function (e) { var b = e.target.closest("[data-deck]"); if (b) openDeck(b.dataset.deck); });
    $("[data-deck-form]").addEventListener("submit", function (e) {
      e.preventDefault(); var name = String(new FormData(e.target).get("name") || "").trim(); if (!name) return;
      var decks = mine(), id = "my-" + Date.now().toString(36);
      decks.push({ id: id, name: name.slice(0, 50), cards: [] }); put("decks", decks); e.target.reset(); openDeck(id);
    });
    $("[data-card-form]").addEventListener("submit", function (e) {
      e.preventDefault(); if (!current || current.builtin) return;
      var fd = new FormData(e.target), f = String(fd.get("f") || "").trim(), b = String(fd.get("b") || "").trim(); if (!f || !b) return;
      var decks = mine(); decks.forEach(function (d) { if (d.id === current.id) d.cards.push({ f: f.slice(0, 120), b: b.slice(0, 200) }); });
      put("decks", decks); e.target.reset(); e.target.querySelector("[name=f]").focus(); openDeck(current.id);
    });
    $("[data-card-list]").addEventListener("click", function (e) {
      var b = e.target.closest("[data-card-del]"); if (!b || !current) return;
      var i = +b.dataset.cardDel, decks = mine();
      decks.forEach(function (d) { if (d.id === current.id) d.cards.splice(i, 1); });
      var p = progress(); delete p[current.id]; put("fc", p);
      put("decks", decks); openDeck(current.id);
    });
    $("[data-deck-delete]").addEventListener("click", function () {
      if (!current || current.builtin || !window.confirm(PD.i18n.confirmDelete)) return;
      put("decks", mine().filter(function (d) { return d.id !== current.id; }));
      var p = progress(); delete p[current.id]; put("fc", p);
      current = null; openDeck((BUILTIN[0] || {}).id);
    });
    openDeck((new URLSearchParams(location.search)).get("deck") || (BUILTIN[0] || {}).id);
  }

  /* ================================================================ first lessons (FLN) */
  var FLN = json("fln-data"), LT = json("learn-text");
  if (FLN.letters) {
    $$(".tabs [data-tab]").forEach(function (tab) {
      tab.addEventListener("click", function () {
        $$(".tabs [data-tab]").forEach(function (t) { t.classList.toggle("on", t === tab); t.setAttribute("aria-selected", String(t === tab)); });
        $$("[data-panel]").forEach(function (p) { p.hidden = p.dataset.panel !== tab.dataset.tab; });
      });
    });
    var letterLang = LT.lang || "en";
    var paintLetters = function () {
      var grid = $("[data-letter-grid]"), rows = FLN.letters[letterLang] || [];
      grid.dir = letterLang === "ur" ? "rtl" : "ltr";
      grid.innerHTML = rows.map(function (r, i) {
        var gap = letterLang === "hi" && i === FLN.hi_split ? " gap-before" : "";
        return '<button type="button" class="letter' + gap + '" lang="' + letterLang + '" data-speak="' + esc(r.w ? r.l + ", " + r.w : r.l) + '" data-speak-lang="' + letterLang + '"><b>' +
          esc(r.l) + "</b><small>" + esc(r.w || "") + "</small></button>";
      }).join("");
      $$("[data-letter-lang]").forEach(function (b) { b.classList.toggle("on-chip", b.dataset.letterLang === letterLang); });
    };
    $$("[data-letter-lang]").forEach(function (b) { b.addEventListener("click", function () { letterLang = b.dataset.letterLang; paintLetters(); }); });
    paintLetters();
    var numGrid = $("[data-num-grid]"), words = FLN.numbers[LT.lang] || FLN.numbers.en;
    var digits = { en: "0123456789", hi: "०१२३४५६७८९", ur: "۰۱۲۳۴۵۶۷۸۹" };
    var localNum = function (n, lg) { var d = digits[lg] || digits.en; return String(n).split("").map(function (c) { return d[+c]; }).join(""); };
    numGrid.innerHTML = words.map(function (w, i) {
      return '<button type="button" class="letter" data-speak="' + esc(w) + '" data-speak-lang="' + LT.lang + '"><b>' + (i + 1) + "</b><small>" +
        (LT.lang !== "en" ? esc(localNum(i + 1, LT.lang)) + " · " : "") + esc(w) + "</small></button>";
    }).join("");

    var dots = function (n) {
      var s = ""; for (var i = 0; i < n; i++) s += '<svg class="thing" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2l2.9 6.5 7.1.6-5.4 4.7 1.6 7L12 17.3 5.8 20.8l1.6-7L2 9.1l7.1-.6z"/></svg>';
      return s;
    };
    var opts3 = function (ans, max) {
      var set = [ans];
      while (set.length < 3) { var v = Math.max(0, ans + Math.floor(Math.random() * 7) - 3); if (set.indexOf(v) < 0 && v <= max) set.push(v); }
      return shuffle(set);
    };
    var gameScore = { count: 0, sum: 0 };
    var countRound = function () {
      var n = 1 + Math.floor(Math.random() * 10);
      $("[data-count-things]").innerHTML = dots(n);
      $("[data-count-opts]").innerHTML = opts3(n, 12).map(function (v) { return '<button class="btn btn-ghost big-num" type="button" data-pick="' + v + '" data-ans="' + n + '">' + v + "</button>"; }).join("");
    };
    var op = "+";
    var sumRound = function () {
      var a, b, ans;
      if (op === "x") { a = 1 + Math.floor(Math.random() * 10); b = 1 + Math.floor(Math.random() * 10); ans = a * b; }
      else if (op === "-") { a = 2 + Math.floor(Math.random() * 18); b = Math.floor(Math.random() * a); ans = a - b; }
      else { a = Math.floor(Math.random() * 11); b = Math.floor(Math.random() * 11); ans = a + b; }
      $("[data-sum-q]").textContent = a + " " + (op === "x" ? "×" : op === "-" ? "−" : "+") + " " + b + " = ?";
      $("[data-sum-opts]").innerHTML = opts3(ans, 100).map(function (v) { return '<button class="btn btn-ghost big-num" type="button" data-pick="' + v + '" data-ans="' + ans + '">' + v + "</button>"; }).join("");
    };
    var onPick = function (game, round) {
      return function (e) {
        var b = e.target.closest("[data-pick]"); if (!b) return;
        var ok = b.dataset.pick === b.dataset.ans;
        b.classList.add(ok ? "is-answer" : "is-chosen");
        if (ok) { gameScore[game]++; markDay(); paintStreak(); }
        $("[data-" + game + "-score]").textContent = (ok ? LT.right : LT.wrong) + " · " + fmt(LT.score, { n: gameScore[game] });
        if (ok) setTimeout(round, 700);
      };
    };
    $("[data-count-opts]").addEventListener("click", onPick("count", countRound));
    $("[data-sum-opts]").addEventListener("click", onPick("sum", sumRound));
    $$("[data-sum-op]").forEach(function (b) {
      b.addEventListener("click", function () { op = b.dataset.sumOp; $$("[data-sum-op]").forEach(function (x) { x.classList.toggle("on-chip", x === b); }); sumRound(); });
    });
    countRound(); sumRound();
  }

  /* ================================================================ search forms that open free sites */
  var SEARCH = {
    youtube: function (q) { return "https://www.youtube.com/results?search_query=" + encodeURIComponent(q); },
    coursera: function (q) { return "https://www.coursera.org/search?query=" + encodeURIComponent(q) + "&productDifficultyLevel=Beginner"; },
    google: function (q) { return "https://www.google.com/search?q=" + encodeURIComponent(q); },
    ndl: function (q) { return "https://ndl.iitkgp.ac.in/se_list?q=" + encodeURIComponent(q); }
  };
  $$("[data-lang-search], [data-course-search], [data-resource-search]").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      var fd = new FormData(f), q = String(fd.get("q") || "").trim(); if (!q) return;
      var where = (e.submitter && e.submitter.value) || "google", level = fd.get("level");
      if (f.dataset.langSearch !== undefined) q += " language lessons for beginners";
      else if (f.dataset.courseSearch !== undefined && level) q += " " + level.replace(/_/g, " ") + " free course";
      else if (where === "google") q += " free course";
      window.open((SEARCH[where] || SEARCH.google)(q), "_blank", "noopener");
    });
  });

  /* ================================================================ donate: device checks */
  var kind = $("[data-don-kind]");
  if (kind) {
    var syncKind = function () {
      var dev = ["phone", "tablet", "laptop"].indexOf(kind.value) >= 0, box = $("[data-device-only]");
      if (box) { box.hidden = !dev; $$("input", box).forEach(function (i) { if (i.name === "wiped") i.required = dev; }); }
    };
    kind.addEventListener("change", syncKind); syncKind();
  }

  /* ================================================================ education data chart (World Bank) */
  var wbForm = $("[data-wb-form]");
  if (wbForm) {
    var WT = json("wb-text");
    var ORDER = ["IND", "WLD", "SAS", "BGD", "PAK", "NPL", "LKA", "CHN"];
    var LIGHT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
    var DARK = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"];
    var colour = function (code) { var i = ORDER.indexOf(code); var pal = document.documentElement.dataset.theme === "dark" ? DARK : LIGHT; return pal[i < 0 ? 0 : i]; };
    var last = null;
    var draw = function (series, label) {
      var box = $("[data-wb-chart]"), tbl = $("[data-wb-table]");
      var withData = series.filter(function (s) { return s.points.length; });
      if (!withData.length) { box.innerHTML = '<p class="empty">' + esc(WT.none) + "</p>"; tbl.innerHTML = ""; return; }
      var W = 720, H = 340, L = 44, R = 110, T = 16, B = 34;
      var years = [], vmax = 0, vmin = 100;
      withData.forEach(function (s) { s.points.forEach(function (p) { years.push(p[0]); vmax = Math.max(vmax, p[1]); vmin = Math.min(vmin, p[1]); }); });
      var y0 = Math.min.apply(null, years), y1 = Math.max.apply(null, years); if (y0 === y1) { y0--; y1++; }
      var top = Math.min(100, Math.ceil((vmax + 5) / 10) * 10), bot = Math.max(0, Math.floor((vmin - 5) / 10) * 10);
      if (top - bot < 20) bot = Math.max(0, top - 20);
      var x = function (yr) { return L + (yr - y0) / (y1 - y0) * (W - L - R); };
      var y = function (v) { return T + (top - v) / (top - bot) * (H - T - B); };
      var grid = "", step = (top - bot) / 4;
      for (var g = 0; g <= 4; g++) {
        var gv = bot + g * step;
        grid += '<line class="grid" x1="' + L + '" x2="' + (W - R) + '" y1="' + y(gv) + '" y2="' + y(gv) + '"/><text class="tick" x="' + (L - 8) + '" y="' + (y(gv) + 4) + '" text-anchor="end">' + Math.round(gv) + "</text>";
      }
      var ticks = "", span = y1 - y0, every = span > 20 ? 10 : span > 8 ? 5 : 2;
      for (var yr = Math.ceil(y0 / every) * every; yr <= y1; yr += every) ticks += '<text class="tick" x="' + x(yr) + '" y="' + (H - 10) + '" text-anchor="middle">' + yr + "</text>";
      var labels = withData.map(function (s) { var p = s.points[s.points.length - 1]; return { s: s, y: y(p[1]), x: x(p[0]) }; }).sort(function (a, b) { return a.y - b.y; });
      for (var k = 1; k < labels.length; k++) if (labels[k].y - labels[k - 1].y < 14) labels[k].y = labels[k - 1].y + 14;
      var lines = withData.map(function (s) {
        var c = colour(s.code), d = s.points.map(function (p, i) { return (i ? "L" : "M") + x(p[0]).toFixed(1) + " " + y(p[1]).toFixed(1); }).join(" ");
        var marks = s.points.length < 4 ? s.points.map(function (p) { return '<circle cx="' + x(p[0]) + '" cy="' + y(p[1]) + '" r="4.5" fill="' + c + '" class="ring"/>'; }).join("") : "";
        return '<path d="' + d + '" fill="none" stroke="' + c + '" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>' + marks;
      }).join("");
      var direct = withData.length <= 4 ? labels.map(function (l) {
        var p = l.s.points[l.s.points.length - 1];
        return '<circle cx="' + l.x + '" cy="' + y(p[1]) + '" r="4" fill="' + colour(l.s.code) + '" class="ring"/><text class="dlabel" x="' + (l.x + 8) + '" y="' + (l.y + 4) + '">' + esc(l.s.name) + " " + p[1] + "</text>";
      }).join("") : "";
      box.innerHTML = '<p class="chart-title">' + esc(label) + "</p>" +
        '<div class="chart-legend">' + withData.map(function (s) { return '<span><i style="background:' + colour(s.code) + '"></i>' + esc(s.name) + "</span>"; }).join("") + "</div>" +
        '<div class="chart-wrap"><svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(label) + '">' + grid + ticks + lines + direct +
        '<line class="cross" y1="' + T + '" y2="' + (H - B) + '" hidden/><rect class="hit" x="' + L + '" y="' + T + '" width="' + (W - L - R) + '" height="' + (H - T - B) + '" fill="transparent"/></svg>' +
        '<div class="chart-tip" hidden></div></div>';
      var svg = $("svg", box), tip = $(".chart-tip", box), cross = $(".cross", box);
      var move = function (ev) {
        var rect = svg.getBoundingClientRect(), px = (ev.clientX - rect.left) / rect.width * W;
        var yr = Math.round(y0 + (px - L) / (W - L - R) * (y1 - y0)); yr = Math.max(y0, Math.min(y1, yr));
        var rows = withData.map(function (s) {
          var best = null; s.points.forEach(function (p) { if (!best || Math.abs(p[0] - yr) < Math.abs(best[0] - yr)) best = p; });
          return { s: s, p: best };
        }).filter(function (r) { return r.p && Math.abs(r.p[0] - yr) <= 2; });
        if (!rows.length) { tip.hidden = true; cross.setAttribute("hidden", ""); return; }
        cross.removeAttribute("hidden"); cross.setAttribute("x1", x(yr)); cross.setAttribute("x2", x(yr));
        tip.innerHTML = "<b>" + yr + "</b>" + rows.sort(function (a, b) { return b.p[1] - a.p[1]; }).map(function (r) {
          return '<span><i style="background:' + colour(r.s.code) + '"></i>' + esc(r.s.name) + " <b>" + r.p[1] + "%</b>" + (r.p[0] !== yr ? " (" + r.p[0] + ")" : "") + "</span>";
        }).join("");
        tip.hidden = false;
        var left = (x(yr) / W) * rect.width; tip.style.left = Math.min(rect.width - 180, Math.max(0, left + 12)) + "px";
      };
      $(".hit", box).addEventListener("mousemove", move);
      $(".hit", box).addEventListener("mouseleave", function () { tip.hidden = true; cross.setAttribute("hidden", ""); });
      tbl.innerHTML = '<details class="small"><summary>' + esc(WT.latest) + '</summary><div class="table-wrap"><table><thead><tr><th></th><th>' + esc(WT.year) + "</th><th>%</th></tr></thead><tbody>" +
        series.map(function (s) { return "<tr><td>" + esc(s.name) + "</td><td>" + (s.latest ? s.latest[0] : "-") + "</td><td>" + (s.latest ? s.latest[1] : "-") + "</td></tr>"; }).join("") +
        "</tbody></table></div></details>";
    };
    var load = function () {
      var fd = new FormData(wbForm), ind = fd.get("indicator"), codes = fd.getAll("c");
      var label = wbForm.querySelector("[name=indicator]").selectedOptions[0].textContent;
      if (!codes.length) codes = ["IND"];
      $("[data-wb-chart]").innerHTML = '<p class="typing">' + esc(WT.loading) + "</p>";
      fetch("/api/data/" + encodeURIComponent(ind) + "?countries=" + codes.join(","))
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (j) { last = [j.series || [], label]; draw(last[0], label); })
        .catch(function () { $("[data-wb-chart]").innerHTML = '<p class="empty">' + esc(WT.fail) + "</p>"; });
    };
    wbForm.addEventListener("submit", function (e) { e.preventDefault(); load(); });
    wbForm.addEventListener("change", function (e) {
      if (e.target.name === "c" && wbForm.querySelectorAll("[name=c]:checked").length > 6) e.target.checked = false;
    });
    document.addEventListener("pd:theme", function () { if (last) draw(last[0], last[1]); });
    load();
  }

  /* ================================================================ sync, backup and restore */
  function collect() { var o = {}; KEYS.forEach(function (k) { o[k] = get(k, null); }); return o; }
  function apply(rec) { KEYS.forEach(function (k) { if (rec && rec[k] != null) UI.store("pd_" + k, rec[k]); }); }
  var syncTimer = null, syncToggle = $("[data-sync-toggle]"), syncStatus = $("[data-sync-status]");
  function scheduleSync() {
    if (!PD.signedIn || UI.store("pd_sync") !== true) return;
    clearTimeout(syncTimer);
    syncTimer = setTimeout(function () {
      postJSON("/me/records", { records: collect() }).then(function (r) {
        if (syncStatus) syncStatus.textContent = r.ok ? PD.i18n.syncOn : (r.j && r.j.error) || PD.i18n.syncFail;
      }).catch(function () { if (syncStatus) syncStatus.textContent = PD.i18n.syncFail; });
    }, 1200);
  }
  if (syncToggle) {
    syncToggle.checked = UI.store("pd_sync") === true;
    if (syncToggle.checked) syncStatus.textContent = PD.i18n.syncOn;
    syncToggle.addEventListener("change", function () {
      if (syncToggle.checked) {
        UI.store("pd_sync", true);
        fetch("/me/records", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (j) {
          var local = collect(), empty = KEYS.every(function (k) { return local[k] == null; });
          if (j.records && empty) { apply(j.records); location.reload(); return; }
          scheduleSync();
        }).catch(function () { syncStatus.textContent = PD.i18n.syncFail; });
      } else {
        UI.store("pd_sync", null);
        postJSON("/me/records/delete", {}).then(function () { syncStatus.textContent = PD.i18n.syncOff; });
      }
    });
  }
  var exp = $("[data-export]");
  if (exp) exp.addEventListener("click", function () {
    var blob = new Blob([JSON.stringify({ app: "PadhaiDost", saved: new Date().toISOString(), records: collect() }, null, 1)], { type: "application/json" });
    var a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "padhaidost-backup-" + dayStr() + ".json";
    document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  });
  var imp = $("[data-import]");
  if (imp) imp.addEventListener("change", function () {
    var f = imp.files && imp.files[0]; if (!f) return;
    var rd = new FileReader();
    rd.onload = function () {
      try { var j = JSON.parse(rd.result); if (j && j.records) { apply(j.records); scheduleSync(); toast(PD.i18n.saved); setTimeout(function () { location.reload(); }, 600); } }
      catch (e) { toast(PD.i18n.netFail); }
    };
    rd.readAsText(f);
  });

  paintStreak();
})();
