/* 影片引擎：同一條時間軸，seek(秒) 必定得到同一格畫面。場景寫法見 scene.example.js，工具清單見 畫面工具.md。 */
const C = {sky: '#BFE3F0', ink: '#17233F', red: '#E9452F', egg: '#FFC629', white: '#fff', green: '#2E9E6B', blue: '#2F6BFF', soft: '#E9EEF2', gray: '#9AA8B8', wood: '#5B3A29', cream: '#F8E4BF'};
const VOICE = FILM.lines, T0 = [], SFX = [], FX = [], SUB = [], DYN = [], BG = [];
let DUR = 0, SCENE = null, uid = 0, seed = 7;
const scene = s => { SCENE = s; };
const clean = s => s.replace(/[^\p{L}\p{N}]/gu, '');

/* 畫圖 */
const $ = s => typeof s == 'string' ? document.querySelector(s) : s, $$ = s => [...document.querySelectorAll(s)];
const add = (parent, svg) => { const g = document.createElementNS('http://www.w3.org/2000/svg', 'g'); g.innerHTML = svg; $(parent).append(g); return g; };
const rnd = (a = 0, b = 1) => { seed = seed * 16807 % 2147483647; return a + (b - a) * seed / 2147483647; };
const rect = (x, y, w, h, r, f, e = '') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${f}" ${e}/>`;
const text = (x, y, size, t, o = {}) => `<text x="${x}" y="${y}" font-size="${size}" fill="${o.f || C.ink}" text-anchor="${o.a || 'start'}" class="${o.c || ''}" ${o.e || ''}>${t}</text>`;
const width = (t, size) => [...t].reduce((n, c) => n + (c > '\u2000' ? 1 : .62), 0) * size;

/* 物件：外層管位置，內層 .i 管彈跳 */
const actor = (svg, x, y, o = {}) => { const g = add(o.in || '#W', `<g class="i">${svg}</g>`); g.id = o.id || 'a' + uid++; gsap.set(g, {x, y, scale: o.s ?? 1, rotation: o.r || 0, opacity: o.o ?? 1, svgOrigin: '0 0'}); g.i = g.firstElementChild; return g; };
const hang = (svg, x, y, o = {}) => actor(`<g class="sw">${svg}</g>`, x, y, o);
const rope = (d, o = {}) => { const g = add(o.in || '#W', `<path d="${d}" fill="none" stroke="${o.c || C.ink}" stroke-width="${o.w || 9}" stroke-linecap="round" pathLength="1"/>`); g.p = g.firstElementChild; return g; };
const chip = (icon, t, x, y, o = {}) => { const w = Math.max(330, 148 + width(t, 42)), g = actor(`${rect(4, 8, w, 112, 26, C.ink, 'opacity=".18"')}${rect(0, 0, w, 112, 26, '#fff')}<g transform="translate(18 14)">${icon}</g>${text(118, 72, 42, t, {c: 'h'})}`, x, y, o); g.w = w; return g; };
const tag = (t, c, x, y, o = {}) => { const w = width(t, 40) + 46; return actor(`${rect(-w / 2 + 4, 6, w, 62, 16, C.ink, 'opacity=".2"')}${rect(-w / 2, 0, w, 62, 16, c, 'stroke="#fff" stroke-width="5"')}${text(0, 45, 40, t, {f: o.f || '#fff', a: 'middle', c: 'h'})}`, x, y, o); };
const cursor = (who, c, x, y, o = {}) => { const w = width(who, 34) + 44; return actor(`<path d="M0 0L0 62L17 47L29 74L42 68L30 42L52 40Z" fill="${c}" stroke="#fff" stroke-width="6" stroke-linejoin="round"/>${rect(44, 66, w, 54, 27, c)}${text(44 + w / 2, 105, 34, who, {f: '#fff', a: 'middle', c: 'h'})}`, x, y, o); };
const bubble = (who, t, x, y, o = {}) => { const w = Math.max(300, width(t, 50) + 90), n = width(who, 30) + 44; return actor(`${rect(5, 9, w, 130, 34, C.ink, 'opacity=".18"')}${rect(0, 0, w, 130, 34, '#fff')}<path d="M${w * .62} 126l52 52v-60z" fill="#fff"/>${rect(-14, -26, n, 50, 25, C.ink)}${text(-14 + n / 2, 9, 30, who, {f: '#fff', a: 'middle', c: 'h'})}${text(w / 2, 84, 50, t, {a: 'middle', c: 'h'})}`, x, y, o); };
const laptop = (who, c, inner, x, y, o = {}) => { const id = 'lp' + uid++; return actor(`${rect(-40, 712, 1280, 70, 30, '#2B3550')}${rect(-40, 712, 1280, 18, 8, '#46537A')}${rect(0, 0, 1200, 716, 34, C.ink)}<clipPath id="${id}">${rect(26, 26, 1148, 664, 16, '#fff')}</clipPath><g clip-path="url(#${id})">${rect(26, 26, 1148, 664, 0, o.bg || C.egg)}<g class="in">${inner}</g><g class="off" opacity="0">${rect(26, 26, 1148, 664, 0, '#0B1224')}<path d="M620 300L480 90M620 300L900 40M620 300L1120 380M620 300L760 690M620 300L300 640M620 300L60 340" stroke="#8FA0C8" stroke-width="7" fill="none"/></g></g>${rect(480, 726, 240, 70, 35, c)}${text(600, 777, 48, who, {f: '#fff', a: 'middle', c: 'h'})}`, x, y, o); };

