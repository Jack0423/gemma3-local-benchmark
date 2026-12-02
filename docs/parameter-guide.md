# 模型、啟動與評測參數詳解

整理日期：2026-11-20（台灣時間）。依本機 llama.cpp build 12560 的 `--help`、啟動腳本、評測程式與主輪日誌整理。

## 1. 「參數」的兩種意思

- **模型參數**：訓練後的權重數值，例如 12B 表示約 120 億個參數，27B 約 270 億個。
- **執行設定**：啟動或發送請求時設定的選項，例如上下文容量、輸出上限及溫度。

改 `temperature` 或上下文容量，不會把 12B 模型變成 27B，也不會重新訓練權重。

## 2. 如何讀模型名稱

以 `Gemma 3 12B Instruct Q4_K_M.gguf` 為例：

| 部分 | 意思 |
|---|---|
| Gemma 3 | 模型家族及世代 |
| 12B | 約 120 億個模型參數 |
| Instruct／it | 經過指令微調，適合問答與聊天 |
| Q4_K_M | 權重量化配置 |
| GGUF | 模型權重與相關資訊的儲存格式 |

量化以較少位元儲存權重，通常可以縮小檔案與記憶體需求，品質及速度則需要實測。

| 本次配置 | 說明 | 檔案大小 |
|---|---|---:|
| 12B Q4_K_M | 以 4-bit 等級的 K 系列量化為主，採混合精度配置 | 7.301 GB |
| 12B Q8_0 | 以 8-bit 權重量化為主 | 12.510 GB |
| 27B IQ3_M | I-quant 系列的約 3-bit 等級低位元配置 | 12.547 GB |

名稱中的位元數不是檔案內所有資料一律使用的精度。縮放係數、部分較高精度張量和中繼資訊都會影響實際大小。

權重檔大小的粗略關係是：`參數數量 × 平均儲存位元數 ÷ 8`，但完整大小應以實際檔案為準。不同模型、量化方法與運算核心，速度也可能不同，不能僅用位元數推斷速度排名。

