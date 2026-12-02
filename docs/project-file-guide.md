# 檔案位置、結果與程式碼導覽

整理日期：2026-11-20（台灣時間）

## 1. 專題在做什麼

本次使用 Windows 桌機的 RTX 5070 Ti，在 llama.cpp 上比較 Gemma 3 的三種文字推論配置：

| 配置 | 權重檔大小（十進位 GB） | 比較目的 |
|---|---:|---|
| Gemma 3 27B Instruct IQ3_M | 12.547 | 與 12B Q8_0 比較接近權重儲存預算下的配置取捨 |
| Gemma 3 12B Instruct Q8_0 | 12.510 | 主比較的另一組；也是 12B 的較高精度對照 |
| Gemma 3 12B Instruct Q4_K_M | 7.301 | 與同尺寸 Q8 比較量化配置的影響 |

模型權重均來自 bartowski 發布的 GGUF。程式負責載入、提問、評分和測量，這次工作不包含模型訓練或微調。

## 2. 檔案在哪裡

把 `F:\LocalLLM` 貼到 Windows 檔案總管網址列。

```text
F:\LocalLLM\
├─ llama.cpp\              推論引擎與執行檔
├─ huggingface\hub\        三組文字權重與保留的首次視覺配套
├─ experiment\             Python 程式、題庫、結果與驗證紀錄
│  ├─ results\
│  │  ├─ 20261120-201416\   初次檢查；中間有等待下載
│  │  └─ 20261120-205032\   下載完成後連續執行的主比較
│  └─ diagnostics\         額外診斷與下載驗證來源
├─ docs\                   本次新增的 Markdown 說明
├─ logs\                   下載與日常聊天的伺服器日誌
├─ archives\               原下載的 llama.cpp 壓縮包
├─ 使用說明.txt
├─ 最新結果.txt
├─ Start-12B-Q4.cmd
├─ Start-12B-Q8.cmd
├─ Start-27B-IQ3.cmd
├─ Stop-Server.cmd
├─ Download-Models.cmd
└─ Run-All-Tests.cmd
```