/* 時間 */
gsap.ticker.lagSmoothing(0);
const tl = gsap.timeline({paused: true}), cam = {x: 960, y: 540, s: 1, sh: 0};
const sfx = (t, n) => SFX.push([t, n]), fx = (t, d) => FX.push([t, t + d]);
const at = (i, s, k = 0) => { const m = []; let a = ''; if (!VOICE[i]) throw Error(`沒有第 ${i} 句旁白（從 0 開始數）`); VOICE[i].words.forEach(w => { for (const c of clean(w[0])) { m.push(w); a += c; } }); s = clean(s); let p = -1; for (let j = 0; j <= k; j++) p = a.indexOf(s, p + 1); if (p < 0) throw Error(`第 ${i} 句旁白沒有「${s}」：${a}`); const x = m[p]; let q = p; while (q && m[q - 1] == x) q--; return T0[i] + x[1] + (x[2] - x[1]) * (p - q) / clean(x[0]).length; };
const endOf = i => T0[i] + VOICE[i].words.at(-1)[2];
const to = (e, t, d, v, ease = 'power3.inOut') => tl.to(e, {...v, duration: d, ease}, t), set = (e, t, v) => tl.set(e, v, t);
const fade = (e, t, o = 0, d = .25) => tl.to(e, {opacity: o, duration: d, ease: 'none'}, t);
const pop = (e, t, o = {}) => { for (const x of [].concat(e)) { const q = x.i || x; gsap.set(q, {scale: 0, transformOrigin: o.o || '50% 50%'}); tl.to(q, {scale: 1, duration: o.d || .5, ease: `back.out(${o.b || 1.9})`}, t); } if (!o.q) sfx(t, 'pop'); };
const out = (e, t, d = .25) => { for (const x of [].concat(e)) tl.to(x.i || x, {scale: 0, transformOrigin: '50% 50%', duration: d, ease: 'back.in(1.7)'}, t); };
const bump = (e, t, k = 1.12) => tl.to(e.i || e, {scale: k, transformOrigin: '50% 50%', duration: .1, yoyo: true, repeat: 1, ease: 'sine.inOut'}, t) && fx(t, .2);
const fly = (e, t, d, v, lift = 120) => { const {x, y, ...r} = v, y0 = e._y ?? gsap.getProperty(e, 'y'), top = Math.min(y0, y) - lift; tl.to(e, {x, duration: d, ease: 'power2.inOut'}, t).to(e, {y: top, duration: d * .5, ease: 'sine.out'}, t).to(e, {y, duration: d * .5, ease: 'sine.in'}, t + d * .5); e._y = y; if (Object.keys(r).length) tl.to(e, {...r, duration: d, ease: 'power2.inOut'}, t); sfx(t, 'whoosh'); };
const swing = (e, t, a = 8) => { const q = $(e).querySelector('.sw'); tl.to(q, {rotation: a, svgOrigin: '0 0', duration: .09, ease: 'sine.out'}, t).to(q, {rotation: 0, svgOrigin: '0 0', duration: 1.9, ease: 'elastic.out(1.3,.28)'}, t + .09); fx(t, .5); sfx(t, 'clip'); };
const camTo = (t, d, v, e = 'power3.inOut') => tl.to(cam, {...v, duration: d, ease: e}, t);
const shake = (t, a = 22, d = .5) => { set(cam, t, {sh: a}); tl.to(cam, {sh: 0, duration: d, ease: 'power2.out'}, t + .001); fx(t, d); };
const wipe = (t, c, x = 960, y = 540, d = .65) => { const e = document.createElementNS('http://www.w3.org/2000/svg', 'circle'); gsap.set(e, {attr: {cx: x, cy: y, r: 0}, fill: C[c]}); $('#bg').append(e); tl.to(e, {attr: {r: 2300}, duration: d, ease: 'power3.in'}, t); BG.push([t + d * .8, c]); };
const flash = (t, o = .95) => { set('#flash', t, {opacity: o}); tl.to('#flash', {opacity: 0, duration: .35, ease: 'power1.out'}, t + .03); fx(t, .4); sfx(t, 'shutter'); };
const draw = (r, t, d = .7, e = 'power2.inOut') => { gsap.set(r.p, {strokeDasharray: '1.02 1.02', strokeDashoffset: 1.03, opacity: 0}); set(r.p, t, {opacity: 1}); tl.to(r.p, {strokeDashoffset: 0, duration: d, ease: e}, t); };
const ring = (x, y, w, h, t, o = {}) => { const g = rope(`M${x - w / 2} ${y + 6}C${x - w / 2} ${y - h * .7} ${x + w / 2} ${y - h * .7} ${x + w / 2} ${y}S${x - w / 2 + 10} ${y + h * .75} ${x - w / 2 - 6} ${y - 14}`, {c: o.c || C.red, w: o.w || 11, in: o.in}); draw(g, t, .45); sfx(t, 'tick'); if (o.off) fade(g, o.off); return g; };
const term = (x, y, small, big, t, o = {}) => { const z = o.size || 150, em = c => c > '\u2000' ? 1 : .6, xs = []; let w = 0; for (const c of big) { xs.push(w); w += em(c) * z; } const g = add(o.in || '#W', `${small ? text(x + 4, y - z * .98, z * .4, small, {c: 'h', f: o.f2 || C.ink}) : ''}<g>${[...big].map((c, i) => c == ' ' ? '' : text(x + xs[i], y, z, c, {c: 'm', f: o.f || C.red})).join('')}</g>${rect(x + 4, y + z * .2, w - 10, z * .085, z * .04, o.f2 || C.ink)}`), [a, l, u] = small ? g.children : [null, ...g.children]; if (a) { gsap.set(a, {opacity: 0, x: -50}); to(a, t - .25, .45, {opacity: 1, x: 0}, 'power3.out'); } gsap.set([...l.children], {y: z * .7, opacity: 0}); tl.to([...l.children], {y: 0, opacity: 1, duration: .42, stagger: .04, ease: 'back.out(1.7)'}, t); gsap.set(u, {scaleX: 0, transformOrigin: '0 50%'}); to(u, t + .3, .45, {scaleX: 1}, 'power3.out'); for (let i = 0; i < Math.min(6, big.length); i++) sfx(t + i * .045, 'tick'); g.w = w; return g; };
const live = f => DYN.push(f);

