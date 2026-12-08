// Noor Al-Quran web pages: search, Ramadan khatma planner, group khatma helper.
// Everything runs in this browser; nothing is sent anywhere.
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
  var fold = function (s) {
    return String(s || '').toLowerCase()
      .replace(/[ؐ-ًؚ-ٰٟۖ-ۭـ‌-‏]/g, '')
      .replace(/[أإآٱ]/g, 'ا').replace(/ى/g, 'ي').replace(/ة/g, 'ه').replace(/ؤ/g, 'و').replace(/ئ/g, 'ي')
      .replace(/[٠-٩]/g, function (d) { return '٠١٢٣٤٥٦٧٨٩'.indexOf(d); })
      .replace(/[^ء-ي0-9a-z: ]+/g, ' ').replace(/\s+/g, ' ').trim();
  };
  var ayat = function (n) { return n === 1 ? 'آية واحدة' : n === 2 ? 'آيتان' : n <= 10 ? n + ' آيات' : n + ' آية'; };
  var root = document.body.getAttribute('data-root') || './';

  // ---------- Search ----------
  var box = $('#q');
  if (box) {
    var out = $('#hits'), data = null, loading = null;
    var load = function () {
      if (data) return Promise.resolve(data);
      if (!loading) loading = fetch(root + 'data/search.json').then(function (r) { return r.json(); }).then(function (d) {
        d.tf = d.t.map(function (t) { return fold(t[1] + ' ' + t[2]); });
        data = d; return d;
      });
      return loading;
    };
    var topicChips = function (d, ids) {
      if (!ids || !ids.length) return '';
      return '<ul class="chips">' + ids.slice(0, 5).map(function (i) {
        var t = d.t[i]; return '<li><a href="' + root + 'topics/' + t[0] + '/">' + esc(t[1]) + '</a></li>';
      }).join('') + '</ul>';
    };
    var verseCard = function (d, v) {
      var key = v[0] + ':' + v[1];
      return '<li class="card"><p class="q">' + esc(v[2]) + '</p><div class="ref"><b>' + esc(d.s[v[0] - 1]) + ' ' + v[1] + '</b>' +
        '<a href="https://quran.com/' + v[0] + '/' + v[1] + '" rel="noopener">اقرأ في سياقها</a></div>' + topicChips(d, d.vt[key]) + '</li>';
    };
    var run = function () {
      var raw = box.value.trim();
      var url = new URL(location.href);
      if (raw) url.searchParams.set('q', raw); else url.searchParams.delete('q');
      history.replaceState(null, '', url);
      if (!raw) { out.innerHTML = ''; return; }
      load().then(function (d) {
        var html = '', q = fold(raw);
        // 1) "2:255" or "البقرة 255": open that verse.
        var m = q.match(/^(\d{1,3})\s*[: ]\s*(\d{1,3})$/), direct = null;
        if (m) direct = [+m[1], +m[2]];
        else {
          var sm = q.match(/^(?:سوره\s+)?(.+?)\s+(\d{1,3})$/);
          if (sm) { var si = d.sf.indexOf(sm[1].replace(/^ال/, '')); if (si >= 0) direct = [si + 1, +sm[2]]; }
        }
        if (direct) {
          var dv = d.v.filter(function (v) { return v[0] === direct[0] && v[1] === direct[1]; })[0];
          if (dv) html += '<h2>الآية</h2><ul class="list">' + verseCard(d, dv) + '</ul>';
        }
        // 2) Topics whose name or other names match.
        var words = q.split(' ').filter(function (w) { return w.length > 1; });
        var core = words.map(function (w) {
          if (/^[وفب]?الله(م)?$/.test(w)) return w;
          return w.replace(/^(?:وال|بال|فال|كال|لل|ال)(?=...)/, '');
        });
        var tops = [];
        d.tf.forEach(function (tf, i) {
          var ok = core.length && core.every(function (w) { return tf.indexOf(w) >= 0; });
          if (ok) tops.push(i);
        });
        // The topic whose own name is the query comes first, then names that contain it, then other names.
        var rank = function (i) {
          var lab = fold(d.t[i][1]);
          return lab === q ? 0 : lab.indexOf(q) >= 0 || core.every(function (w) { return lab.indexOf(w) >= 0; }) ? 1 : 2;
        };
        tops.sort(function (a, b) { return rank(a) - rank(b) || d.t[b][3] - d.t[a][3]; });
        if (tops.length) {
          html += '<h2>موضوعات</h2><ul class="rel">' + tops.slice(0, 12).map(function (i) {
            var t = d.t[i];
            return '<li><a href="' + root + 'topics/' + t[0] + '/"><b>' + esc(t[1]) + '</b><span>' + t[3] + ' نصًا من القرآن والسنة</span></a></li>';
          }).join('') + '</ul>';
        }
        // 3) Verses: an exact phrase in quotes, or every word somewhere in the verse.
        var phrase = /^["«].+["»]$/.test(raw) ? fold(raw.slice(1, -1)) : null;
        var hits = d.v.filter(function (v) {
          if (phrase) return v[3].indexOf(phrase) >= 0;
          return core.length && core.every(function (w) { return v[3].indexOf(w) >= 0; });
        });
        if (hits.length) {
          html += '<h2>آيات</h2><p class="count">' + ayat(hits.length) + (hits.length > 60 ? '، هذه أول 60 منها. أضف كلمة لتضييق البحث.' : '') + '</p>' +
            '<ul class="list">' + hits.slice(0, 60).map(function (v) { return verseCard(d, v); }).join('') + '</ul>';
        }
        if (!html) html = '<p class="note">لم نجد نتيجة. جرّب كلمة أقصر، أو اسم موضوع مثل «الصبر».</p>';
        out.innerHTML = html;
      });
    };
    var timer = null;
    box.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(run, 250); });
    box.form.addEventListener('submit', function (e) { e.preventDefault(); run(); });
    document.querySelectorAll('[data-try]').forEach(function (b) {
      b.addEventListener('click', function () { box.value = b.getAttribute('data-try'); run(); box.focus(); });
    });
    var start = new URL(location.href).searchParams.get('q');
    if (start) { box.value = start; run(); }
  }

  // ---------- Ramadan khatma planner ----------
  var plan = $('#plan');
  if (plan) {
    var P = JSON.parse($('#pagedata').textContent); // {t:[surah name at each page], j:[juz start pages]}
    var juzOf = function (p) { var j = 1; for (var i = 0; i < P.j.length; i++) if (P.j[i] <= p) j = i + 1; return j; };
    var at = function (p) { return 'ص ' + p + ' <small>' + esc(P.t[p - 1]) + '، الجزء ' + juzOf(p) + '</small>'; };
    var draw = function () {
      var k = Math.max(1, Math.min(10, +$('#k').value || 1)), days = Math.max(1, Math.min(60, +$('#days').value || 30));
      var split = $('#split').checked, startVal = $('#start').value;
      var total = 604 * k, per = total / days, rows = [];
      var d0 = startVal ? new Date(startVal + 'T12:00:00') : null;
      var prayers = ['الفجر', 'الظهر', 'العصر', 'المغرب', 'العشاء'];
      for (var d = 0; d < days; d++) {
        var a = Math.round(d * per), b = Math.round((d + 1) * per) - 1;
        var date = d0 ? new Date(d0.getTime() + d * 864e5).toLocaleDateString('ar', { weekday: 'long', day: 'numeric', month: 'long' }) : '';
        var cell = function (x, y) {
          var kx = Math.floor(x / 604) + 1, px = x % 604 + 1, py = y % 604 + 1;
          return (k > 1 ? '<small>الختمة ' + kx + '</small><br>' : '') + 'من ' + at(px) + '<br>إلى ' + at(py);
        };
        var pages = b - a + 1;
        var extra = '';
        if (split) {
          var parts = [];
          for (var s = 0; s < 5; s++) {
            var x = a + Math.round(s * pages / 5), y = a + Math.round((s + 1) * pages / 5) - 1;
            if (y >= x) parts.push(prayers[s] + ': ص ' + (x % 604 + 1) + '–' + (y % 604 + 1));
          }
          extra = '<br><small>' + parts.join(' · ') + '</small>';
        }
        rows.push('<tr><td>' + (d + 1) + (date ? '<br><small>' + date + '</small>' : '') + '</td><td>' + cell(a, b) + extra + '</td><td>' + pages + '</td></tr>');
      }
      $('#summary').textContent = 'تقرأ نحو ' + Math.round(per) + ' صفحة في اليوم' + (split ? '، أي نحو ' + Math.max(1, Math.round(per / 5)) + ' صفحات بعد كل صلاة' : '') + '.';
      plan.innerHTML = '<table><thead><tr><th>اليوم</th><th>الورد</th><th>صفحات</th></tr></thead><tbody>' + rows.join('') + '</tbody></table>';
    };
    ['#k', '#days', '#split', '#start'].forEach(function (s) { $(s).addEventListener('input', draw); $(s).addEventListener('change', draw); });
    var pr = $('#print'); if (pr) pr.addEventListener('click', function () { window.print(); });
    draw();
  }

  // ---------- Group khatma helper ----------
  var names = $('#names');
  if (names) {
    var make = function () {
      var list = names.value.split(/\n|،|,/).map(function (s) { return s.trim(); }).filter(Boolean);
      var title = $('#gtitle').value.trim() || 'ختمة جماعية';
      if (!list.length) { $('#gout').textContent = ''; $('#gwa').hidden = true; return; }
      var lines = [], n = list.length, j = 1;
      for (var i = 0; i < n; i++) {
        var cnt = Math.floor(30 / n) + (i < 30 % n ? 1 : 0);
        if (cnt <= 0) { lines.push('• ' + list[i] + ': (لا جزء، العدد أكبر من 30)'); continue; }
        var from = j, to = j + cnt - 1; j = to + 1;
        lines.push('• ' + list[i] + ': ' + (from === to ? 'الجزء ' + from : 'الأجزاء ' + from + '–' + to));
      }
      var text = '📖 ' + title + '\n\n' + lines.join('\n') + '\n\nإذا أنهيت جزءك اكتب «تم» هنا. نسأل الله القبول.';
      $('#gout').textContent = text;
      var wa = $('#gwa'); wa.hidden = false; wa.href = 'https://wa.me/?text=' + encodeURIComponent(text);
    };
    names.addEventListener('input', make); $('#gtitle').addEventListener('input', make);
    make();
  }
})();
