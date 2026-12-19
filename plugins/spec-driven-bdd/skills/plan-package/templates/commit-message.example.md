deliver(004-ranking#2): 排行榜同分名次與原始碼目錄調整

需求
- 使用者故事 1 查看排行榜（FR-001、FR-003、NFR-001）
- 使用者故事 2 移除連猜三次（FR-002）

開發發現
- AC-08 對局中的玩家不能離開房間
- AC-09 自己在榜上時，暱稱後面必須標示「（你）」

技術修正
- 資料模型宣告了外鍵 fk_guesses_room_id，實際的資料庫沒有建立
- 分數相同的玩家顯示成不同名次，違反 FR-003
- 原始碼目錄 `backend/app/ranking/` 改為 `backend/app/modules/ranking/`
