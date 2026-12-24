<!-- 重複開始：這個 plan 的第 1 次交付時寫一次，可無 -->
deliver({{plan_folder_name}}): {{iteration_title}}
<!-- 重複結束 -->
<!-- 重複開始：這個 plan 的第 2 次以後的交付、沒有以 merge 併入 main 時寫一次，可無；files 有 rebase 時這個 commit 包含整個 feature，標題寫整個功能 -->
deliver({{plan_folder_name}}#{{delivery_number}}): {{iteration_title}}
<!-- 重複結束 -->
<!-- 重複開始：這次交付以 merge 併入 main 時寫一次，可無 -->
deliver({{plan_folder_name}}#{{delivery_number}}): 併入 main {{main_commit}}，{{iteration_title}}
<!-- 重複結束 -->

<!-- 重複開始：這次交付包含併入 main 的結果時一段，沒有則省略 -->
合併
- main 的 {{main_commit}}
<!-- 重複開始：review.md 中每個已回答的問題一行，沒有則省略；改到同事的規則時寫出規則名稱 -->
- {{question_title}} → {{decision}}
<!-- 重複結束 -->

<!-- 重複結束 -->
需求
<!-- 重複開始：每個使用者故事一行 -->
- 使用者故事 {{story_number}} {{story_title}}（{{requirement_ids}}）
<!-- 重複結束 -->
<!-- 重複開始：技術修正 plan 沒有使用者故事時寫一次，可無 -->
- 無（技術修正）
<!-- 重複結束 -->

開發發現
<!-- 重複開始：每個標 @開發發現 的 AC 一行 -->
- {{ac_id}} {{rule_name}}
<!-- 重複結束 -->
<!-- 重複開始：沒有標 @開發發現 的 AC 時寫一次，可無 -->
- 無
<!-- 重複結束 -->

技術修正
<!-- 重複開始：技術項.md 的每個問題一行 -->
- {{technical_problem}}
<!-- 重複結束 -->
<!-- 重複開始：技術項.md 不存在或沒有任何一行時寫一次，可無 -->
- 無
<!-- 重複結束 -->
<!-- 重複開始：files 的 rebase.coauthors 有內容時一段，沒有則省略 -->

<!-- 重複開始：每個共同作者一行 -->
Co-authored-by: {{coauthor_name_and_email}}
<!-- 重複結束 -->
<!-- 重複結束 -->
