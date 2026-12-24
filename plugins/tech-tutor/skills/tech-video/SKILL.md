---
name: tech-video
description: 使用者想把一門技術或已有的技術筆記做成解說影片（mp4），或要修改已經做好的技術影片，或呼叫 /tech-video 時使用此 skill。弄懂技術、撰寫或修改技術筆記交由 learn-tech，網頁與前端畫面的動態交由 ui-design；剪輯既有錄影、實拍與宣傳片不在範圍內。
---

## SOP

### Phase 1 --- 取得內容

1. READ 讀取使用者想做成影片的技術、`learn/<英文技術名>/notes.json` 與既有的 `video/`；已有影片而只要修改時，要改旁白直接到 Phase 2、只改畫面直接到 Phase 3，只改要動的那一段。
2. DELEGATE 依 [learn-tech](../learn-tech/SKILL.md) 在沒有 `notes.json` 時產出筆記，完成後接著執行 Phase 2，不停下來詢問。

### Phase 2 --- 旁白

1. WRITE 依 [影片拍法](rules/影片拍法.md) 與 [script.json](templates/script.json) 與 [script.example.json](templates/script.example.json) 選定比喻並撰寫 `learn/<英文技術名>/video/script.json`，技術內容只取自 `notes.json`。
2. DELEGATE 依 [make_video.py](scripts/make_video.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 voice 產生旁白語音與每個字的時間。

### Phase 3 --- 畫面

1. WRITE 依 [影片拍法](rules/影片拍法.md) 與 [畫面工具](rules/baselines/畫面工具.md) 與 [props.js](templates/props.js) 與 [props.example.js](templates/props.example.js) 與 [scene.js](templates/scene.js) 與 [scene.example.js](templates/scene.example.js) 撰寫 `video/props.js` 的共用物件與每一段的 `video/scene-<第幾段>.js`。
2. DELEGATE 依 [make_video.py](scripts/make_video.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 sheet 把每一段填入 [film.html](templates/film.html) 與 [film.js](templates/film.js) 並抽格拼成總覽圖，需要看特定秒數時加 `--at`，不讀這兩個檔案與腳本的原始碼。
3. THINK 逐張查看總覽圖，有字疊字、東西出界、看不懂在演什麼或畫面和旁白對不上時回到 Step 1。

### Phase 4 --- 合成與檢查

1. DELEGATE 依 [make_video.py](scripts/make_video.py) 與 [腳本執行規範](rules/script-執行規範.md) 在背景以 render 只錄有改動的段落（每分鐘的影片約錄兩分鐘），合成 `learn/<英文技術名>/video.mp4` 並產出檢查結果與可疑時間的逐格圖。
2. THINK 依檢查結果查看逐格圖，有畫面閃錯、停住太久、旁白漏字或聲音與畫面不一樣長時回到 Phase 3 Step 1，最多修兩次。

### Phase 5 --- 回覆

1. WRITE 在對話中寫影片的完整路徑與長度、每一段講什麼、修兩次後仍沒通過的項目，並請使用者聽發音。
