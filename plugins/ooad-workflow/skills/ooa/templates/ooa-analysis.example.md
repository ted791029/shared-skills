# 會議室預約系統 — OOA 分析紀錄

- 需求來源：[requirements.md](requirements.md)
- 分析方法：[ooa-sop.svg](ooa-sop.svg)（物件導向分析：詳細思路圖）
- 重跑 1（2026-12-08）：S2；送回原因：所在樓層沒有抽出（使用者）

## 閱讀說明

- 標註：`〔詞〕類別P1` 是點，`⟨片語⟩關聯L1` 是線，編號對到本句的點表、線表；`〔詞〕✗` 是捨棄；沒有標記的是前面已經抽過的。
- 路徑：節點編號接答案，全形括號是依據；只有要判斷的地方才寫依據。
- 增量圖只畫本句新增的元素，**黃底**是本句新開的類別；線上的 `[S#-L#]` 對到產生它的句子。
- 基數 `A 1 → B 0..*`：每個 B 對應 1 個 A，每個 A 對應 0..* 個 B；`→` 單向、`—` 雙向。

| 節點 | 問什麼 |
|---|---|
| 1.1 | 具備特定意義的詞彙？ |
| 1.2 | 是可實際存在的實體？ |
| 1.3 | 不是抽象的分類名詞？（否：存在且唯一 → 物件） |
| 1.4 | 開新屬性 |
| 1.5 | 區分職責、行為、侷限 |
| 2.1 | 關係的時機：需求定義，或從行為發現 |
| 2.2 | 關係在行為之外仍存在？ |
| 2.3 | IS-A 或 HAS-A |
| 2.3.1 | 部分能獨立存在於整體之外？ |
| 2.3.2 | 擁有者有控制權？ |
| 2.4 | 基數與導覽方向 |
| 2.5 | 升級成關聯類別？ |

**略過的段落**（不是本系統的需求）

- 第 1–3 行：專案背景（敘事）
  - 提示：之後預計再增加簡訊與即時通訊兩種通知方式（第 3 行）

---

## 一、需求大綱

### S1

> 「員工可以預約會議室，每筆預約記錄預約者、會議室、開始時間、結束時間與出席人數。」

**① 標註原文**

〔員工〕類別P1 可以⟨〔預約〕行為P4〔會議室〕類別P2⟩依賴L3，每筆〔預約〕類別P3 記錄⟨預約者⟩關聯L1、⟨會議室⟩關聯L2、〔開始時間〕屬性P5、〔結束時間〕屬性P5 與〔出席人數〕屬性P6。

**② 點的萃取**

| ID | 路徑 | 結果 |
|---|---|---|
| P1 | 1.2 是（(b) 當「預約」的主詞） → 1.3 是（每一位員工） → 開新類別 | 類別 `Employee` |
| P2 | 1.2 是（(a) 實際存在、可以被預約的房間） → 1.3 是（每一間會議室） → 開新類別 | 類別 `Room`（詞彙表「會議室 (Room)」） |
| P3 | 1.2 是（(b) 每筆預約各自記錄開始時間、結束時間與出席人數） → 1.3 是（每一筆預約） → 開新類別 | 類別 `Booking` |
| P4 | 1.5 行為 | `Employee.reserve(room: Room, startTime: date, endTime: date, attendees: int): Booking` |
| P5 | 1.2 否 → 1.4 開新屬性 | `Booking.startTime: date`、`Booking.endTime: date` |
| P6 | 1.2 否 → 1.4 開新屬性 | `Booking.attendees: int` |

**③ 線的萃取**

| ID | 兩端 | 關係 | 路徑 | 基數 |
|---|---|---|---|---|
| L1 | Booking — Employee（預約者） | 關聯 | 2.1 需求定義 → 2.3 HAS-A → 2.3.1 是（原文沒說員工離開預約就不存在） → 2.3.2 否（原文沒說操作員工要經過預約） → 2.4（每筆預約 1 位預約者；預約要知道預約者，員工要知道自己的預約的依據尚未出現） → 2.5 否 | Booking * → Employee（預約者）1 |
| L2 | Booking — Room | 關聯 | 2.1 需求定義 → 2.3 HAS-A → 2.3.1 是（原文沒說會議室離開預約就不存在） → 2.3.2 否（原文沒說操作會議室要經過預約） → 2.4（每筆預約 1 間會議室；會議室要知道預約的依據尚未出現） → 2.5 否 | Booking * → Room 1 |
| L3 | Employee — Room | 依賴 | 2.1 從行為（預約） → 2.2 否 | — |

