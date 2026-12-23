// 종목 상세를 펼칠 때 캔들 차트를 SVG로 그린다. 행: [날짜,시,고,저,종,거래량,MA5,MA20,MA60,MA120]
(() => {
  const NS = 'http://www.w3.org/2000/svg';
  const MA = [['5일', '#e8890c'], ['20일', '#2e9e44'], ['60일', '#8e44ad'], ['120일', '#777']];
  const fmt = v => Math.round(v).toLocaleString('ko-KR');
  const el = (p, tag, attrs, text) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    return p.appendChild(e);
  };

  function draw(box, count) {
    if (box.dataset.done && count == null) return;
    box.dataset.done = 1;
    count = count || 60;
    const data = JSON.parse(box.querySelector('script').textContent);
    const rows = data.rows.slice(-count), level = data.level;
    box.querySelectorAll('.tool,.info,svg,.legend').forEach(e => e.remove());
    const tool = box.appendChild(document.createElement('div'));
    tool.className = 'tool';
    [60, 120].forEach(n => {
      const b = tool.appendChild(document.createElement('button'));
      b.textContent = `일봉 ${n}일`;
      if (n === count) b.className = 'on';
      b.onclick = () => draw(box, n);
    });
    // 화면 폭에 맞춰 그려야 휴대폰에서도 봉이 뭉개지지 않는다
    const W = Math.max(340, Math.min(box.clientWidth || 1000, 1060));
    const H = 440, L = 8, R = 62, PH = 320, VT = 340, VH = 75;
    // 세로 범위는 봉 기준. 멀리 있는 이동평균선 때문에 봉이 납작해지지 않게 한다
    const values = rows.flatMap(r => [r[2], r[3]]).concat(level ?? []);
    const max = Math.max(...values), min = Math.min(...values), span = max - min || 1;
    const vmax = Math.max(...rows.map(r => r[5])) || 1;
    const step = (W - L - R) / rows.length;
    const x = i => L + step * (i + 0.5), y = v => 10 + (max - v) / span * (PH - 20);
    const info = box.appendChild(document.createElement('div'));
    info.className = 'info';
    const svg = el(box, 'svg', { viewBox: `0 0 ${W} ${H}`, width: '100%' });

    for (let k = 0; k <= 4; k++) {
      const v = min + span * k / 4;
      el(svg, 'line', { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: '#eee' });
      el(svg, 'text', { x: W - R + 6, y: y(v) + 4, 'font-size': 12, fill: '#555' }, fmt(v));
    }
    rows.forEach((r, i) => {
      const [date, o, h, l, c, v] = r;
      const color = c > o ? '#d62c2c' : c < o ? '#1f63c4' : '#555';
      const w = Math.max(step * 0.7, 1);
      el(svg, 'line', { x1: x(i), x2: x(i), y1: y(h), y2: y(l), stroke: color });
      el(svg, 'rect', { x: x(i) - w / 2, y: y(Math.max(o, c)), width: w,
        height: Math.max(Math.abs(y(o) - y(c)), 1), fill: color });
      el(svg, 'rect', { x: x(i) - w / 2, y: VT + VH * (1 - v / vmax), width: w,
        height: VH * v / vmax, fill: color, opacity: 0.6 });
      if (i % Math.ceil(rows.length / (W / 110)) === 0) el(svg, 'text', { x: x(i), y: H - 6, 'font-size': 12, fill: '#555' },
        `${date.slice(4, 6)}/${date.slice(6)}`);
    });
    const clip = `clip-${box.closest('details').id}`;
    el(el(svg, 'clipPath', { id: clip }), 'rect', { x: L, y: 0, width: W - L - R, height: PH });
    MA.forEach(([, color], n) => {
      const pts = rows.map((r, i) => r[6 + n] == null ? null : `${x(i)},${y(r[6 + n])}`).filter(Boolean);
      el(svg, 'polyline', { points: pts.join(' '), fill: 'none', stroke: color, 'stroke-width': 1.3,
        'clip-path': `url(#${clip})` });
    });
    if (level != null) {
      el(svg, 'line', { x1: L, x2: W - R, y1: y(level), y2: y(level), stroke: '#c0392b', 'stroke-dasharray': '6 4' });
      el(svg, 'text', { x: L + 4, y: y(level) - 5, 'font-size': 12, fill: '#c0392b' }, `돌파선 ${fmt(level)}`);
    }
    const cursor = el(svg, 'line', { y1: 0, y2: VT + VH, stroke: '#999', 'stroke-dasharray': '3 3', visibility: 'hidden' });

    const show = i => {
      const r = rows[i];
      info.textContent = `${r[0]}  시 ${fmt(r[1])}  고 ${fmt(r[2])}  저 ${fmt(r[3])}  종 ${fmt(r[4])}  거래량 ${fmt(r[5])}`;
    };
    const move = e => {
      const rect = svg.getBoundingClientRect();
      const px = (e.clientX - rect.left) / rect.width * W;
      const i = Math.max(0, Math.min(rows.length - 1, Math.floor((px - L) / step)));
      cursor.setAttribute('x1', x(i)); cursor.setAttribute('x2', x(i));
      cursor.setAttribute('visibility', 'visible');
      show(i);
    };
    svg.addEventListener('pointermove', move);
    svg.addEventListener('pointerdown', move);
    show(rows.length - 1);

    const legend = box.appendChild(document.createElement('div'));
    legend.className = 'legend';
    MA.forEach(([name, color]) => {
      const s = legend.appendChild(document.createElement('span'));
      s.textContent = `━ ${name}선 `;
      s.style.color = color;
    });
  }

  const open = d => { d.open = true; draw(d.querySelector('.chart')); };
  document.querySelectorAll('details').forEach(d =>
    d.addEventListener('toggle', () => { if (d.open) draw(d.querySelector('.chart')); }));
  const go = id => {
    const d = document.getElementById(id);
    if (d && d.tagName === 'DETAILS') { open(d); d.scrollIntoView(); }
  };
  addEventListener('click', e => {
    const a = e.target.closest('a[href^="#s"]');
    if (a) { e.preventDefault(); go(a.getAttribute('href').slice(1)); }
  });
  go(location.hash.slice(1));
})();
