/* 整支影片共用的物件：早餐店的點餐網頁、把網頁拍成的照片 */
const awning = (w, h, n, c = C.red) => { const d = w / n; let s = ''; for (let i = 0; i < n; i++) s += `<path d="M${i * d} 0H${(i + 1) * d}V${h}a${d / 2} ${d / 2} 0 0 1 ${-d} 0Z" fill="${i % 2 ? '#fff' : c}"/>`; return s + rect(0, 0, w, h * .16, 0, C.ink, 'opacity=".14"'); };
const eggIcon = `${[0, 1, 2].map(i => `<g transform="translate(${6 + i * 24} ${24 + i * 3}) rotate(-12)">${rect(0, 0, 24, 46, 10, '#F2A81D')}${rect(3, 3, 18, 40, 8, '#FFD65C')}</g>`).join('')}`;
const milkIcon = `<g transform="translate(14 2)"><path d="M34 -4l8 24" stroke="${C.red}" stroke-width="7" stroke-linecap="round"/><path d="M6 22H50L45 78H11Z" fill="#FFF3DC"/>${rect(1, 14, 54, 12, 6, C.green)}</g>`;
const awningIcon = `<g transform="translate(0 18)">${awning(84, 34, 4, C.green)}</g>`;

/* s = {milk: 豆漿價格, green: 雨棚是不是綠色} */
const pageArt = s => `${rect(6, 14, 640, 620, 28, C.ink, 'opacity=".16"')}${rect(0, 0, 640, 620, 26, '#fff')}
 ${text(320, 184, 40, '早安早餐店', {a: 'middle', c: 'h'})}
 ${[[eggIcon, '蛋餅', 35], [milkIcon, '豆漿', s.milk]].map(([icon, name, price], i) => `<g transform="translate(24 ${216 + i * 122})">${rect(0, 0, 592, 108, 20, C.soft)}<g transform="translate(24 12)">${icon}</g>${text(134, 71, 42, name)}<g class="price${i}">${text(562, 71, 42, '$' + price, {a: 'end', c: 'h'})}</g></g>`).join('')}
 ${rect(24, 478, 592, 116, 22, C.ink)}${text(54, 550, 42, '購物車 2 件', {f: '#fff'})}<g class="total">${text(580, 552, 46, '$' + (35 + s.milk), {f: C.egg, c: 'h', a: 'end'})}</g>
 <g class="red">${awning(640, 92, 8)}</g><g class="green" ${s.green ? '' : 'opacity="0"'}>${awning(640, 92, 8, C.green)}</g>`;
const page = (s, x, y, o) => actor(pageArt(s), x, y, o);

/* 照片：掛點在上緣中間，用 swing() 搖擺 */
const photoArt = (s, label) => `${rect(-196, 18, 392, 440, 10, C.ink, 'opacity=".18"')}${rect(-200, 8, 400, 440, 10, '#fff')}${text(0, 426, 44, label, {a: 'middle', c: 'h'})}<g transform="translate(-176 28) scale(.55)">${pageArt(s)}</g>${rect(-14, -26, 28, 70, 8, C.red)}`;
const photo = (s, label, x, y, o) => hang(photoArt(s, label), x, y, o);

/* 網頁上的改動 */
const setPrice = (page, t, price) => { const g = page.querySelector('.price1'); tl.to(g, {y: -26, opacity: 0, duration: .1}, t).set(g.firstElementChild, {textContent: '$' + price}, t + .1).set(page.querySelector('.total text'), {textContent: '$' + (35 + price)}, t + .1).set(g, {y: 30}, t + .1).to(g, {y: 0, opacity: 1, duration: .4, ease: 'back.out(2.5)'}, t + .11); sfx(t, 'tick'); };
const setAwning = (page, t, green, d = .4) => fade(page.querySelector('.green'), t, green ? 1 : 0, d);

/* 觀景窗對準之後按快門 */
const snap = (x, y, w, h, t) => { const c = 60, g = actor(`<path d="M0 ${c}V22A22 22 0 0 1 22 0H${c}M${w - c} 0H${w - 22}A22 22 0 0 1 ${w} 22V${c}M${w} ${h - c}V${h - 22}A22 22 0 0 1 ${w - 22} ${h}H${w - c}M${c} ${h}H22A22 22 0 0 1 0 ${h - 22}V${h - c}" fill="none" stroke="${C.ink}" stroke-width="15" stroke-linecap="round"/>`, x, y, {o: 0}); fade(g, t - .5, 1, .2); set(g, t + .02, {opacity: 0}); flash(t); };
