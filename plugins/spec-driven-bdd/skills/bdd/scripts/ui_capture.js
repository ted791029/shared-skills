// 量測頁面上每個 data-testid 元素的 computed style，原型與正式畫面共用同一份程式碼（ui_check.py 量原型、驗收測試量正式畫面）。
// 整份檔案是一個運算式，在頁面中求值後回傳可序列化為 JSON 的物件；任何能在頁面執行 JavaScript 的測試工具都能使用，例如：
//   Playwright：const result = await page.evaluate(fs.readFileSync(process.env.SDD_UI_CAPTURE_JS, 'utf8'))
//   Selenium：result = driver.execute_script('return (' + open(os.environ['SDD_UI_CAPTURE_JS'], encoding='utf-8').read() + '\n)')
//   Cypress：cy.readFile(Cypress.env('SDD_UI_CAPTURE_JS')).then((js) => cy.window().then((win) => win.eval(js)))
// 測試把回傳值以 JSON 寫到 $SDD_UI_CAPTURE_DIR/<原型頁名>@<狀態>.json（預設狀態寫 default），例如 home@empty.json。
// 走進 open 的 Shadow DOM；closed 的 Shadow DOM 量不到，裡面的元素會被 ui_check.py 判為缺少。
(() => {
  const PROPS = ['font-family', 'font-size', 'font-weight', 'font-style', 'line-height', 'letter-spacing', 'text-transform', 'text-decoration-line',
    'color', 'background-color', 'background-image',
    'border-top-width', 'border-right-width', 'border-bottom-width', 'border-left-width',
    'border-top-style', 'border-right-style', 'border-bottom-style', 'border-left-style',
    'border-top-color', 'border-right-color', 'border-bottom-color', 'border-left-color',
    'border-top-left-radius', 'border-top-right-radius', 'border-bottom-right-radius', 'border-bottom-left-radius',
    'padding-top', 'padding-right', 'padding-bottom', 'padding-left', 'box-shadow', 'opacity', 'text-align']
  const PSEUDO = ['content', 'color', 'background-color', 'background-image', 'width', 'height', 'border-top-width', 'border-top-color', 'border-top-left-radius']
  const value = (k, c) => {
    const v = c.getPropertyValue(k)
    if (k === 'font-family') return v.split(',')[0].trim().replace(/["']/g, '').toLowerCase()
    const side = /^border-(top|right|bottom|left)-(style|color)$/.exec(k)
    if (side && c.getPropertyValue(`border-${side[1]}-width`) === '0px') return '-'
    return v
  }
  const elements = {}
  let shadowRoots = 0
  const walk = (root) => {
    for (const e of root.querySelectorAll('*')) {
      if (e.shadowRoot) {
        shadowRoots++
        walk(e.shadowRoot)
      }
      const id = e.getAttribute('data-testid')
      if (!id || elements[id]) continue
      const box = e.getBoundingClientRect()
      const c = getComputedStyle(e)
      if (!box.width || !box.height || c.visibility === 'hidden' || c.display === 'none') continue
      const style = {}
      for (const k of PROPS) style[k] = value(k, c)
      for (const p of ['::before', '::after']) {
        const s = getComputedStyle(e, p)
        style[p] = s.content === 'none' || s.content === 'normal' ? '-' : PSEUDO.map((k) => s.getPropertyValue(k)).join(' | ')
      }
      elements[id] = { tag: e.tagName.toLowerCase(), box: [Math.round(box.left), Math.round(box.top), Math.round(box.width), Math.round(box.height)], style }
    }
  }
  walk(document)
  return {
    url: location.href,
    capturedAt: new Date().toISOString(),
    viewport: [innerWidth, innerHeight],
    colorScheme: matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light',
    shadowRoots,
    elements,
  }
})()