完整權重位置在以下兩個快取目錄的 `snapshots\版本\` 內：

```text
F:\LocalLLM\huggingface\hub\models--bartowski--google_gemma-3-12b-it-GGUF
F:\LocalLLM\huggingface\hub\models--bartowski--google_gemma-3-27b-it-GGUF
```

模型 `.gguf` 是二進位權重檔。主要 Python 程式在 `experiment`；llama.cpp 的執行檔在 `llama.cpp`。

本次搬移對象是推論程式與模型；電腦原先安裝的 Python、CUDA Toolkit 仍在原安裝位置。

## 3. 如何使用

| 想做什麼 | 操作 |
|---|---|
| 啟動 12B Q4 | 雙擊 `F:\LocalLLM\Start-12B-Q4.cmd` |
| 啟動 12B Q8 | 雙擊 `F:\LocalLLM\Start-12B-Q8.cmd` |
| 啟動 27B IQ3 | 雙擊 `F:\LocalLLM\Start-27B-IQ3.cmd` |
| 停止伺服器 | 雙擊 `F:\LocalLLM\Stop-Server.cmd` |
| 用原本題庫與設定重新評測三組 | 雙擊 `F:\LocalLLM\Run-All-Tests.cmd` |

看到伺服器顯示 `listening` 後，開啟 [本機聊天頁面](http://127.0.0.1:8080)。

模型切換工具會停止同一程式路徑的舊伺服器，再啟動指定模型。一次只開一組；測試期間不要另外聊天或切換模型。新的實驗結果會寫到新的日期時間資料夾。

`Run-All-Tests.cmd` 目前會重跑原有設計。它尚未實作本次檢討提出的新版題庫、分層 JSON 評分或獨立 llama-bench 測速。

## 4. 如何查看結果

主要資料夾：`F:\LocalLLM\experiment\results\20261120-205032`。

| 檔案 | 內容 |
|---|---|
| `實驗結果說明.txt` | 設定、各項指標、限制與兩輪核對 |
| `comparison.csv` | 三組試跑及正式候選題庫的彙總；可用 Excel 開啟 |
| `summary.json` | 程式用的完整彙總 |
| `environment.json` | 版本、共同參數、GPU 與題庫 SHA256 |
| `disagreements.csv` | 同題有模型答對、有模型答錯的資料 |
| `差異案例.txt` | 部分差異案例的人類可讀版本 |
| `repeat-check.csv` | 首輪與主輪的分數、原始回答一致性與速度比較 |
| `各模型\pilot.csv` | 原始 10 題試跑作答 |
| `各模型\formal.csv` | 每組 150 題的標準答案、原始回答、分數與耗時 |
| `各模型\gpu-memory.csv` | 整卡顯存與程序專用／共用 GPU 記憶體採樣 |
| `各模型\server.log` | 模型載入、GPU 層、緩衝區與執行日誌 |

各模型資料夾名稱為 `12b-q4`、`12b-q8`、`27b-iq3`。

若只想看幾題實際表現，先用 Excel 開啟某組的 `formal.csv`，對照 `id`、`expected`、`output`、`correct`。`output` 保留模型原始輸出，包含換行或 Markdown。

## 5. 已取得的主輪分數

每項任務各 50 題，這是既有評分器的嚴格分數。

| 配置 | 數學 | 閱讀選擇 | JSON | 總分 |
|---|---:|---:|---:|---:|
| 12B Q4 | 17/50 | 48/50 | 0/50 | 65/150 |
| 12B Q8 | 20/50 | 49/50 | 0/50 | 69/150 |
| 27B IQ3 | 23/50 | 50/50 | 0/50 | 73/150 |

三組的 50 題 JSON 都包了 Markdown 外框。只去除外框後，三組分別有 45、44、44 題與標準物件吻合；Q8 和 27B 各有一題輸出陣列。這些是後續格式診斷，未取代主分數。

目前適合陳述：**在這份自編題庫與直接作答條件下，27B IQ3 的觀察分數最高；主比較尚未取得充分證據證明其優越性。** 題庫鑑別力、相依題目和效能控制仍需改善，見 [實驗檢討](experiment-review.md)。

## 6. 程式碼在哪裡、做什麼

位置：`F:\LocalLLM\experiment`。

| 程式 | 負責的工作 |
|---|---|
| `evaluate.py` | 讀 JSONL、暖機、逐題呼叫本機 API、嚴格評分與輸出 CSV |
| `run_suite.py` | 逐一載入三組、執行題庫、採樣 GPU 記憶體、彙總結果 |
| `build_formal.py` | 固定產生原有 150 題合成題庫 |
| `report_results.py` | 彙整分數、格式診斷與差異案例 |
| `compare_runs.py` | 核對這兩個特定日期時間資料夾的作答與效能差異 |
| `verify_models.py` | 與發布者的 SHA256 核對權重完整性 |

`compare_runs.py` 目前指定了這次兩輪的資料夾名稱；比較未來的新輪次時需要更新來源路徑。

`pilot.jsonl` 是 10 題試跑，`formal.jsonl` 是原有 150 題。每行是一筆 JSON，包含 `id`、`task`、`prompt`、`answer`。

評測的核心流程簡化如下：

```python
questions = load_questions(question_file)
model = model_id()

for question in questions:
    result = generate(question['prompt'], model)
    correct, json_valid = grade(
        question['task'], result['output'], question['answer']
    )
    # 將原始回答、分數、結束原因與耗時寫入 CSV。
```

實際 GPU 推論交由 `llama-server.exe`；Python 經由 `http://127.0.0.1:8080/v1/chat/completions` 發送問題並接收串流回答。

## 7. 保存與重現的範圍

兩輪共 960 筆已計分作答。每輪為 3 組 ×（10 題試跑＋150 題候選正式題庫）。兩輪的 450 筆候選正式作答逐字一致，但仍只有同一套 150 題，不能當成 300 道獨立品質樣本。

權重大小接近不代表實際峰值顯存相同；同樣地，全層 GPU offload 也不保證每一瞬間都沒有 WDDM 記憶體移轉。效能數字需要結合採樣日誌與測試條件解讀。
