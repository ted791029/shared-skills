/* 第 3 段：先挑再拍 */
scene({bg: 'sky', run() {
  /* 遇到問題：兩件事拍在同一張 */
  const shop = page({milk: 20, green: false}, 640, 150), me = cursor('小安', C.blue, 1500, 1200);
  const price = at(0, '豆漿'), roof = at(0, '雨棚');
  to(me, price - .7, .7, {x: 1225, y: 560}); setPrice(shop, price + .3, 25);
  to(me, roof - .6, .6, {x: 1150, y: 210}); setAwning(shop, roof + .3, true); sfx(roof + .3, 'whoosh');
  const line = rope('M1180 120H9000'), shot = photo({milk: 25, green: true}, '版本 4', 960, 100, {s: 1.7, o: 0});
  $('#W').prepend(line); gsap.set(line, {opacity: 0});
  const s = at(1, '拍成') + .1;
  to(me, s - .9, .6, {x: 1500, y: 1250}); snap(610, 120, 700, 690, s);
  set(shot, s + .02, {opacity: 1}); to(shot, s + .05, .8, {x: 1590, y: 120, scale: .92}); to(shop, s + .1, .8, {x: 330}); fade(line, s + .2, 1); swing(shot, s + .85, -9);
  const boss = bubble('老闆', '雨棚換回紅色！', 1010, 660); pop(boss, at(2, '雨棚'));
  const back = at(3, '一退');
  out(boss, back - .3); wipe(back, 'red', 640, 540, .5); setAwning(shop, back + .1, false, .3); setPrice(shop, back + .25, 20); shake(back + .1); sfx(back + .1, 'crack'); to(shot, back, .5, {opacity: .35});
  const mark = ring(855, 545, 190, 120, at(3, '豆漿')), lost = tag('$25 也不見了', C.ink, 1190, 680); pop(lost, at(3, '跟著'));

  /* 停下來想：回傳換成蛋黃色的時間 */
  const z = think(4, [['一張照片', '一張'], ['只放一件事', '只放']], `<g transform="translate(480 250) scale(1.1)">${photoArt({milk: 25, green: true}, '版本 4')}</g>`);

  /* 加進一樣新東西：準備區 */
  set([shot, lost, line, mark], z + .25, {opacity: 0}); set(shop, z + .25, {x: 150, y: 130, scale: .82}); setAwning(shop, z + .05, true, .05); setPrice(shop, z + .05, 25);
  const line2 = rope('M930 96H9000'); gsap.set(line2, {opacity: 0}); set(line2, z + .3, {opacity: 1});
  const tray = actor(`${rect(6, 12, 760, 330, 40, C.ink, 'opacity=".14"')}${rect(0, 0, 760, 330, 40, '#FFDF85', `stroke="${C.ink}" stroke-width="9" stroke-dasharray="26 20"`)}${rect(250, -36, 260, 72, 36, C.ink)}${text(380, 18, 46, '準備區', {a: 'middle', f: '#fff', c: 'h'})}`, 1090, 540);
  const milk = chip(milkIcon, '豆漿 $25', 700, 300, {r: -4}), green = chip(awningIcon, '綠色雨棚', 700, 440, {r: 4});
  $('#W').append(me); pop([milk, green], z + .6); pop(tray, at(5, '先挑') - .1, {b: 1.3});
  const add1 = at(6, 'git add'), put = at(6, '放進'), word = term(150, 890, '', 'git add', add1, {size: 118});
  set(me, add1 - .1, {x: 900, y: 1200}); to(me, add1 + .1, .7, {x: 980, y: 350}); to(me, put - .1, .8, {x: 1500, y: 700}); to(milk, put - .1, .8, {x: 1300, y: 650, rotation: 0}); sfx(put + .7, 'clip'); bump(tray, put + .7, 1.03); to(me, put + .95, .6, {x: 1700, y: 1200});
  const commit = at(7, 'git commit'); to(word, commit - .3, .25, {opacity: 0, y: -40}); term(150, 890, '', 'git commit', commit, {size: 118});
  const c = at(7, '只拍') + .35, v4 = photo({milk: 25, green: false}, '版本 4', 1470, 540, {s: .72, o: 0});
  snap(1070, 500, 800, 400, c); set(v4, c + .02, {opacity: 1}); set(milk, c + .02, {opacity: 0}); to(v4, c + .3, .8, {x: 1130, y: 96, scale: .72}); swing(v4, c + 1.1, 9);
  /* 沒挑的留給下一張 */
  const rest = at(8, '沒挑'), next = at(8, '留給') + .9, v5 = photo({milk: 25, green: true}, '版本 5', 1470, 540, {s: .72, o: 0});
  bump(green, rest); to(green, next - 1, .6, {x: 1300, y: 650, rotation: 0}); sfx(next - 1, 'whoosh');
  snap(1070, 500, 800, 400, next); set(v5, next + .02, {opacity: 1}); set(green, next + .02, {opacity: 0}); to(v5, next + .25, .7, {x: 1480, y: 96, scale: .72}); swing(v5, next + .95, -9);
}, tail: 2.4});
