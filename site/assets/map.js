/* Карта ж/д сети с анимированными потоками. Чистый Canvas, без внешних библиотек.
   Данные: window.GEO (подложка), window.MODEL[year] (результаты модели). */
(function () {
  "use strict";

  const COM = {
    grain: { label: "Зерно", color: "#c98500" },
    coal: { label: "Уголь", color: "#3987e5" },
    mil: { label: "Военные грузы", color: "#d55181" },
  };
  const MODELS = {
    LP: ["Пределы линий", "Сколько груза можно доставить при заданном числе поездов на каждом участке."],
    UE: ["Выбор отправителей", "Отправители выбирают маршрут по времени хода, которое в этом сравнении растёт с нагрузкой."],
    SO: ["Общий выбор", "Маршруты распределяются так, чтобы сократить общее время хода при той же зависимости от нагрузки."],
  };
  const WAGONS_PER_PARTICLE = 12;
  const SEC_PER_DAY = 0.55; // секунд анимации на сутки модельного времени

  // ---------- проекция: Ламберт, конформная коническая
  const R = 6371, d2r = Math.PI / 180;
  const p1 = 47 * d2r, p2 = 62 * d2r, p0 = 52 * d2r, l0 = 62 * d2r;
  const nL = Math.log(Math.cos(p1) / Math.cos(p2)) /
    Math.log(Math.tan(Math.PI / 4 + p2 / 2) / Math.tan(Math.PI / 4 + p1 / 2));
  const FL = (Math.cos(p1) * Math.pow(Math.tan(Math.PI / 4 + p1 / 2), nL)) / nL;
  const rho0 = R * FL / Math.pow(Math.tan(Math.PI / 4 + p0 / 2), nL);
  function project(lon, lat) {
    const rho = R * FL / Math.pow(Math.tan(Math.PI / 4 + lat * d2r / 2), nL);
    const th = nL * (lon * d2r - l0);
    return [rho * Math.sin(th), rho0 - rho * Math.cos(th)];
  }

  const App = {};
  window.RailApp = App;

  App.init = function (year) {
    const M = window.MODEL[year], G = window.GEO[year];
    const st = {
      year, M, G, model: "LP", show: { grain: true, coal: true, mil: true },
      layers: { zones: true, fronts: true, load: true, labels: true, deficit: true },
      cut: null, view: { s: 1, x: 0, y: 0 }, hover: null, paused: false,
    };
    App.st = st;
    const canvas = document.getElementById("map");
    const ctx = canvas.getContext("2d");
    const tip = document.getElementById("tip");

    // ---------- предвычисления геометрии
    const nodes = {};
    M.nodes.forEach(n => { n.p = project(n.lon, n.lat); nodes[n.id] = n; });
    M.edges.forEach(e => {
      e.a = nodes[e.u].p; e.b = nodes[e.v].p;
      e.len = Math.hypot(e.b[0] - e.a[0], e.b[1] - e.a[1]);
    });
    const projRings = rings => rings.map(r => r.map(([x, y]) => project(x, y)));
    (G.countries || []).forEach(c => c.P = projRings(c.rings));
    (G.zones || []).forEach(z => z.P = projRings(z.rings));
    (G.fronts || []).forEach(f => f.P = projRings(f.lines));

    // ---------- вид
    function fit(lon0, lat0, lon1, lat1) {
      const pts = [[lon0, lat0], [lon1, lat0], [lon0, lat1], [lon1, lat1], [(lon0 + lon1) / 2, lat0], [(lon0 + lon1) / 2, lat1]].map(q => project(q[0], q[1]));
      const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
      const W = canvas.clientWidth, H = canvas.clientHeight;
      const s = Math.min(W / (Math.max(...xs) - Math.min(...xs)), H / (Math.max(...ys) - Math.min(...ys))) * 0.95;
      st.view.s = s;
      st.view.x = W / 2 - s * (Math.max(...xs) + Math.min(...xs)) / 2;
      st.view.y = H / 2 + s * (Math.max(...ys) + Math.min(...ys)) / 2;
    }
    const scr = p => [st.view.x + st.view.s * p[0], st.view.y - st.view.s * p[1]];
    App.fitEurope = () => fit(19, 40, 66, 66);
    App.fitAll = () => fit(18, 36, 140, 70);

    function resize() {
      const dpr = window.devicePixelRatio || 1;
      canvas.width = canvas.clientWidth * dpr; canvas.height = canvas.clientHeight * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    window.addEventListener("resize", () => { resize(); });
    resize(); App.fitEurope();

    // ---------- частицы (закон Литтла: на ребре в среднем y·t/WPP частиц)
    let parts = [];
    function flowOf(e, dir, k) { return e[st.model][k][dir]; }
    function timeOf(e, dir) { return e["t" + st.model][dir]; }
    function resetParticles() {
      parts = [];
      M.edges.forEach(e => {
        if (e.closed) return;
        for (let dir = 0; dir < 2; dir++) for (const k in COM) {
          const f = flowOf(e, dir, k);
          if (f <= 0.05) continue;
          const n = f * timeOf(e, dir) / WAGONS_PER_PARTICLE;
          let cnt = Math.floor(n) + (Math.random() < n - Math.floor(n) ? 1 : 0);
          for (let i = 0; i < cnt; i++) parts.push({ e, dir, k, q: Math.random(), off: (Math.random() - 0.5) });
          e["acc" + dir + k] = Math.random();
        }
      });
    }
    function stepParticles(dt) {
      const dayFrac = dt / SEC_PER_DAY;
      M.edges.forEach(e => {
        if (e.closed) return;
        for (let dir = 0; dir < 2; dir++) for (const k in COM) {
          const f = flowOf(e, dir, k);
          if (f <= 0.05) continue;
          const key = "acc" + dir + k;
          const before = e[key] || 0, inc = f * dayFrac / WAGONS_PER_PARTICLE;
          e[key] = before + inc;
          while (e[key] >= 1) {
            e[key] -= 1;
            // возраст частицы внутри кадра: родилась в момент, когда счётчик перешёл через 1
            const age = (e[key] / inc) * dayFrac;
            parts.push({ e, dir, k, q: -dayFrac / Math.max(timeOf(e, dir), 1e-3) + age / Math.max(timeOf(e, dir), 1e-3), off: (Math.random() - 0.5) });
          }
        }
      });
      const next = [];
      for (const p of parts) {
        p.q += dayFrac / Math.max(timeOf(p.e, p.dir), 1e-3);
        if (p.q < 1) next.push(p);
      }
      parts = next;
    }

    // ---------- отрисовка
    function poly(P, fill, stroke, lw) {
      ctx.beginPath();
      P.forEach(r => r.forEach((p, i) => { const q = scr(p); i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]); }));
      if (fill) { ctx.fillStyle = fill; ctx.fill("evenodd"); }
      if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw || 1; ctx.stroke(); }
    }
    function hexA(hex, a) {
      const h = hex.replace("#", "");
      return `rgba(${parseInt(h.substr(0, 2), 16)},${parseInt(h.substr(2, 2), 16)},${parseInt(h.substr(4, 2), 16)},${a})`;
    }
    function regColor(r) { return (M.regimes[r] || ["", "#888888"])[1]; }
    function totalFlow(e, dir) {
      let s = 0; for (const k in COM) if (st.show[k]) s += flowOf(e, dir, k); return s;
    }
    function loadColor(vc) {
      // последовательная шкала одного тона: тёмно-серый → светлый
      const v = Math.max(0, Math.min(1.2, vc)) / 1.2;
      const c0 = [70, 70, 66], c1 = [240, 239, 236];
      return `rgb(${c0.map((c, i) => Math.round(c + (c1[i] - c) * v)).join(",")})`;
    }

    function draw() {
      const W = canvas.clientWidth, H = canvas.clientHeight;
      ctx.fillStyle = "#121a22"; ctx.fillRect(0, 0, W, H);
      // страны
      (G.countries || []).forEach(c => {
        let fill = "#24231f";
        if (st.year === 1914 && c.empire) fill = hexA(regColor("RI"), 0.22);
        if (st.year === 1921 && c.soviet) fill = hexA("#d9534f", 0.14);
        poly(c.P, fill, "rgba(200,195,180,0.35)", 0.7);
      });
      if (st.layers.zones) (G.zones || []).forEach(z => poly(z.P, hexA(regColor(z.regime), 0.2), "rgba(200,195,180,0.18)", 0.5));
      if (st.layers.fronts) (G.fronts || []).forEach(f => {
        ctx.setLineDash([6, 4]); ctx.lineWidth = 2.2; ctx.strokeStyle = "rgba(255,120,110,0.85)";
        f.P.forEach(l => { ctx.beginPath(); l.forEach((p, i) => { const q = scr(p); i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]); }); ctx.stroke(); });
        ctx.setLineDash([]);
      });
      // рельсы
      M.edges.forEach(e => {
        const a = scr(e.a), b = scr(e.b);
        if (e.closed) {
          ctx.setLineDash([2, 4]); ctx.strokeStyle = "rgba(160,160,150,0.55)"; ctx.lineWidth = 1.2;
          ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke(); ctx.setLineDash([]);
          const m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
          ctx.strokeStyle = "rgba(255,120,110,0.95)"; ctx.lineWidth = 2;
          ctx.beginPath(); ctx.moveTo(m[0] - 4, m[1] - 4); ctx.lineTo(m[0] + 4, m[1] + 4);
          ctx.moveTo(m[0] + 4, m[1] - 4); ctx.lineTo(m[0] - 4, m[1] + 4); ctx.stroke();
          return;
        }
        const f = Math.max(totalFlow(e, 0), totalFlow(e, 1));
        const all = Math.max(e[st.model].grain[0] + e[st.model].coal[0] + e[st.model].mil[0],
          e[st.model].grain[1] + e[st.model].coal[1] + e[st.model].mil[1]);
        const vc = all / e.cap;
        const base = { A: 2.4, B: 1.6, C: 1.1, D: 0.8 }[e.cls];
        ctx.strokeStyle = st.layers.load ? loadColor(vc) : "rgba(150,150,140,0.8)";
        ctx.lineWidth = base;
        ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
        if (st.model === "LP" && (e.lam[0] > 1e-3 || e.lam[1] > 1e-3)) {
          ctx.strokeStyle = "rgba(240,239,236,0.9)"; ctx.lineWidth = base + 4; ctx.globalAlpha = 0.25;
          ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke(); ctx.globalAlpha = 1;
        }
      });
      // min-cut
      if (st.cut) {
        st.cut.cut.forEach(c => {
          const a = scr(nodes[c[0]].p), b = scr(nodes[c[1]].p);
          ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 6; ctx.globalAlpha = 0.85; ctx.setLineDash([3, 3]);
          ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
          ctx.setLineDash([]); ctx.globalAlpha = 1;
          // стрелка направления разреза (из множества истоков в множество стоков)
          const mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2, L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
          const ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L;
          ctx.fillStyle = "#ffffff"; ctx.beginPath();
          ctx.moveTo(mx + ux * 7, my + uy * 7); ctx.lineTo(mx - ux * 5 - uy * 5, my - uy * 5 + ux * 5); ctx.lineTo(mx - ux * 5 + uy * 5, my - uy * 5 - ux * 5);
          ctx.fill();
        });
        (st.cut.term || []).forEach(t => {
          const q = scr(nodes[t[1]].p);
          ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 2; ctx.beginPath();
          ctx.rect(q[0] - 8, q[1] - 8, 16, 16); ctx.stroke();
        });
      }
      // частицы
      for (const k in COM) {
        if (!st.show[k]) continue;
        ctx.fillStyle = COM[k].color;
        for (const p of parts) {
          if (p.k !== k) continue;
          const e = p.e, A = p.dir ? e.b : e.a, B = p.dir ? e.a : e.b;
          const x = A[0] + (B[0] - A[0]) * p.q, y = A[1] + (B[1] - A[1]) * p.q;
          const s = scr([x, y]);
          // смещение вбок по направлению движения: встречные потоки не накладываются
          const nx = -(B[1] - A[1]) / (e.len || 1), ny = (B[0] - A[0]) / (e.len || 1);
          const o = 2.2 + p.off * 1.5;
          ctx.fillRect(s[0] + nx * o - 1.3, s[1] - ny * o - 1.3, 2.6, 2.6);
        }
      }
      // узлы
      M.nodes.forEach(n => {
        const s = scr(n.p);
        if (s[0] < -20 || s[1] < -20 || s[0] > W + 20 || s[1] > H + 20) return;
        const r = 1.6 + Math.sqrt(n.pop) / 9;
        ctx.beginPath(); ctx.arc(s[0], s[1], r, 0, 7);
        ctx.fillStyle = regColor(n.regime); ctx.fill();
        ctx.strokeStyle = "#121a22"; ctx.lineWidth = 1; ctx.stroke();
        if (st.layers.deficit) {
          const d = deficitOf(n);
          if (d > 12) {
            ctx.beginPath(); ctx.arc(s[0], s[1], r + 2 + Math.sqrt(d) / 2.2, 0, 7);
            ctx.setLineDash([3, 2]); ctx.strokeStyle = "rgba(240,239,236,0.85)"; ctx.lineWidth = 1.3; ctx.stroke(); ctx.setLineDash([]);
          }
        }
        if (st.layers.labels && (n.pop >= 140 || st.view.s > 0.55 || n.label)) {
          ctx.font = "11px system-ui, sans-serif"; ctx.fillStyle = "rgba(240,239,236,0.85)";
          ctx.fillText(n.name.split(" (")[0], s[0] + r + 3, s[1] - 3);
        }
      });
    }

    function deficitOf(n) {
      let d = 0;
      for (const k of ["grain", "coal"]) {
        if (!st.show[k]) continue;
        d += Math.max(0, (n[k + "R"] || 0) - (n[k + "Alloc"] || 0)) + (st.model === "LP" ? (n[k + "UnmetLP"] || 0) : 0);
      }
      if (st.show.mil) d += (n.milIsolated || 0) + (st.model === "LP" ? (n.milUnmetLP || 0) : 0);
      return d;
    }

    // ---------- цикл
    let last = performance.now();
    function frame(t) {
      const dt = Math.min(0.1, (t - last) / 1000); last = t;
      if (!st.paused) stepParticles(dt);
      draw();
      requestAnimationFrame(frame);
    }
    resetParticles();
    requestAnimationFrame(frame);

    // ---------- взаимодействие
    let drag = null;
    canvas.addEventListener("mousedown", ev => { drag = [ev.clientX, ev.clientY, st.view.x, st.view.y]; });
    window.addEventListener("mouseup", () => { drag = null; });
    canvas.addEventListener("mousemove", ev => {
      const rect = canvas.getBoundingClientRect();
      const mx = ev.clientX - rect.left, my = ev.clientY - rect.top;
      if (drag) { st.view.x = drag[2] + ev.clientX - drag[0]; st.view.y = drag[3] + ev.clientY - drag[1]; tip.style.display = "none"; return; }
      showTip(mx, my, ev);
    });
    canvas.addEventListener("mouseleave", () => { tip.style.display = "none"; });
    canvas.addEventListener("wheel", ev => {
      ev.preventDefault();
      const rect = canvas.getBoundingClientRect();
      const mx = ev.clientX - rect.left, my = ev.clientY - rect.top;
      const f = Math.exp(-ev.deltaY * 0.0015);
      st.view.x = mx - (mx - st.view.x) * f; st.view.y = my - (my - st.view.y) * f; st.view.s *= f;
    }, { passive: false });

    const fmt = (x, d = 0) => (x === undefined || x === null) ? "—" : Number(x).toLocaleString("ru-RU", { maximumFractionDigits: d, minimumFractionDigits: d });
    const mt = w => fmt(w / 167.0, 2) + " Мт/год";

    function showTip(mx, my, ev) {
      // ближайший узел
      let best = null, bd = 9;
      M.nodes.forEach(n => { const s = scr(n.p); const d = Math.hypot(s[0] - mx, s[1] - my); if (d < bd) { bd = d; best = n; } });
      let html = "";
      if (best) {
        const n = best;
        html = `<b>${n.name}</b><br><span class="muted">${(M.regimes[n.regime] || [n.regime])[0]}</span><br>`;
        html += `Население (оценка): ${fmt(n.pop)} тыс.<br>`;
        for (const k of ["grain", "coal"]) {
          const Q = n[k + "Q"], Rr = n[k + "R"];
          if (Q > 0) html += `${COM[k].label}: вывоз ${fmt(Q)} ваг./сут<br>`;
          if (Rr > 0) {
            const got = (n[k + "Alloc"] || 0) - (n[k + "UnmetLP"] || 0);
            html += `${COM[k].label}: потребность ${fmt(Rr)}, получено (LP) ${fmt(got)} ваг./сут`;
            html += Rr - got > 1 ? ` — <b>дефицит ${fmt(Rr - got)}</b><br>` : "<br>";
          }
        }
        if (n.milQ) html += `Военная база: ${fmt(n.milQ)} ваг./сут<br>`;
        if (n.milR) {
          const lost = (n.milIsolated || 0) + (n.milUnmetLP || 0);
          html += `Фронтовая станция: потребность ${fmt(n.milR)}, получено (LP) ${fmt(n.milR - lost)} ваг./сут` +
            (lost > 1 ? ` — <b>дефицит ${fmt(lost)}</b>${n.milIsolated ? " (часть баз отрезана)" : ""}<br>` : "<br>");
        }
      } else {
        // ближайшее ребро
        let be = null, bed = 7;
        M.edges.forEach(e => {
          const a = scr(e.a), b = scr(e.b);
          const vx = b[0] - a[0], vy = b[1] - a[1], L2 = vx * vx + vy * vy || 1;
          let t = ((mx - a[0]) * vx + (my - a[1]) * vy) / L2; t = Math.max(0, Math.min(1, t));
          const d = Math.hypot(a[0] + t * vx - mx, a[1] + t * vy - my);
          if (d < bed) { bed = d; be = e; }
        });
        if (be) {
          const e = be, nu = nodes[e.u].name.split(" (")[0], nv = nodes[e.v].name.split(" (")[0];
          const cls = { A: "двухпутная магистраль", B: "однопутная магистраль", C: "второстепенная однопутка", D: "узкая колея / временная" }[e.cls];
          html = `<b>${nu} — ${nv}</b><br><span class="muted">${cls}, ~${fmt(e.km)} км, свободный ход ${fmt(e.t0, 1)} сут</span><br>`;
          if (e.closed) html += `<b>Закрыто:</b> ${e.note || "линия фронта / закрытая граница"}`;
          else {
            html += `Ёмкость (модельная): ${fmt(e.cap)} ваг./сут в каждую сторону<br>`;
            ["→", "←"].forEach((arrow, dir) => {
              const parts2 = Object.keys(COM).map(k => e[st.model][k][dir] > 0.5 ? `${COM[k].label.toLowerCase()} ${fmt(e[st.model][k][dir])}` : null).filter(Boolean);
              const tot = Object.keys(COM).reduce((s, k) => s + e[st.model][k][dir], 0);
              html += `${dir ? nv + " → " + nu : nu + " → " + nv}: ${fmt(tot)} ваг./сут (загрузка ${fmt(100 * tot / e.cap)}%)${parts2.length ? "<br><span class='muted'>" + parts2.join(", ") + "</span>" : ""}<br>`;
            });
            if (st.model !== "LP") html += `<span class="muted">Время в пути (BPR): ${fmt(e["t" + st.model][0], 2)} / ${fmt(e["t" + st.model][1], 2)} сут</span><br>`;
            else if (e.lam[0] > 1e-3 || e.lam[1] > 1e-3)
              html += `<b>Насыщено.</b> Теневая цена ёмкости: ${fmt(e.lam[0], 2)} / ${fmt(e.lam[1], 2)} сут на вагон — на столько сократилось бы суммарное время при +1 ваг./сут ёмкости. Это не физическое время ожидания: точки движутся со скоростью свободного хода.<br>`;
            if (e.note) html += `<span class="muted">${e.note}</span>`;
          }
        }
      }
      if (!html) { tip.style.display = "none"; return; }
      tip.innerHTML = html; tip.style.display = "block";
      const rect = canvas.getBoundingClientRect();
      const tw = tip.offsetWidth, th = tip.offsetHeight;
      let x = ev.clientX - rect.left + 14, y = ev.clientY - rect.top + 14;
      if (x + tw > canvas.clientWidth - 4) x = ev.clientX - rect.left - tw - 14;
      if (y + th > canvas.clientHeight - 4) y = ev.clientY - rect.top - th - 14;
      tip.style.left = Math.max(4, x) + "px"; tip.style.top = Math.max(4, y) + "px";
    }

    // ---------- панель управления
    const ctl = document.getElementById("controls");
    const modelButtons = Object.entries(MODELS).map(([key, [label, hint]]) =>
      `<button data-model="${key}" class="${key === st.model ? "on" : ""}" title="${hint}">${label}</button>`).join("");
    const hasMil = M.metrics.commodities.mil.assigned > 0;
    ctl.innerHTML = `
      <div class="row"><span class="lbl">Расчёт</span><div class="seg">${modelButtons}</div></div>
      <div class="hint" id="modelhint">${MODELS[st.model][1]}</div>
      <div class="row"><span class="lbl">Грузы</span>
        ${Object.entries(COM).filter(([k]) => k !== "mil" || hasMil).map(([k, c]) =>
          `<label class="chk"><input type="checkbox" data-com="${k}" checked><i style="background:${c.color}"></i>${c.label}</label>`).join("")}
      </div>
      <div class="row"><span class="lbl">Слои</span>
        ${G.zones && G.zones.length ? `<label class="chk"><input type="checkbox" data-layer="zones" checked>зоны контроля</label>` : ""}
        ${G.fronts && G.fronts.length ? `<label class="chk"><input type="checkbox" data-layer="fronts" checked>линии соприкосновения</label>` : ""}
        <label class="chk"><input type="checkbox" data-layer="load" checked>загрузка линий</label>
        <label class="chk"><input type="checkbox" data-layer="deficit" checked>дефицит в узлах</label>
        <label class="chk"><input type="checkbox" data-layer="labels" checked>подписи</label>
      </div>
      <div class="row"><span class="lbl">Направление</span>
        <select id="cutsel"><option value="">— выбрать, откуда и куда везут —</option>
        ${M.maxflow.map((m, i) => `<option value="${i}">${m.title}</option>`).join("")}</select></div>
      <div id="cutinfo" class="hint"></div>
      <div class="row btns"><button id="b-eu">Европейская часть</button><button id="b-all">Вся сеть</button><button id="b-pause">Пауза</button></div>`;
    ctl.querySelectorAll("[data-model]").forEach(b => b.onclick = () => {
      st.model = b.dataset.model;
      ctl.querySelectorAll("[data-model]").forEach(x => x.classList.toggle("on", x === b));
      document.getElementById("modelhint").textContent = MODELS[st.model][1];
      resetParticles();
    });
    ctl.querySelectorAll("[data-com]").forEach(c => c.onchange = () => { st.show[c.dataset.com] = c.checked; });
    ctl.querySelectorAll("[data-layer]").forEach(c => c.onchange = () => { st.layers[c.dataset.layer] = c.checked; });
    document.getElementById("cutsel").onchange = ev => {
      const i = ev.target.value;
      st.cut = i === "" ? null : M.maxflow[+i];
      const ci = document.getElementById("cutinfo");
      if (!st.cut) { ci.innerHTML = ""; return; }
      const c = st.cut;
      const verdict = c.need == null ? "" : (c.value + 1e-6 < c.need ? ` — <b>максимальная доставка меньше потребности ${fmt(c.need)}</b>` : ` (потребность ${fmt(c.need)})`);
      ci.innerHTML = `Максимальный поток: <b>${fmt(c.value)} ваг./сут</b> ≈ ${mt(c.value)}${verdict}.<br>` +
        (c.cut.length ? `Минимальный разрез (${c.cut.length} дуг) подсвечен белым пунктиром: ` +
          c.cut.slice(0, 8).map(x => `${nodes[x[0]].name.split(" (")[0]}→${nodes[x[1]].name.split(" (")[0]}`).join(", ") + (c.cut.length > 8 ? "…" : "")
          : (c.value === 0 ? "Источники и стоки разделены закрытыми участками (фронт): ёмкость разреза 0." : "")) +
        (c.cut.length ? " Стрелки — направление из множества истоков в множество стоков." : "") +
        (c.term && c.term.length ? `<br>В разрез входят ограничения терминалов (белые квадраты): ` + c.term.slice(0, 6).map(t => `${t[0]} ${nodes[t[1]].name.split(" (")[0]} (${fmt(t[2])})`).join(", ") + (c.term.length > 6 ? "…" : "") +
          ` — максимальную доставку ограничивают запасы/потребности, а не линии.` : "");
    };
    document.getElementById("b-eu").onclick = () => App.fitEurope();
    document.getElementById("b-all").onclick = () => App.fitAll();
    document.getElementById("b-pause").onclick = ev => { st.paused = !st.paused; ev.target.textContent = st.paused ? "Пуск" : "Пауза"; };

    // ---------- легенда режимов
    const used = [...new Set(M.nodes.map(n => n.regime))];
    document.getElementById("legend").innerHTML = used.map(r =>
      `<span class="lg"><i style="background:${regColor(r)}"></i>${M.regimes[r][0]}</span>`).join("") +
      `<span class="lg"><i class="x">✕</i>закрытый участок: фронт, граница или разрушение</span>` +
      `<span class="lg"><i class="ring"></i>дефицит выбранных грузов &gt;12 ваг./сут</span>` +
      `<span class="lg"><i class="bar"></i>загрузка y/c: тёмная — свободна, светлая — у предела (в UE/SO 100% — масштаб BPR, превышение допускается); ореол — насыщено в LP</span>` +
      `<span class="lg"><i class="dot"></i>1 точка ≈ ${WAGONS_PER_PARTICLE} гружёных вагонов в пути</span>`;

    // ---------- показатели
    renderKPI(M);
    renderGap(M);
  };

  function renderKPI(M) {
    const el = document.getElementById("kpi");
    if (!el) return;
    const m = M.metrics, c = m.commodities;
    const fmt = (x, d = 0) => Number(x).toLocaleString("ru-RU", { maximumFractionDigits: d, minimumFractionDigits: d });
    const row = (k, lab) => {
      const x = c[k];
      if (!x || !x.need) return "";
      return `<tr><td>${lab}</td><td>${fmt(x.need)}</td><td>${fmt(x.delivered)}</td><td>${x.global_short == null ? "—" : fmt(x.global_short)}</td><td>${fmt(x.isolation)}</td><td>${fmt(x.unmet_network)}</td></tr>`;
    };
    let html = `<table class="t"><thead><tr><th>ваг./сут</th><th>потреб&shy;ность</th><th>доставлено (LP)</th><th>нехватка в целом</th><th>отрезано (изоляция)</th><th>не пропустила сеть</th></tr></thead><tbody>
      ${row("grain", "Зерно")}${row("coal", "Уголь")}${c.mil.need ? row("mil", "Военные") : ""}
      </tbody></table>
      <p class="small">«Нехватка в целом» — потребность больше всего предложения на карте. «Отрезано» — продукт есть, но в другой зоне/компоненте сети
      (за фронтом, за границей, на изолированном участке). «Не пропустила сеть» — недопоставка LP при жёстких ёмкостях.</p>`;
    const cg = m.capitals_grain;
    html += `<div class="tiles">
      <div class="tile"><div class="v">${fmt(100 * cg.delivered / cg.need)}%</div><div class="k">хлеба столицам от потребности (${fmt(cg.delivered)} из ${fmt(cg.need)} ваг./сут)</div></div>
      <div class="tile"><div class="v">${fmt(m.km_closed)} км</div><div class="k">закрытых участков в модели</div></div>
    </div>`;
    if (m.unified) {
      const u = m.unified;
      html += `<p class="note"><b>При открытых стыках</b> (те же запасы, потребности и состояние дорог):
      столицы получили бы ${fmt(u.capitals_grain_delivered)} ваг./сут хлеба вместо ${fmt(cg.delivered)}; нехватка зерна из-за разреза зон —
      ${fmt(c.grain.short_product)} → ${fmt(u.grain.short_product)}, сеть не пропустила бы ${fmt(u.grain.unmet_network)} ваг./сут зерна
      и ${fmt(u.mil_unmet_network)} ваг./сут военных грузов (военная нагрузка та же).</p>`;
    }
    if (M.delays && Object.keys(M.delays).length) {
      html += `<p class="note"><b>Логистическое запаздывание</b> (средневзвешенное время хода от баз снабжения до фронтовых станций, свободная сеть): ` +
        Object.entries(M.delays).map(([k, v]) => `${M.regimes[k][0].split(" (")[0]} — ${fmt(v.days_free, 1)} сут (~${fmt(v.km)} км)`).join("; ") + `.</p>`;
    }
    el.innerHTML = html;
  }

  function renderGap(M) {
    const el = document.getElementById("gap");
    if (!el) return;
    const W = 320, H = 130, pad = { l: 44, r: 10, t: 10, b: 26 };
    const all = [...M.gaps.UE, ...M.gaps.SO].filter(d => d[1] > 0);
    const xmax = Math.max(...all.map(d => d[0]), 2);
    const ymin = Math.max(1e-7, Math.min(...all.map(d => d[1]))), ymax = Math.max(...all.map(d => d[1]));
    const lx = x => pad.l + (W - pad.l - pad.r) * Math.log10(x) / Math.log10(xmax);
    const ly = y => pad.t + (H - pad.t - pad.b) * (Math.log10(ymax) - Math.log10(Math.max(y, ymin))) / (Math.log10(ymax) - Math.log10(ymin) || 1);
    const path = arr => arr.filter(d => d[1] > 0).map((d, i) => (i ? "L" : "M") + lx(d[0]).toFixed(1) + "," + ly(d[1]).toFixed(1)).join("");
    let ticks = "";
    for (let e = Math.ceil(Math.log10(ymin)); e <= Math.floor(Math.log10(ymax)); e++)
      ticks += `<line x1="${pad.l}" x2="${W - pad.r}" y1="${ly(10 ** e)}" y2="${ly(10 ** e)}" class="grid"/><text x="${pad.l - 4}" y="${ly(10 ** e) + 3}" text-anchor="end">1e${e}</text>`;
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" class="chart" role="img" aria-label="Сходимость Франка–Вулфа">
      ${ticks}
      <path d="${path(M.gaps.UE)}" class="ue"/><path d="${path(M.gaps.SO)}" class="so"/>
      <text x="${W - pad.r}" y="${H - 6}" text-anchor="end">итерации (лог.)</text>
      <text x="${pad.l + 4}" y="${H - 6}">1</text>
    </svg>
    <div class="hint"><span class="sw ue"></span>UE: ${M.metrics.UE_iters} ит., зазор ${M.metrics.UE_gap > 0 ? M.metrics.UE_gap.toExponential(1) : "0 (точное равновесие; на лог-шкале не показан)"} &nbsp; <span class="sw so"></span>SO: ${M.metrics.SO_iters} ит., зазор ${M.metrics.SO_gap.toExponential(1)}</div>`;
  }
})();
