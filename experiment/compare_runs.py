"""Preserve and qualify the preliminary versus consecutive-run comparison."""
import csv
import json
from pathlib import Path

ROOT=Path(r'F:\LocalLLM\experiment\results')
INITIAL=ROOT/'20261120-201416'
PRIMARY=ROOT/'20261120-205032'
initial={row['model']:row for row in json.loads((INITIAL/'summary.json').read_text(encoding='utf-8'))}
primary={row['model']:row for row in json.loads((PRIMARY/'summary.json').read_text(encoding='utf-8'))}
assert len(initial)==len(primary)==3
assert json.loads((INITIAL/'environment.json').read_text(encoding='utf-8'))['question_sha256']==json.loads((PRIMARY/'environment.json').read_text(encoding='utf-8'))['question_sha256']
lines=['','重複執行檢查與主結果選擇',
       '主結果採用 20261120-205032：全部權重下載完成後，三組連續執行。',
       '初次檢查 20261120-201416：Q4 與其餘模型之間有下載等待，保留供核對。',
       '兩輪使用相同題庫雜湊、權重與推論設定。以下各組以 150 題正式候選題庫比較。']
rows=[]
for label in ('12b-q4','12b-q8','27b-iq3'):
    before,after=initial[label],primary[label]
    source=[]
    for directory in (INITIAL,PRIMARY):
        with (directory/label/'formal.csv').open(encoding='utf-8-sig',newline='') as file:
            source.append({row['id']:row for row in csv.DictReader(file)})
    assert source[0].keys()==source[1].keys()
    same_output=sum(source[0][qid]['output']==source[1][qid]['output'] for qid in source[0])
    same_grade=sum(source[0][qid]['correct']==source[1][qid]['correct'] for qid in source[0])
    lines.append(f"{label}：初次 {before['formal']['correct']}/150，主輪 {after['formal']['correct']}/150；原始回答完全一致 {same_output}/150，逐題分數一致 {same_grade}/150。")
    lines.append(f"  生成速度中位數：初次 {before['formal']['median_generation_tps']:.2f}，主輪 {after['formal']['median_generation_tps']:.2f} token/s。")
    for name,summary in [('initial',before),('primary',after)]:
        rows.append(dict(run=name,model=label,correct=summary['formal']['correct'],n=150,
                         generation_tps_median=summary['formal']['median_generation_tps'],
                         ttft_ms_median=summary['formal']['median_ttft_ms'],
                         background_gpu_mib=summary['baseline_gpu_mib'],peak_gpu_mib=summary['peak_gpu_mib'],
                         server_dedicated_peak_mib=summary['server_peak_dedicated_mib'],
                         server_shared_peak_mib=summary['server_peak_shared_mib'],
                         identical_answers_across_runs=same_output,identical_grades_across_runs=same_grade))
lines.extend(['初次與主輪的速度有差異，背景顯存也有變動。本實驗未分離背景負載、驅動／運算快取、暖機等因素。',
              '因此效能數字應解讀為這台桌機在本次執行狀態下的觀察值，不能宣稱量化配置具有固定的加速倍率。',
              '主輪仍含桌面背景負載；伺服器程序專用／共用記憶體及整卡顯存已分開保留，不宣稱完全排除 WDDM 記憶體移轉。',
              '兩輪共 960 筆已計分作答（每輪 3 組 × 160 題），主比較為後一輪 480 筆，其中正式候選題庫 450 筆。',''])
with (PRIMARY/'實驗結果說明.txt').open('a',encoding='utf-8') as file:
    file.write('\n'.join(lines))
with (PRIMARY/'repeat-check.csv').open('w',encoding='utf-8-sig',newline='') as file:
    writer=csv.DictWriter(file,fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
print('\n'.join(lines))
