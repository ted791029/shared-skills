# 圖書館借還書 的交接摘要

- 寫於：Ⓑ 第 2 輪做完
- 主圖：`ood-lib.puml`

## 主圖目前的設計

- 目前最新一版：v4 `ood-lib-history/主圖/v4-B-第2輪.puml`

### 主要類別的職責

| 類別 | 職責（出處） |
|---|---|
| `Library` | 主動物件：跑借書、還書、預約的流程；還書時算罰款並通知還書後的反應（S3–S10、S13、S14） |
| `Member` | 判斷能不能再借：未還的冊數少於上限、沒有停權（S4、S5、Q1） |
| `Book`、`Copy` | 書目與館藏的一冊；`Copy` 記在架、借出、保留中（S6、S7） |
| `Loan` | 一筆借閱：記到期日、算逾期天數，罰款交給 `FinePolicy`（S10–S12、C1） |
| `FinePolicy`、`RegularFine`、`PeriodicalFine` | 逾期罰款：一般書每天 5 元、期刊每天 10 元（S11、C1） |
| `ReturnListener`、`ReservationDesk`、`LoanStatistics` | 還書後的反應：保留給最早的預約、記借閱統計（S14、S16、C2） |
| `Reservation` | 預約一本書目；到館時保留三天並經 `Notifier` 通知預約者（S13–S15、R6、R7、Q4） |
| `Notifier`、`SmsGateway` | 送通知的抽象與簡訊實作（S15、S21、R6） |

### 套了哪些模式

| C# | 模式 | 套在哪裡 |
|---|---|---|
| C1 | Strategy | `Loan` 持有 `FinePolicy`，`RegularFine`、`PeriodicalFine` 是兩種計算；`Library.checkout` 依書目類型建立其中一個 |
| C2 | Observer | `Library` 持有 `ReturnListener` 清單，`returnCopy` 逐一呼叫 `onReturned(copy)`；`ReservationDesk`、`LoanStatistics` 是兩個實作 |

### 流程怎麼串

- 借書：`Library.checkout(member, copy)` → `member.canBorrow()` → 依書目類型建立 `FinePolicy` → 建立 `Loan` → `copy.markBorrowed()`（S3–S7、S11）
- 還書：`Library.returnCopy(copy, today)` → `loan.calculateFine(today)` 交給 `finePolicy.calculate(overdueDays)` → 逐一 `listener.onReturned(copy)`；`ReservationDesk` 找最早的 `Reservation`，`reservation.notifyArrival(today)` 經 `notifier.send` 通知（S8–S10、S14、S15、Q4）
- 預約：`Library.reserve(member, book)` 在每一冊都借出時建立 `Reservation`（S13、Q2）

## 還沒解決的問題

### 需求問題

| Q# | 問題 | 狀態 | 預設 |
|---|---|---|---|
| Q1 | 一位會員一次最多可借幾本 | 預設 | 5 本 |
| Q2 | 期刊能不能預約 | 預設 | 能 |
| Q3 | 逾期罰款有沒有上限 | 預設 | 沒有上限 |
| Q4 | 保留三天從書到館當天還是通知送出當天起算 | 預設 | 通知送出當天起算（由 Ⓑ 第 2 輪 R7 承接） |

### 待處理的發現

| # | 發現 | 去處 |
|---|---|---|
| 10 | Ⓓ 第 1 輪的 Ⓓ-4：Level 0 的 `Library.checkout` 建立罰款插件的 `RegularFine`、`PeriodicalFine`，設計需求 S20 直接寫出新增罰款規則時不能修改借還書流程 | Ⓒ 前半第 3 輪 |

### 下一步要知道的推論前提

| 前提 | 用在哪裡 |
|---|---|
| 一本書目只屬於一種類型（一般書或期刊） | `Library.checkout` 依書目類型只建立一種 `FinePolicy`（C1） |

## 下一步要做什麼與範圍

- 下一步：Ⓒ 前半第 3 輪
- 看的是：v4；比對：v3（Ⓒ 前半第 2 輪看的那一版）
- 要處理的：#10；重核 C1；和 v3 相比改過的元素（R6、R7）
- 下一個 Q#：Q5

### 範圍內的元素

| 元素 | 出處 |
|---|---|
| `Library.checkout` 建立 `RegularFine`、`PeriodicalFine` | S11、S20、C1 |
| `Notifier`、`SmsGateway`、`Reservation` 到 `Notifier` 的線 | S15、S21、R6 |
| `Reservation.notifyArrival(today: Date)` | S15、Q4、R7 |

- OOA 紀錄只讀：S11、S15、S20、S21 的逐句紀錄、設計需求與知識表
