"""Summarize completed runs without modifying raw grades or model responses."""
import argparse
import csv
import json
from pathlib import Path
import re
from statistics import median
import evaluate

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('run_dir',type=Path)
    args=parser.parse_args()
    directory=args.run_dir
    summaries=json.loads((directory/'summary.json').read_text(encoding='utf-8'))
    environment=json.loads((directory/'environment.json').read_text(encoding='utf-8'))
    all_rows={}
    lines=['Gemma 3 本地推論實驗結果','',
           '評估範圍：RTX 5070 Ti 16 GB，同一家族的 12B Q4_K_M、12B Q8_0、27B IQ3_M。',
           '結果僅適用於本次權重、題庫、版本與設定，不可推廣為所有大模型或所有量化方法的結論。','',
           '執行環境',environment['server_version'].strip(),environment['hardware'].strip(),
           '共用參數：'+ ' '.join(environment['settings']),
           'temperature=0、每題獨立、max_tokens=128、無服務端 JSON 格式約束、暖機後開始計分。',
           '每組試跑 10 題，正式候選題庫 150 題；每個配置各執行一輪。','',
           '題庫與評分',
           '自編繁體中文合成題庫：數學 50 題、閱讀選擇 50 題、JSON 抽取 50 題。',
           '閱讀由 25 篇短文各問兩題；JSON 由 10 種指令模板各產生 5 筆資料，題目並非完全獨立。',
           '此題庫用於課程原型實驗，尚非經外部驗證的公開基準。所有答案先於模型作答固定。',
           '數學只接受完整數字字串且數值相等；選擇只接受單一選項（忽略英文字母大小寫）。',
           'JSON 必須完整解析，拒絕重複鍵與 NaN/Infinity，再比較完整物件；欄位順序不計分。',
           'JSON 外圍 Markdown、額外文字、缺欄、額外欄位或數值型態差異可能造成嚴格評分失敗。',
           '每題原始輸出及結束原因均保存在 CSV；不以清理後答案取代原始分數。','',
           '題庫 SHA256：'+environment['question_sha256']['formal'],'', '各組結果']
    for summary in summaries:
        label=summary['model']
        all_rows[label]={}
        lines.extend(['',label,
                      f"  權重：{summary['weight_bytes']/1e9:.3f} GB ({summary['weight_bytes']/1024**3:.3f} GiB)",
                      f"  日誌確認 GPU 層：{summary['offloaded_layers']}",
                      f"  整卡背景顯存中位數：{summary['baseline_gpu_mib']:.0f} MiB",
                      f"  啟動與測試最高採樣顯存：{summary['peak_gpu_mib']:.0f} MiB",
                      f"  推論期間最高採樣顯存：{summary['inference_peak_gpu_mib']:.0f} MiB",
                      f"  最高採樣值減背景中位數：{summary['peak_minus_baseline_mib']:.0f} MiB",
                      f"  Windows 伺服器程序共用 GPU 記憶體最高採樣值：{summary['server_peak_shared_mib']} MiB",
                      f"  Windows 伺服器程序專用 GPU 記憶體最高採樣值：{summary['server_peak_dedicated_mib']} MiB"])
        for suite in ('pilot','formal'):
            if suite not in summary:
                continue
            result=summary[suite]
            lines.extend([f"  {suite}：{result['correct']}/{result['n']} ({result['correct']/result['n']:.1%})",
                          f"    數學 {result['math_correct']}/{result['math_n']}；閱讀 {result['choice_correct']}/{result['choice_n']}；JSON 完整正確 {result['json_correct']}/{result['json_n']}",
                          f"    JSON 嚴格解析 {result['json_valid']}/{result['json_n']}；達輸出長度上限 {result['truncated']} 題",
                          f"    首段可見文字延遲中位數 {result['median_ttft_ms']:.1f} ms；總延遲中位數 {result['median_total_ms']:.1f} ms",
                          f"    伺服器生成速度中位數 {result['median_generation_tps']:.2f} token/s；輸出 token 中位數 {result['median_output_tokens']:.1f}"])
            with (directory/label/f'{suite}.csv').open(encoding='utf-8-sig',newline='') as file:
                rows=list(csv.DictReader(file))
            all_rows[label][suite]={row['id']:row for row in rows}
            if suite=='formal':
                fence_valid, fence_correct, fences=0,0,0
                for row in rows:
                    if row['task']!='json':
                        continue
                    match=re.fullmatch(r'```(?:json)?\s*\n?(.*?)\n?```',row['output'].strip(),re.S)
                    if not match:
                        continue
                    fences+=1
                    try:
                        parsed=evaluate.parse_json(match.group(1).strip())
                        fence_valid+=1
                        if json.dumps(parsed,sort_keys=True,ensure_ascii=False)==json.dumps(json.loads(row['expected']),sort_keys=True,ensure_ascii=False):
                            fence_correct+=1
                    except ValueError:
                        pass
                lines.append(f'    格式診斷（不計入主分數）：{fences} 題包了 Markdown；僅移除外框後 {fence_valid} 題可解析、{fence_correct} 題內容吻合。')
        with (directory/label/'gpu-memory.csv').open(encoding='utf-8-sig',newline='') as file:
            samples=list(csv.DictReader(file))
        if len(samples)>1:
            from datetime import datetime
            times=[datetime.fromisoformat(row['utc']) for row in samples]
            intervals=[(b-a).total_seconds()*1000 for a,b in zip(times,times[1:])]
            lines.append(f'  顯存採樣共 {len(samples)} 筆；實際間隔中位數 {median(intervals):.1f} ms，最長 {max(intervals):.1f} ms。')
    lines.extend(['','解讀限制',
                  '1. 顯存由 nvidia-smi 約每 200 ms 採樣，是整張顯卡用量，包含桌面與其他程式，可能漏掉短峰值。',
                  '2. Windows WDDM 程序專用／共用計數器是另一種統計口徑，不宜與 nvidia-smi 直接相減。',
                  '   GPU 層全卸載與 CUDA buffer 日誌仍不能保證每一瞬間均無 WDDM 記憶體移轉；請保留共用記憶體數據。',
                  '3. 只跑一輪，沒有多輪變異估計；背景程式及顯存基線可能變動。',
                  '4. 模型輸出長度不同，延遲與 token/s 也受工作負載影響；此數字是這份題庫上的實際表現。',
                  '5. 27B IQ3 與 12B Q8 同時改變尺寸及量化；只能比較配置取捨。12B Q4/Q8 才是同尺寸量化對照。',
                  '6. 本實驗不含訓練或微調；是否符合期末專題要求，仍應對照老師的課程規定。','',
                  '模型來源',
                  'https://huggingface.co/bartowski/google_gemma-3-12b-it-GGUF',
                  'https://huggingface.co/bartowski/google_gemma-3-27b-it-GGUF',
                  'https://github.com/ggml-org/llama.cpp/releases/tag/b12560',''])
    (directory/'實驗結果說明.txt').write_text('\n'.join(lines),encoding='utf-8-sig')
    labels=list(all_rows)
    questions={q['id']:q for q in [json.loads(line) for line in (directory.parent.parent/'formal.jsonl').read_text(encoding='utf-8').splitlines()]}
    examples=[]
    fields=['id','task','prompt','expected']+[f'{label}_{key}' for label in labels for key in ('output','correct')]
    with (directory/'disagreements.csv').open('w',encoding='utf-8-sig',newline='') as file:
        writer=csv.DictWriter(file,fieldnames=fields)
        writer.writeheader()
        for qid,question in questions.items():
            records={label:all_rows[label].get('formal',{}).get(qid) for label in labels}
            if any(record is None for record in records.values()):
                continue
            if len({record['correct'] for record in records.values()})<2:
                continue
            row=dict(id=qid,task=question['task'],prompt=question['prompt'],expected=json.dumps(question['answer'],ensure_ascii=False))
            for label,record in records.items():
                row.update({f'{label}_output':record['output'],f'{label}_correct':record['correct']})
            writer.writerow(row)
            if len(examples)<6:
                examples.append('\n'.join([qid+' '+question['prompt'],'標準答案：'+row['expected']]+[f"{label}（正確={record['correct']}）：{record['output']}" for label,record in records.items()]))
    (directory/'差異案例.txt').write_text('\n\n'.join(examples),encoding='utf-8-sig')
    print(directory/'實驗結果說明.txt')

if __name__=='__main__':
    main()
