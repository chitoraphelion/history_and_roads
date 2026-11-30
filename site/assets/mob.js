/* Страница «Мобилизация 1914»: карта с эшелонами по дням, план против модели, контрфакты, человеческий фактор.
   Данные: window.MOB (model/mob/experiments.py). Без внешних библиотек. */
(function () {
  "use strict";
  const M = window.MOB;
  const GROUPS = {
    "КВО": { color: "#c98500", label: "части Казанского ВО" },
    "4-я армия": { color: "#3987e5", label: "4-я армия (прочие)" },
    "5-я армия": { color: "#d55181", label: "5-я армия" },
    "3-я армия": { color: "#199e70", label: "3-я армия (прочие)" },
    "фон": { color: "#8f8e86", label: "сибирские и туркестанские эшелоны" },
  };
  const fmt = (x, d = 0) => (x == null || Number.isNaN(x)) ? "—" : Number(x).toLocaleString("ru-RU", { maximumFractionDigits: d, minimumFractionDigits: d });
  const dateOf = d => { const t = new Date(Date.UTC(1914, 6, 18 + d - 1)); const n = new Date(t.getTime() + 13 * 864e5);
    const m = ["янв", "фев", "мар", "апр", "мая", "июня", "июля", "авг", "сен", "окт", "ноя", "дек"];
    return `${t.getUTCDate()} ${m[t.getUTCMonth()]} (${n.getUTCDate()} ${m[n.getUTCMonth()]})`; };

  // ---------------------------------------------------------------- карта
  const R = 6371, d2r = Math.PI / 180, p1 = 47 * d2r, p2 = 60 * d2r, p0 = 52 * d2r, l0 = 40 * d2r;
  const nL = Math.log(Math.cos(p1) / Math.cos(p2)) / Math.log(Math.tan(Math.PI / 4 + p2 / 2) / Math.tan(Math.PI / 4 + p1 / 2));
  const FL = Math.cos(p1) * Math.pow(Math.tan(Math.PI / 4 + p1 / 2), nL) / nL;
  const rho0 = R * FL / Math.pow(Math.tan(Math.PI / 4 + p0 / 2), nL);
  const proj = (lon, lat) => { const r = R * FL / Math.pow(Math.tan(Math.PI / 4 + lat * d2r / 2), nL); const th = nL * (lon * d2r - l0);
    return [r * Math.sin(th), rho0 - r * Math.cos(th)]; };

  const net = M.network, nodes = net.nodes;
  document.getElementById("mslider").max = M.meta.T;
  Object.values(nodes).forEach(n => n.p = proj(n.lon, n.lat));
  const canvas = document.getElementById("mmap"), ctx = canvas.getContext("2d"), tip = document.getElementById("mtip");
  const hd = /d=(\d+)/.exec(location.hash || "");
  let day = hd ? +hd[1] : 1, playing = !hd, view = { s: 1, x: 0, y: 0 }, hover = null;
  const series = {}; net.series.forEach(s => { series[s.k + "|" + s.dir] = s.g; });

  function fit() {
    const xs = Object.values(nodes).map(n => n.p[0]), ys = Object.values(nodes).map(n => n.p[1]);
    const W = canvas.clientWidth, H = canvas.clientHeight;
    const s = Math.min(W / (Math.max(...xs) - Math.min(...xs)), H / (Math.max(...ys) - Math.min(...ys))) * 0.92;
    view = { s, x: W / 2 - s * (Math.max(...xs) + Math.min(...xs)) / 2, y: H / 2 + s * (Math.max(...ys) + Math.min(...ys)) / 2 };
  }
  const scr = p => [view.x + view.s * p[0], view.y - view.s * p[1]];
  function resize() { const dpr = window.devicePixelRatio || 1; canvas.width = canvas.clientWidth * dpr; canvas.height = canvas.clientHeight * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); fit(); }
  window.addEventListener("resize", resize); resize();

  function trainsOn(k, dir, d) {
    const g = series[k + "|" + dir]; if (!g) return {};
    const o = {}; for (const [grp, arr] of Object.entries(g)) { const v = arr[d - 1] || 0; if (v > 0.05) o[grp] = v; } return o;
  }
  let phase = 0;
  function draw() {
    const W = canvas.clientWidth, H = canvas.clientHeight;
    ctx.fillStyle = "#121a22"; ctx.fillRect(0, 0, W, H);
    net.sections.forEach((s, k) => {
      const a = scr(nodes[s.u].p), b = scr(nodes[s.v].p);
      const tot = [0, 1].reduce((acc, dir) => acc + Object.values(trainsOn(k, dir, day)).reduce((x, y) => x + y, 0), 0);
      const util = Math.min(1, tot / (2 * s.pairs));
      ctx.strokeStyle = `rgba(${Math.round(70 + 170 * util)},${Math.round(70 + 169 * util)},${Math.round(66 + 170 * util)},${hover === k ? 1 : 0.9})`;
      ctx.lineWidth = s.road.startsWith("новая") ? 3 : (s.pairs >= 25 ? 2.6 : s.pairs >= 12 ? 1.8 : 1.2);
      ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
      // поезда: точки, число ∝ поездов в сутки по участку, бегут в сторону движения
      for (const dir of [0, 1]) {
        const tr = trainsOn(k, dir, day);
        const A = dir ? b : a, B = dir ? a : b, L = Math.hypot(B[0] - A[0], B[1] - A[1]) || 1;
        const nx = -(B[1] - A[1]) / L, ny = (B[0] - A[0]) / L;
        let i = 0; const tot2 = Object.values(tr).reduce((x, y) => x + y, 0);
        for (const [grp, v] of Object.entries(tr)) {
          ctx.fillStyle = (GROUPS[grp] || GROUPS["фон"]).color;
          const n = Math.max(1, Math.round(v));
          for (let j = 0; j < n; j++, i++) {
            const q = ((i + 0.5) / Math.max(1, Math.round(tot2)) + phase) % 1;
            const x = A[0] + (B[0] - A[0]) * q + nx * 3, y = A[1] + (B[1] - A[1]) * q + ny * 3;
            ctx.beginPath(); ctx.arc(x, y, 2.1, 0, 7); ctx.fill();
          }
        }
      }
    });
    Object.entries(nodes).forEach(([id, n]) => {
      const s = scr(n.p); ctx.fillStyle = "#c3c2b7"; ctx.beginPath(); ctx.arc(s[0], s[1], 2.4, 0, 7); ctx.fill();
      ctx.font = "11px system-ui, sans-serif"; ctx.fillStyle = "rgba(240,239,236,0.8)"; ctx.fillText(n.name.split(" (")[0], s[0] + 4, s[1] - 3);
    });
    document.getElementById("mday").textContent = `М${day} · ${dateOf(day)} 1914`;
  }
  let last = performance.now(), acc = 0;
  function frame(t) {
    const dt = (t - last) / 1000; last = t;
    if (playing) { acc += dt; phase = (phase + dt * 0.35) % 1; if (acc > 0.9) { acc = 0; day = day >= M.meta.T ? 1 : day + 1; document.getElementById("mslider").value = day; } }
    draw(); requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
  document.getElementById("mslider").oninput = e => { day = +e.target.value; playing = false; document.getElementById("mplay").textContent = "Пуск"; };
  document.getElementById("mplay").onclick = e => { playing = !playing; e.target.textContent = playing ? "Пауза" : "Пуск"; };
  canvas.addEventListener("mousemove", ev => {
    const r = canvas.getBoundingClientRect(), mx = ev.clientX - r.left, my = ev.clientY - r.top;
    let best = null, bd = 7;
    net.sections.forEach((s, k) => { const a = scr(nodes[s.u].p), b = scr(nodes[s.v].p); const vx = b[0] - a[0], vy = b[1] - a[1], L2 = vx * vx + vy * vy || 1;
      let t = ((mx - a[0]) * vx + (my - a[1]) * vy) / L2; t = Math.max(0, Math.min(1, t)); const d = Math.hypot(a[0] + t * vx - mx, a[1] + t * vy - my);
      if (d < bd) { bd = d; best = k; } });
    hover = best;
    if (best == null) { tip.style.display = "none"; return; }
    const s = net.sections[best], nu = nodes[s.u].name, nv = nodes[s.v].name;
    const fmtT = tr => Object.entries(tr).map(([g, v]) => `${(GROUPS[g] || {}).label || g}: ${fmt(v, 1)}`).join("<br>") || "нет";
    tip.innerHTML = `<b>${nu} — ${nv}</b><br><span class="muted">${s.road}, около ${fmt(s.km)} км. По полному графику до ${fmt(s.pairs)} воинских поездов в сутки в каждом направлении.` +
      `${s.src ? "<br>Источник: " + s.src : ""}</span><br>Дней, когда использовано не менее 98% мест хотя бы в одном направлении: ${s.sat_days}<br><b>${nu} → ${nv}, М${day}:</b><br>${fmtT(trainsOn(best, 0, day))}` +
      `<br><b>${nv} → ${nu}:</b><br>${fmtT(trainsOn(best, 1, day))}`;
    tip.style.display = "block"; const tw = tip.offsetWidth, th = tip.offsetHeight;
    let x = mx + 14, y = my + 14; if (x + tw > canvas.clientWidth) x = mx - tw - 14; if (y + th > canvas.clientHeight) y = my - th - 14;
    tip.style.left = Math.max(4, x) + "px"; tip.style.top = Math.max(4, y) + "px";
  });
  canvas.addEventListener("mouseleave", () => { tip.style.display = "none"; hover = null; });
  document.getElementById("mlegend").innerHTML = Object.values(GROUPS).map(g => `<span class="lg"><i style="background:${g.color}"></i>${g.label}</span>`).join("") +
    `<span class="lg"><i class="bar"></i>загрузка участка в этот день</span><span class="lg">1 точка ≈ 1 эшелон, отправленный по участку за сутки</span>`;

  // ---------------------------------------------------------------- диаграмма «план против модели»
  function gantt(el, rows, opts) {
    const W = 760, rowH = 15, padL = 190, padR = 20, padT = 26, T = M.meta.T;
    const H = padT + rows.length * rowH + 30;
    const sx = d => padL + (W - padL - padR) * (d - 1) / (T - 1);
    let s = `<svg viewBox="0 0 ${W} ${H}" width="100%" style="max-width:${W}px" class="chart" role="img" aria-label="${opts.aria}">`;
    for (let d = 5; d <= T; d += 5) s += `<line x1="${sx(d)}" x2="${sx(d)}" y1="${padT - 6}" y2="${H - 26}" class="grid"/><text x="${sx(d)}" y="${padT - 10}" text-anchor="middle">М${d}</text>`;
    s += `<line x1="${sx(24)}" x2="${sx(24)}" y1="${padT - 6}" y2="${H - 26}" stroke="#e66767" stroke-dasharray="3 3"/><text x="${sx(24)}" y="${H - 12}" text-anchor="middle" style="fill:#e66767">М24 — 4-я армия переходит в наступление</text>`;
    rows.forEach((r, i) => {
      const y = padT + i * rowH, col = r.group.includes("КВО") ? GROUPS["КВО"].color : (GROUPS[r.group.split(" (")[0]] || GROUPS["фон"]).color;
      s += `<text x="${padL - 6}" y="${y + 10}" text-anchor="end" style="font-size:10.5px;fill:#c3c2b7">${r.name}</text>`;
      s += `<rect x="${sx(r.ready[0])}" y="${y + 5}" width="${Math.max(2, sx(r.ready[1] + 1) - sx(r.ready[0]))}" height="3" fill="#5a5953"><title>готовность к отправлению М${r.ready[0]}–М${r.ready[1]}</title></rect>`;
      if (r.plan) s += `<rect x="${sx(r.plan[0])}" y="${y + 1}" width="${Math.max(3, sx(r.plan[1] + 1) - sx(r.plan[0]))}" height="11" rx="2" fill="none" stroke="#f0efec" stroke-width="1.2"><title>план: М${r.plan[0]}–М${r.plan[1]}</title></rect>`;
      if (r.lp && r.lp[0]) { const e = r.lp[1] || T; s += `<rect x="${sx(r.lp[0])}" y="${y + 3}" width="${Math.max(3, sx(e + 1) - sx(r.lp[0]))}" height="7" rx="2" fill="${col}" ${r.lp[1] ? "" : 'fill-opacity="0.45"'}><title>расчёт: М${r.lp[0]}–${r.lp[1] ? "М" + r.lp[1] : "к М" + T + " выгружено меньше 95% эшелонов"}</title></rect>`; }
      if (opts.sim && r.sim && r.sim[1]) s += `<line x1="${sx(r.sim[1] + 1)}" x2="${sx(r.sim[1] + 1)}" y1="${y + 1}" y2="${y + 12}" stroke="${col}" stroke-width="2"><title>${opts.simLabel}: 95% к М${r.sim[1]}</title></line>`;
    });
    s += `</svg>`;
    el.innerHTML = s;
  }
  const rows = M.plan.rows.slice().sort((a, b) => (a.group.includes("КВО") ? 0 : 1) - (b.group.includes("КВО") ? 0 : 1) || a.group.localeCompare(b.group) || (a.plan ? a.plan[0] : 99) - (b.plan ? b.plan[0] : 99));
  gantt(document.getElementById("gantt"), rows, { aria: "Плановые и расчётные сроки прибытия частей", sim: true, simLabel: "пути из общего графика, поезда пропускают по очереди" });
  const E = M.plan.errors;
  document.getElementById("mae").innerHTML = `<table class="t"><thead><tr><th>Части и учреждения</th><th>Число партий эшелонов</th><th>Средняя разница с планом по началу и концу выгрузки, суток</th><th>Сдвиг относительно плана, суток (минус означает раньше)</th><th>Партий с выгрузкой менее 95% к М${M.meta.T}</th></tr></thead><tbody>` +
    Object.entries(E).map(([c, e]) => `<tr><td>${c === "все" ? "<b>все</b>" : c}</td><td>${e.n}</td><td>${fmt(e.mae[0], 1)} / ${fmt(e.mae[1], 1)}</td><td>${fmt(e.mean[0], 1)} / ${fmt(e.mean[1], 1)}</td><td>${e.undelivered}</td></tr>`).join("") +
    `</tbody></table><p class="small">Средняя разница с планом по началу и концу выгрузки при разной скорости поездов, в сутках. ` +
    M.plan.speed_sensitivity.map(x => `${fmt(x.speed)} км/сут — ${fmt(x.errors.mae[0], 1)} / ${fmt(x.errors.mae[1], 1)}`).join("; ") +
    `.</p>`;

  // ---------------------------------------------------------------- факт 1914
  const a4 = M.fact.army4;
  document.getElementById("facts").innerHTML = M.fact.checks.map(c => `<li>${c.claim}<br><span class="muted">По расчёту ${c.model.replace(/^в модели /, "")}.</span></li>`).join("") +
    `<li><details><summary>Сколько эшелонов каждой дивизии прибыло к началу М24</summary><span class="small">${a4.core.concat(a4.c3).map(x => `${x[0]}: ${x[1]} из ${x[2]} эшелонов`).join("<br>")}</span></details></li>`;

  // ---------------------------------------------------------------- проекты строительства
  const projects = {
    C1: ["Тула — Сухиничи — Барановичи", "Ушаков, с. 113"],
    C2: ["Второй путь Сызрань — Ряжск через Пензу", "Ушаков, с. 39, 113"],
    C3: ["Второй путь Раненбург — Смоленск через Сухиничи", "Ушаков, с. 113"],
    C4: ["Удвоение пропускной способности Казань — Рязань через Рузаевку", "Ушаков, с. 113–114"],
    C5: ["Казанбургская линия и Арзамас — Шихраны", "Ушаков, с. 38"],
    C6: ["Лунинец — Ковель", "Проект линии к Ковелю у Ушакова, с. 113"],
    C7: ["Гришино — Канев — Винница", "Ушаков, с. 113"],
    C8: ["Второй путь по всей Сызрано-Вяземской дороге", "Ушаков, с. 39, 113"],
    C9: ["Три усиления восточных линий вместе", "Ушаков, с. 113"],
  };
  function candTable(el, base, rows, metricKey, label) {
    const R = rows.map(r => ({ ...r, gain: base[metricKey] - r[metricKey], gainK: base.mean_kvo - r.mean_kvo })).sort((x, y) => y.gain - x.gain);
    const W = 760, rh = 30, padL = 330, H = R.length * rh + 40, max = Math.max(0.3, ...R.map(r => Math.max(r.gain, r.gainK)));
    const sx = v => padL + (W - padL - 70) * Math.max(0, v) / max;
    let s = `<svg viewBox="0 0 ${W} ${H}" width="100%" style="max-width:${W}px" class="chart" role="img" aria-label="${label}">`;
    R.forEach((r, i) => {
      const y = 10 + i * rh;
      const [title] = projects[r.key] || [r.title];
      s += `<text x="${padL - 8}" y="${y + 12}" text-anchor="end" style="font-size:11px;fill:#c3c2b7">${title.length > 52 ? title.slice(0, 50) + "…" : title}<title>${title}</title></text>`;
      s += `<rect x="${padL}" y="${y + 2}" width="${Math.max(1, sx(r.gain) - padL)}" height="9" rx="2" fill="#3987e5"><title>${label}: −${fmt(r.gain, 2)} сут</title></rect>`;
      s += `<rect x="${padL}" y="${y + 13}" width="${Math.max(1, sx(r.gainK) - padL)}" height="9" rx="2" fill="#c98500"><title>части КВО: −${fmt(r.gainK, 2)} сут</title></rect>`;
      s += `<text x="${sx(Math.max(r.gain, r.gainK)) + 6}" y="${y + 16}" style="font-size:11px">${fmt(r.gain, 2)} / ${fmt(r.gainK, 2)} сут</text>`;
    });
    s += `<rect x="${padL}" y="${H - 22}" width="10" height="10" fill="#3987e5"/><text x="${padL + 14}" y="${H - 13}" style="font-size:11px">${label}</text>`;
    s += `<rect x="${padL + 250}" y="${H - 22}" width="10" height="10" fill="#c98500"/><text x="${padL + 264}" y="${H - 13}" style="font-size:11px">части Казанского ВО</text></svg>`;
    el.innerHTML = s;
  }
  candTable(document.getElementById("cands"), M.candidates.base, M.candidates.rows, "meanf45", "ср. день, полевые корпуса 4-й и 5-й армий");
  candTable(document.getElementById("cands_stress"), M.stress.base, M.stress.rows, "meanf45", "ср. день, полевые корпуса 4-й и 5-й армий");
  document.getElementById("cands_tab").innerHTML = `<table class="t"><thead><tr><th>Вариант</th><th>Новых км</th><th>Когда выгружено 95% эшелонов 4-й и 5-й армий</th><th>Средний день выгрузки Казанского округа</th><th>Когда выгружено 95% эшелонов полевых корпусов, готовых между М2 и М5</th><th>Средний день выгрузки Казанского округа в том же варианте</th></tr></thead><tbody>` +
    `<tr><td>Существующие линии</td><td>—</td><td>М${M.candidates.base.conc45}</td><td>${fmt(M.candidates.base.mean_kvo, 2)}</td><td>М${M.stress.base.field45}</td><td>${fmt(M.stress.base.mean_kvo, 2)}</td></tr>` +
    M.candidates.rows.map((r, i) => { const t = M.stress.rows[i]; const [title, source] = projects[r.key] || [r.title, r.src]; return `<tr><td>${title}<br><span class="muted">${source}</span></td><td>${r.km_new || "—"}</td><td>М${r.conc45}</td><td>${fmt(r.mean_kvo, 2)}</td><td>М${t.field45}</td><td>${fmt(t.mean_kvo, 2)}</td></tr>`; }).join("") + `</tbody></table>
    <p class="small">Если полевые корпуса готовы между М2 и М5, на этих участках дольше всего использовано не менее 98% мест хотя бы в одном направлении. ${M.stress.saturated.slice(0, 8).map(x => `${x[0]} — ${x[1]} (${x[2]} дн.)`).join(", ")}.</p>`;

  // ---------------------------------------------------------------- человеческий фактор
  (function () {
    const h = M.human.rows;
    const labels = {
      lp: "Общий расчётный график",
      lp_routes_fifo: "Пути из общего графика, поезда пропускают по очереди",
      lp_routes_priority: "Те же пути, раньше пропускают поезда с более ранним плановым сроком прибытия",
      decentral: "Каждая часть идёт кратчайшим путём, поезда пропускают по очереди",
      delays: "Пути из общего графика и очередь на станциях, часть эшелонов округа задержана перед отправкой",
    };
    document.getElementById("human").innerHTML = `<table class="t"><thead><tr><th>Порядок движения</th><th>Средний день выгрузки основных частей</th><th>Средний день выгрузки в Казанском округе</th><th>Когда выгружено 95% эшелонов 4-й и 5-й армий</th><th>Когда выгружено 95% эшелонов XVI корпуса</th></tr></thead><tbody>` +
      h.map(r => `<tr><td>${labels[r.key]}</td><td>${fmt(r.mean_main, 2)}</td><td>${fmt(r.mean_kvo, 2)}</td><td>${r.conc45 ? "М" + fmt(r.conc45) : "—"}</td><td>${r.xvi95 ? (Array.isArray(r.xvi95) ? "М" + r.xvi95[1] : "М" + r.xvi95) : "—"}</td></tr>`).join("") +
      `</tbody></table>`;
  })();
})();