/* 停下來想：蓋掉世界，左邊放圖，右邊放問題。回傳這一幕結束的時間 */
const think = (i, lines, art = '', o = {}) => {
  lines = lines.map(([l, ...k]) => [l.replace(/[？?\s]+$/, ''), ...k]);
  const t = T0[i] - .4, z = T0[i + 1] - .35, Y = j => (lines.length > 2 ? 420 : 470) + j * 165, last = lines.length - 1, size = Math.min(118, 840 / (Math.max(...lines.map(l => width(l[0], 1))) + .9));
  const g = add('#F', `<g>${art}</g>${lines.map((l, j) => `<g>${text(960, Y(j), size, l[0], {c: 'h', f: j == last ? C.egg : '#fff'})}</g>`).join('')}<g>${text(960 + width(lines[last][0], size) + 14, Y(last), size * 1.27, '？', {c: 'h', f: C.egg})}</g>${rect(966, Y(last) + 92, 560, 14, 7, '#33436B')}${rect(966, Y(last) + 92, 560, 14, 7, C.egg)}`), k = [...g.children], a = k[0], L = k.slice(1, 1 + lines.length), [q, b1, b2] = k.slice(1 + lines.length);
  wipe(t, 'ink', 560, 560); set('#W', t + .62, {opacity: 0});
  gsap.set(a, {opacity: 0, y: 120}); to(a, t + .5, .6, {opacity: 1, y: 0}, 'back.out(1.5)');
  L.forEach((e, j) => { gsap.set(e, {opacity: 0, y: 80}); const s = at(i, lines[j][1]); to(e, s, .45, {opacity: 1, y: 0}, 'back.out(1.8)'); sfx(s, 'pop'); });
  const e = endOf(i); gsap.set(q, {scale: 0, rotation: -60, transformOrigin: '50% 80%'}); to(q, e - .35, .6, {scale: 1, rotation: 0}, 'back.out(2.5)');
  gsap.set([b1, b2], {scaleX: 0, transformOrigin: '0 50%'}); to(b1, e, .3, {scaleX: 1}); tl.to(b2, {scaleX: 1, duration: Math.max(.2, z - e - .15), ease: 'none'}, e + .1);
  to(g, z, .25, {opacity: 0, y: -50}, 'power2.in'); wipe(z, o.next || 'egg', 1300, 540); if (o.world !== false) set('#W', z + .3, {opacity: 1});
  live(T => a.setAttribute('transform', `rotate(${Math.sin(T * 1.9) * 2} 480 540)`));
  return z;
};
/* 片尾：深藍底兩行結語，下面小字寫假設與來源 */
const closing = (t, lines, notes = []) => {
  wipe(t, 'ink'); fade('#W', t + .45, 0, .15);
  const n = lines.length, g = lines.map((l, j) => add('#F', text(960, (n > 1 ? 440 : 540) + j * 200, Math.min(130, 1700 / width(l[0], 1)), l[0], {a: 'middle', c: 'h', f: j == n - 1 ? C.egg : '#fff'})));
  g.forEach((e, j) => { gsap.set(e, {opacity: 0, y: 70}); to(e, l1(lines[j]), .5, {opacity: 1, y: 0}, 'back.out(1.6)'); sfx(l1(lines[j]), 'pop'); });
  const e = endOf(VOICE.length - 1), s = add('#F', notes.map((x, j) => text(960, 800 + j * 52, Math.min(32, 1760 / width(x, 1)), x, {a: 'middle', f: '#AEBBD6'})).join('')); gsap.set(s, {opacity: 0}); fade(s, e + .5, 1, .5); sfx(e + .2, 'ding');
};
const l1 = l => at(VOICE.length - 1, l[1]);

