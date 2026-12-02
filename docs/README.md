# Gemma 3 期末專題筆記索引

整理日期：2026-11-20（台灣時間）

這份筆記記錄本次 RTX 5070 Ti 16 GB 上的 Gemma 3 推論實驗。原始結果保留為探索性初測，尚不足以證明 27B IQ3_M 普遍優於 12B Q8_0。

## 閱讀順序

1. [檔案位置、結果與程式碼導覽](project-file-guide.md)：檔案在哪裡、如何看結果、程式負責什麼。
2. [模型、啟動與評測參數詳解](parameter-guide.md)：逐一解釋模型名稱、指令、API 設定與結果欄位。
3. [對 Claude 評論的核對與實驗改進方案](experiment-review.md)：哪些批評成立、哪些敘述需要保留，以及下一版應如何設計。
4. [第二次原始資料審查](second-data-review.md)：重新核對 960 筆作答、150 題答案、11 題分歧，以及按任務拆開的速度與顯存紀錄。

## 已有結果

- [原有實驗報告](Gemma3-results.txt)
- [主比較表](Gemma3-comparison.csv)
- [差異案例](Gemma3-examples.txt)
- [原有工具與兩輪原始結果包](Gemma3-experiment-results.zip)：這是先前產生的封存包，不含本次新增筆記，也不含模型權重。
- [本次核對的配對檢定與格式統計](experiment-review-audit.json)
- [第二次審查資料](second-review-audit.json)、[分歧題 CSV](second-review-disagreements.csv)、[審查程式](second_review.py)

主比較原始資料：`F:\LocalLLM\experiment\results\20261120-205032`。

本次新增文件也另存至 `F:\LocalLLM\docs`。這次只新增說明與核對紀錄，沒有改動既有題庫、評分器、原始作答或啟動設定，也沒有執行新的模型實驗。