**④ 本句增量圖**

```mermaid
classDiagram
  class Employee {
    +reserve(room: Room, startTime: date, endTime: date, attendees: int) Booking
  }
  class Room
  class Booking {
    startTime: date
    endTime: date
    attendees: int
  }
  Booking "*" --> "1" Employee : 預約者 [S1-L1]
  Booking "*" --> "1" Room : [S1-L2]
  Employee ..> Room : 預約 [S1-L3]
  style Employee fill:#ffe08a,stroke:#b38600,color:#000
  style Room fill:#ffe08a,stroke:#b38600,color:#000
  style Booking fill:#ffe08a,stroke:#b38600,color:#000
```

---

## 二、詞彙表

### S2

> 「會議室 (Room)：公司內可供預約的空間，每間會議室有名稱、所在樓層與等級 (Tier)。」

**① 標註原文**

會議室：〔公司〕✗內可供預約的空間，每間會議室有〔名稱〕屬性P1、〔所在樓層〕屬性P3 與〔等級〕屬性P2。

**② 點的萃取**

| ID | 路徑 | 結果 |
|---|---|---|
| P1 | 1.2 否 → 1.4 開新屬性 | `Room.name: string` |
| P2 | 1.2 否 → 1.4 開新屬性 | `Room.tier: RoomTier`；`RoomTier` 宣告為列舉，值記在會議室等級表 |
| ✗ | 1.1 否（只說明會議室在哪裡，缺了它仍能實現預約） → 捨棄 | 捨棄「公司」 |
| P3 | 1.2 否 → 1.4 開新屬性 | 〔重跑 1：所在樓層沒有抽出〕`Room.floor: int` |

**③ 線的萃取**：無。

**④ 本句增量圖**

```mermaid
classDiagram
  class Room {
    name: string
    tier: RoomTier
  }
  class RoomTier
  <<enumeration>> RoomTier
```

重跑 1：

```mermaid
classDiagram
  class Room {
    floor: int
  }
```

### S3

> 「週期預約 (Recurring Booking)：從開始時間起，每週在同一時段重複的預約，另外記錄要重複幾週。」

**① 標註原文**

〔週期預約〕類別P1：從開始時間起，〔每週在同一時段重複〕侷限P3 的⟨預約⟩繼承L1，另外記錄〔要重複幾週〕屬性P2。

**② 點的萃取**

| ID | 路徑 | 結果 |
|---|---|---|
| P1 | 1.2 是（(b) 每筆週期預約各自記錄要重複幾週） → 1.3 是（每一筆週期預約） → 開新類別 | 類別 `RecurringBooking`（詞彙表「週期預約 (Recurring Booking)」） |
| P2 | 1.2 否 → 1.4 開新屬性 | `RecurringBooking.repeatWeeks: int` |
| P3 | 1.5 侷限 | `RecurringBooking` 從開始時間起每週同一時段重複，共 `repeatWeeks` 週 |

**③ 線的萃取**

| ID | 兩端 | 關係 | 路徑 | 基數 |
|---|---|---|---|---|
| L1 | RecurringBooking — Booking | 繼承 | 2.1 需求定義 → 2.3 IS-A | — |

**④ 本句增量圖**

```mermaid
classDiagram
  class RecurringBooking {
    repeatWeeks: int
  }
  class Booking
  Booking <|-- RecurringBooking : [S3-L1]
  style RecurringBooking fill:#ffe08a,stroke:#b38600,color:#000
```

### S4

> 「議程項目 (Agenda Item)：預約附上的會議議程，每筆預約可以有多個議程項目，各自記錄主題與預計分鐘數；預約取消時，它的議程項目一併刪除。」

**① 標註原文**

〔議程項目〕類別P1：…⟨每筆預約可以有多個議程項目⟩複合L1，各自記錄〔主題〕屬性P2 與〔預計分鐘數〕屬性P3；預約〔取消〕行為P4 時，它的議程項目一併刪除。