/* 開場、段落銜接、字幕與每一格 */
const go = () => {
  if (!SCENE) throw Error('場景檔沒有呼叫 scene({...})');
  const bg = SCENE.bg || 'sky', gaps = VOICE.map((v, i) => SCENE.gap?.[i] ?? (v.think ? 2.4 : .5)), last = VOICE.length - 1;
  $('#bg').innerHTML = rect(0, 0, 1920, 1080, 0, C[FILM.first ? bg : 'egg']); BG.push([-1, FILM.first ? bg : 'egg']);
  let t = .75; VOICE.forEach((v, i) => { T0.push(t); t += v.words.at(-1)[2] + (i < last ? gaps[i] : 0); });
  DUR = Math.round((t + (SCENE.tail || (FILM.last ? 4 : 1.4))) * 60) / 60;
  if (!FILM.first) { const e = add('#bg', rect(0, 0, 3000, 1080, 0, C[bg])); gsap.set('#wh', {x: 2300}); gsap.set(e, {x: 2100}); to(e, 0, .55, {x: 0}, 'power3.out'); to('#wh', 0, .75, {x: 0}, 'power3.out'); BG.push([.05, bg]); sfx(0, 'whoosh'); }
  SCENE.run();
  if (FILM.last) fade('#fh', DUR - .6, 0, .5);
  else { to('#wh', DUR - .45, .45, {x: -2300}, 'power3.in'); to('#fh', DUR - .45, .45, {x: -2300}, 'power3.in'); sfx(DUR - .4, 'whoosh'); }
  VOICE.forEach((v, i) => { let k = 0; const Q = []; for (const p of v.text.match(/[^，。？！；：]+[，。？！；：]*/g)) { const c = clean(p), k0 = k; if (!c) continue; let s = ''; while (k < v.words.length && s.length < c.length) s += clean(v.words[k++][0]); if (k > k0) Q.push([p.replace(/[，。；：]$/, '').trim(), v.words[k0][1], v.words[k - 1][2]]); } Q.forEach((p, j) => SUB.push([p[0], T0[i] + p[1] - .05, T0[i] + (Q[j + 1] ? Q[j + 1][1] - .05 : p[2] + .35)])); });
  $('#sub').innerHTML = text(960, 1022, 46, '', {a: 'middle', e: 'id="st" stroke-width="14" stroke-linejoin="round" paint-order="stroke"'});
  BG.sort((a, b) => a[0] - b[0]); tl.time(DUR); seek(0);
};
window.seek = t => {
  tl.time(t); const s = SUB.find(s => t >= s[1] && t < s[2]), e = $('#st'), b = BG.filter(x => x[0] <= t).at(-1)[1];
  $('#W').setAttribute('transform', `translate(${960 + cam.sh * Math.sin(t * 95)} ${540 + cam.sh * Math.cos(t * 81) + Math.sin(t * .7) * 4}) scale(${cam.s}) translate(${-cam.x} ${-cam.y})`);
  DYN.forEach(f => f(t)); e.textContent = s ? s[0] : ''; e.setAttribute('fill', b == 'ink' || b == 'red' ? '#fff' : C.ink); e.setAttribute('stroke', C[b]);
};
window.ready = async () => { const a = document.querySelector('svg').textContent + JSON.stringify(FILM) + SCENE.run; await Promise.all([document.fonts.load('900 40px "Chiron GoRound TC"', a), document.fonts.load('700 40px "Chiron GoRound TC"', a), document.fonts.load('800 40px "JetBrains Mono"', 'git')]); return [...document.fonts].some(f => f.family.includes('Chiron') && f.status == 'loaded') && [...document.fonts].some(f => f.family.includes('JetBrains') && f.status == 'loaded'); };
window.info = () => ({SFX, FX, SUB, T0, DUR});
