# Gemma 3 本機推論比較：16 GB 顯卡上的模型大小與量化取捨

深度學習期末專題（資訊四甲）。在同一張 RTX 5070 Ti 16 GB 上，用 llama.cpp 比較三個 Gemma 3 配置的繁體中文答題表現、速度與顯存。

| 配置 | 參數量 | 權重檔 | 平均位元 |
|---|---|---|---|
| 27B IQ3_M | 27.0 B | 12.55 GB | 3.71 BPW |
| 12B Q8_0 | 11.8 B | 12.51 GB | 8.50 BPW |
| 12B Q4_K_M | 11.8 B | 7.3 GB | 4.96 BPW |

主比較是兩個大小幾乎相同（約 12.5 GB）的檔案：參數多、壓縮重的 27B，以及參數少、精度高的 12B Q8。12B Q4 用來單獨觀察量化的影響。

## 結果（v3，核心分數滿分 230）

| 配置 | 數學 /100 | 閱讀 /80 | JSON /50 | 合計 |
|---|---|---|---|---|
| 27B IQ3_M | 100 | 76 | 50 | **226** |
| 12B Q8_0 | 98 | 73 | 47 | 218 |
| 12B Q4_K_M | 94 | 71 | 50 | 215 |

- 27B 對 Q8：+3.5 個百分點，95% CI [+0.4, +7.3]，精確 McNemar p = 0.039，Holm 校正後 0.077，**未達事前判準**。
- 27B 對 Q4：Holm p = 0.022，達門檻。Q8 對 Q4：p = 0.51。
- 速度（llama-bench tg128）：27B 52.8、Q8 58.6、Q4 88.8 tokens/s。
- 程序專用顯存峰值：27B 12,586、Q8 12,490、Q4 7,522 MiB。

完整說明見 [docs/期末報告完整草稿.md](docs/期末報告完整草稿.md) 與 [docs/上台準備手冊.md](docs/上台準備手冊.md)。

## 資料夾

| 路徑 | 內容 |
|---|---|
| `期末繳交/` | 期末簡報（pptx）、書面報告（docx）、展示影片 |
| `experiment/v2/` | v2／v3 題庫（230 題）、評分、執行、統計分析與稽核程式 |
| `experiment/results/` | 每次實驗的原始作答 CSV、伺服器日誌、bench 與顯存紀錄、報告 |
| `experiment/demo_video/` | 上台展示影片的即時展示頁與錄影程式 |
| `experiment/*.py` | v1 執行器（`run_suite.py`）、模型完整性檢查等 |
| `docs/` | 報告草稿、結論、審查紀錄、參數說明、上台準備手冊 |
| 根目錄 `.cmd` / `.ps1` | 下載模型、啟動／停止伺服器、一鍵執行測試 |

## 重現

1. 下載 llama.cpp b12560 Windows CUDA 版，解壓到 `llama.cpp/`。
2. 執行 `Download-Models.cmd` 下載三個 GGUF（bartowski，約 31 GB）到 `huggingface/`。
3. 執行 `Run-V2-Tests.cmd`，或 `python -X utf8 experiment/v2/run_v2.py --version v3`。
4. 結果會寫入新的 `experiment/results/<版本>-<時間>/`，並產生 `報告_<版本>.md`。

模型權重與 llama.cpp 執行檔不在 repo 內。路徑預設為 `F:\LocalLLM`，換位置時請調整腳本。