來源：[12B 發布說明](https://huggingface.co/bartowski/google_gemma-3-12b-it-GGUF)、[27B 發布說明](https://huggingface.co/bartowski/google_gemma-3-27b-it-GGUF)。

## 3. 本次共同啟動設定

以下是參數清單；實際指令另包含 `-m` 權重完整路徑與 `--alias`：

```text
--no-mmproj -ngl all -c 2048 -np 1 --fit off
-fa on -b 512 -ub 128 --seed 42 --no-cache-prompt
--host 127.0.0.1 --port 8080 -lv 4
```

### 3.1 載入模型與 GPU

| 參數 | 意思 | 本次用途 |
|---|---|---|
| `-m 路徑` | 指定 GGUF 權重 | 直接載入 F 槽的指定檔案 |
| `--alias 名稱` | API 的模型別名 | 在 CSV 中辨識 `12b-q4` 等配置 |
| `-ngl all` | 要求將所有可卸載模型層放入 GPU | 比較 GPU 推論配置 |
| `--no-mmproj` | 停用視覺投影配套 | 這次只評測文字 |

主輪日誌確認 12B 兩組為 49/49 層、27B 為 63/63 層載入 GPU。這是 GPU 層卸載資訊；CPU 端仍可能保留資料或緩衝區，Windows 驅動也仍管理記憶體。

### 3.2 `-c 2048`：上下文容量

Token 是模型切分文字的單位，可能是字、詞的一部分、符號等。2048 tokens 不等於 2048 個中文字。

本次只有一個 slot，上下文容量為 2048。輸入、聊天樣板、對話歷史及已生成輸出共同使用這個容量。

長上下文通常增加 KV cache 等記憶體需求。本次題目很短，三組統一使用 2048。Gemma 3 同時有滑動視窗等機制，實際配置仍以日誌為準，不必假設所有記憶體都隨上下文完全線性成長。

### 3.3 KV cache 與顯存需求

KV cache 保存先前 token 的部分注意力運算資料，供後續生成使用。它與硬碟上的模型權重是不同項目。

```text
整卡顯存用量大致包括：
模型資料＋KV cache＋運算緩衝區＋CUDA／驅動需求＋桌面及其他程式
```

因此 12.5 GB 權重不代表載入後整張卡只用 12.5 GB。

`-ctk`、`-ctv` 分別控制 K、V cache 的資料型態。本次沒有另外指定，使用該版本的預設 `f16`。權重量化設定與 KV cache 精度需分別記錄。

### 3.4 Slot 與批次

| 設定 | 意思 | 本次選擇 |
|---|---|---|
| `-np 1` | 伺服器推論 slot 數 | 一次處理一題 |
| `-b 512` | 輸入處理的邏輯批次上限，單位 token | 固定為 512 |
| `-ub 128` | 實際運算小批次上限，單位 token | 固定為 128 |

若一次有 512 個輸入 token 要處理，可拆成最多 128 token 的小批次，約四批。這裡是推論 token 的批次規模。

Slot 數與 CPU 執行緒數是不同設定。本次啟動日誌顯示使用 8 個 CPU 執行緒。

### 3.5 運算與自動適配

| 設定 | 意思 | 為什麼固定 |
|---|---|---|
| `-fa on` | 啟用 Flash Attention | 固定注意力運算設定 |
| `--fit off` | 停用根據裝置記憶體自動調整未指定參數的功能 | 減少各組執行設定被自動改動的可能 |

`--fit off` 不會停用 Windows／WDDM 的 GPU 記憶體管理。因此仍保留程序專用、共用及整卡顯存採樣。

### 3.6 可重現性、快取與伺服器管理

| 設定 | 意思 |
|---|---|
| `--seed 42` | 固定亂數種子；42 是選定的整數 |
| `--no-cache-prompt` | 停用請求間提示快取的重用 |
| `--host 127.0.0.1` | 監聽本機位址 |
| `--port 8080` | 使用 8080 通訊埠 |
| `-lv 4` | trace 等級日誌，記錄較詳細資訊 |

關閉 prompt cache 重用，目的是避免前一題共同前綴已計算過，使後一題提示處理時間縮短。當次生成仍使用必要的 KV cache，伺服器也仍可建立其內部快取管理結構；不能把這項設定解讀為所有 cache buffer 都不配置。

固定 seed 有助於保存執行條件。版本、硬體、運算核心及其他設定也應一併記錄，不能只靠 seed 宣稱任何環境都會逐字相同。

## 4. 每題 API 請求設定

`evaluate.py` 的 `generate()` 使用以下設定：

```python
payload = {
    'model': model,
    'messages': [{'role': 'user', 'content': prompt}],
    'stream': True,
    'stream_options': {'include_usage': True},
    'temperature': 0,
    'max_tokens': 128,
    'cache_prompt': False,
}
```

| 設定 | 意思 | 本次目的 |
|---|---|---|
| `model` | 伺服器提供的模型 ID | 指定目前配置 |
| `messages` | 傳給模型的訊息 | 每題只有一則 user 問題，各題獨立 |
| `temperature=0` | 貪婪選擇分數最高的候選 token | 降低抽樣隨機性 |
| `max_tokens=128` | 這次回答最多生成 128 tokens | 原有題庫要求短答 |
| `stream=True` | 回答分段傳回 | 測量第一段可見文字的延遲 |
| `include_usage=True` | 要求回傳 token 使用量 | 保存輸出 token 數 |
| `cache_prompt=False` | 此請求不重用前次提示計算 | 降低跨題提示快取的影響 |

`-c 2048` 是整個上下文容量，`max_tokens=128` 是回答生成上限，兩者都要滿足。

短答設計限制了可見推理過程，也限制了生成預算。它衡量的是這個直接作答條件下的表現，不能據此說模型內部「完全沒有推理」。

瀏覽器手動聊天有自己的請求設定；評測 Python 裡的溫度與輸出上限，不代表每次手動聊天也必然使用相同數值。

## 5. 題庫格式

每行是一筆獨立 JSON，例如：

```json
{"id":"M01","task":"math","prompt":"17 × 24 等於多少？只輸出數字。","answer":"408"}
```

| 欄位 | 意思 |
|---|---|
| `id` | 唯一題號 |
| `task` | `math`、`choice`、`json` |
| `prompt` | 問題及輸出要求 |
| `answer` | 標準答案 |

現有 `formal.jsonl` 有 150 題：數學、閱讀選擇、JSON 各 50 題。閱讀為 25 篇短文各兩問，JSON 為 10 類模板各五筆；相依性是後續統計與泛化解讀的重要限制。

## 6. 作答 CSV 欄位

| 欄位 | 解讀 |
|---|---|
| `model` | 模型配置名稱 |
| `id` | 題號 |
| `task` | 任務類型 |
| `expected` | 以 JSON 序列化保存的標準答案 |
| `output` | 原始作答，含換行與 Markdown |
| `correct` | 現有嚴格評分，1 通過、0 未通過 |
| `json_valid` | JSON 能否完整解析；非 JSON 題留空 |
| `finish_reason` | 停止原因；`length` 表示達到生成上限，`stop` 通常是正常停止條件 |
| `ttft_ms` | 請求開始至第一段可見文字的時間，毫秒 |
| `total_ms` | 請求開始至串流完成的時間，毫秒 |
| `generation_tps` | 伺服器提供的生成速度，token/s |
| `output_tokens` | API 回報的 completion token 數 |

`ttft_ms` 量的是第一段可見文字，不是另外探測的內部第一個計算 token。`generation_tps` 是伺服器內部統計，`total_ms` 還包含請求、傳輸及處理等時間；兩者不宜混用。

例如 TTFT 100 ms 代表約 0.1 秒開始收到文字，總延遲 500 ms 代表約 0.5 秒完成請求。

本次輸出中位數只有 4–5 個 token。這些延遲可描述短答使用體驗，但 token/s 容易受短序列、排程和暖機等影響，不宜作為主要吞吐量結論。

## 7. 顯存與採樣欄位

| 指標 | 解讀 |
|---|---|
| `baseline_gpu_mib` | 載入前基線採樣的整卡顯存中位數 |
| `peak_gpu_mib` | 啟動及測試期間的整卡最高採樣值 |
| `inference_peak_gpu_mib` | 試跑／正式候選題庫階段的整卡最高採樣值 |
| `peak_minus_baseline_mib` | 最高採樣值減基線中位數；背景變動時不能視為純模型配置量 |
| `server_peak_dedicated_mib` | Windows 計數器中，伺服器程序的專用 GPU 記憶體最高採樣值 |
| `server_peak_shared_mib` | Windows 計數器中，伺服器程序的共用 GPU 記憶體最高採樣值 |
| `offloaded_layers` | 日誌記錄載入 GPU 的模型層數 |

每張 `gpu-memory.csv` 還保存 UTC 時間、階段、整卡用量、利用率、程序 PID 與程序記憶體欄位。

名義採樣間隔為 200 ms，短峰值可能漏掉。不同工具的統計口徑不同，專用／共用使用量也不能單獨證明每一瞬間的實體頁面駐留位置。

單位：1 GB＝10^9 bytes；1 GiB＝2^30 bytes；1 MiB＝2^20 bytes。模型下載頁與顯存工具可能使用不同單位。

## 8. 想修改時到哪裡

| 修改目標 | 檔案 |
|---|---|
| 日常聊天的啟動選項 | `F:\LocalLLM\Start-Model.ps1` |
| 自動三組實驗的共同啟動選項 | `F:\LocalLLM\experiment\run_suite.py` 的 `SETTINGS` |
| 每題生成選項 | `F:\LocalLLM\experiment\evaluate.py` 的 `generate()` |
| 原有題目與答案 | `F:\LocalLLM\experiment\formal.jsonl` |
| 原有題庫產生方式 | `F:\LocalLLM\experiment\build_formal.py` |

聊天啟動和自動實驗使用不同的設定位置。修改其中一份不會自動改另一份。

新版題庫與評分規則應另存、固定雜湊與版本，再讓三組一起測；保留現有資料以追蹤設計變更。

## 9. 參考資料

- 本機 `F:\LocalLLM\llama.cpp\llama-server.exe --help`（build 12560）：本次旗標行為的直接依據。
- `environment.json`、各組 `command.json` 與 `server.log`：實際執行證據。
- [llama.cpp server 文件](https://github.com/ggml-org/llama.cpp/tree/master/tools/server)：API 與提示快取說明；線上版本可能不同於本次固定版本。