**② 點的萃取**

| ID | 路徑 | 結果 |
|---|---|---|
| P1 | 1.2 是（(b) 每個議程項目各自記錄主題與預計分鐘數） → 1.3 是（每筆預約可以有多個） → 開新類別 | 類別 `AgendaItem`（詞彙表「議程項目 (Agenda Item)」） |
| P2 | 1.2 否 → 1.4 開新屬性 | `AgendaItem.topic: string` |
| P3 | 1.2 否 → 1.4 開新屬性 | `AgendaItem.minutes: int` |
| P4 | 1.5 行為 | `Booking.cancel()`：取消時它的議程項目一併刪除 |

**③ 線的萃取**

| ID | 兩端 | 關係 | 路徑 | 基數 |
|---|---|---|---|---|
| L1 | Booking — AgendaItem | 複合 | 2.1 需求定義 → 2.3 HAS-A → 2.3.1 否（預約取消時，它的議程項目一併刪除） → 2.4（每個議程項目屬於 1 筆預約；原文沒有議程項目要找到所屬預約的地方） → 2.5 否 | Booking 1 → AgendaItem * |

**④ 本句增量圖**

```mermaid
classDiagram
  class AgendaItem {
    topic: string
    minutes: int
  }
  class Booking {
    +cancel()
  }
  Booking "1" *--> "*" AgendaItem : [S4-L1]
  style AgendaItem fill:#ffe08a,stroke:#b38600,color:#000
```

---

## 三、會議室等級

### S5–S6（一般、大型）

> S5「一般 (Standard)：容納 8 人，沒有視訊設備。」
> S6「大型 (Large)：容納 30 人，配有視訊設備。」

這兩句結構相同，合併記錄。

**① 標註原文**

- S5：〔一般〕屬性值P1：〔容納 8 人〕屬性值P2，〔沒有視訊設備〕屬性值P3。
- S6：〔大型〕屬性值P1：容納 30 人，配有視訊設備。

**② 點的萃取**

| ID | 路徑 | 結果 |
|---|---|---|
| S5-P1 | 1.2 否 → 1.4 屬性值 | 會議室等級表 +1 列 STANDARD |
| S5-P2 | 1.2 否 → 1.4 屬性值 | 會議室等級表 STANDARD 的容納人數 |
| S5-P3 | 1.2 否 → 1.4 屬性值 | 會議室等級表 STANDARD 的視訊設備 |
| S6-P1 | 1.2 否 → 1.4 屬性值 | 會議室等級表 +1 列 LARGE（容納人數、視訊設備） |

**③ 線的萃取**：無。

**④ 本句增量圖**：無。

### S7

> 「董事會議室 (Boardroom)：公司唯一的董事會議室，等級為大型。」

**① 標註原文**

〔董事會議室〕物件P1：公司唯一的董事會議室，等級為大型。

**② 點的萃取**

| ID | 路徑 | 結果 |
|---|---|---|
| P1 | 1.2 是（(a) 公司內實際存在的那一間會議室） → 1.3 否，存在且唯一（公司唯一的董事會議室） → 開新物件 → 歸入 `Room` | 物件 `boardroom`（`Room` 的實例，`tier` 為 LARGE） |

**③ 線的萃取**：無。

**④ 本句增量圖**：無。

---

## 四、預約規則

### S8

> 「出席人數不得超過該會議室等級的容納人數；同一間會議室的預約時段重疊時，系統拒絕這筆預約。」

**① 標註原文**

〔出席人數不得超過該會議室等級的容納人數〕侷限P1；⟨同一間會議室的預約⟩關聯L1〔時段重疊時，系統拒絕這筆預約〕侷限P2。

**② 點的萃取**

| ID | 路徑 | 結果 |
|---|---|---|
| P1 | 1.5 侷限 | `Employee.reserve` 的限制：出席人數不得超過會議室等級表的容納人數 |
| 待確認 | P1 | Q1（預設），見待確認清單 |
| P2 | 1.5 侷限 | `Employee.reserve` 的限制：與同一間會議室既有預約的時段重疊時拒絕 |

**③ 線的萃取**

| ID | 兩端 | 關係 | 路徑 | 基數 |
|---|---|---|---|---|
| L1 | Booking — Room | 關聯 | 2.4（補充 S1-L2；判斷重疊時，會議室要找出它的既有預約） | Booking * — Room 1 |

**④ 本句增量圖**

```mermaid
classDiagram
  class Booking
  class Room
  Booking "*" -- "1" Room : [S1-L2、S8-L1]
```

### S9

> 「預約成立後，系統透過外部行事曆服務 (Calendar Service) 通知預約者。」

**① 標註原文**

〔預約成立後〕侷限P4，系統⟨透過〔外部行事曆服務〕類別P1〔通知預約者〕行為P2 行為P3⟩依賴L1。

**② 點的萃取**

| ID | 路徑 | 結果 |
|---|---|---|
| P1 | 1.2 是（(a) 本系統呼叫、不是本系統開發的外部軟體），屬於外部邊界 → 開一個邊界類別 | 邊界類別 `CalendarService`（原文「Calendar Service」） |
| P2 | 1.5 行為 | `Booking.notifyBooker()` |
| P3 | 1.5 行為（Booking.notifyBooker 的互動） | `CalendarService.notify(employee: Employee, booking: Booking)` |
| P4 | 1.5 侷限 | `Booking.notifyBooker` 的限制：預約成立後才執行 |

**③ 線的萃取**

| ID | 兩端 | 關係 | 路徑 | 基數 |
|---|---|---|---|---|
| L1 | Booking — CalendarService | 依賴 | 2.1 從行為（通知） → 2.2 否 | — |

**④ 本句增量圖**

```mermaid
classDiagram
  class CalendarService {
    +notify(employee: Employee, booking: Booking)
  }
  class Booking {
    +notifyBooker()
  }
  Booking ..> CalendarService : 通知 [S9-L1]
  style CalendarService fill:#ffe08a,stroke:#b38600,color:#000
```

### S10

> 「之後新增通知方式時，不修改預約模組。」

無新增（「通知預約者」在 S9 抽出；其餘只有品質要求）。

---

## 五、設計需求

S10 是開閉原則（OCP）的要求，屬於 OOD 的範圍。OOA 只把品質要求記成侷限。

| 句 | 原文摘要 | 侷限 |
|---|---|---|
| S10 | 之後新增通知方式，不修改預約模組 | 通知預約者的方式會增減 |

---

## 知識表

### 會議室等級表（`Room.tier` 的可能值）

同一種等級的每間會議室，容納人數與視訊設備都相同。

| 名稱 | 容納人數 | 視訊設備 | 出處 |
|---|---|---|---|
| 一般 (Standard) | 8 | 無 | S5-P1–P3 |
| 大型 (Large) | 30 | 有 | S6-P1 |

---

## 追溯索引

每個元素第一次被抽出的句子。

| 元素 | 出處 |
|---|---|
| `Employee`、`Room`、`Booking`、`Employee.reserve()`、`Booking.startTime`、`Booking.endTime`、`Booking.attendees`、Booking — Employee 關聯、Booking — Room 關聯、Employee — Room 依賴 | S1（補充：S8） |
| `Room.name`、`Room.tier`、`RoomTier` | S2 |
| `Room.floor` | S2（重跑 1） |
| `RecurringBooking`、`RecurringBooking.repeatWeeks`、RecurringBooking — Booking 繼承 | S3 |
| `AgendaItem`、`AgendaItem.topic`、`AgendaItem.minutes`、`Booking.cancel()`、Booking — AgendaItem 複合 | S4 |
| 物件 `boardroom` | S7 |
| `CalendarService`、`Booking.notifyBooker()`、`CalendarService.notify()`、Booking — CalendarService 依賴 | S9 |

## 待確認清單

| # | 出處 | 狀態 | 問題 | 預設 | 另一個答案會改什麼 | 回到哪一步 |
|---|---|---|---|---|---|---|
| Q1 | S8-P1 | 預設 | 員工填寫的出席人數超過容納人數時，系統怎麼做？ | 不接受這筆預約，其餘維持原狀 | `Employee.reserve` 的侷限多一則提示，例如建議改訂大型會議室 | OOA |
