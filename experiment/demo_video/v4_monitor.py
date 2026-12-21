"""Real-time nvidia-smi monitor for the right PowerShell/Windows Terminal pane."""
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime

os.system('')  # enable ANSI VT100 on Windows

ESC = '\x1b'
RESET = f'{ESC}[0m'
BOLD = f'{ESC}[1m'
DIM = f'{ESC}[2m'
CYAN = f'{ESC}[96m'
GREEN = f'{ESC}[92m'
YELLOW = f'{ESC}[93m'
RED = f'{ESC}[91m'
WHITE = f'{ESC}[97m'


def make_bar(pct: float, width: int = 40) -> str:
    filled = max(0, min(width, int(round(pct / 100.0 * width))))
    if pct >= 75:
        color = RED
    elif pct >= 55:
        color = YELLOW
    else:
        color = GREEN
    return f'{color}{"█" * filled}{DIM}{"░" * (width - filled)}{RESET}'


def main():
    sys.stdout.write(f'{ESC}[2J{ESC}[?25l')
    sys.stdout.flush()
    history = []
    last_hist_t = 0.0
    try:
        while True:
            t0 = time.monotonic()
            cols = shutil.get_terminal_size((92, 40)).columns
            sep = '─' * min(91, max(40, cols - 2))

            q = subprocess.run(
                [
                    'nvidia-smi',
                    '--query-gpu=name,driver_version,memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw',
                    '--format=csv,noheader,nounits',
                ],
                capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW,
            )
            full = subprocess.run(
                ['nvidia-smi'],
                capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW,
            )
            now_dt = datetime.now()
            now_str = now_dt.strftime('%H:%M:%S.%f')[:-5]
            lines = []
            lines.append(f'{BOLD}{CYAN}PS F:\\LocalLLM> nvidia-smi  (即時監控 | 每 0.5 秒更新 | {now_str}){RESET}')
            lines.append(f'{DIM}{sep}{RESET}')

            if q.returncode == 0 and q.stdout.strip():
                parts = [p.strip() for p in q.stdout.strip().splitlines()[0].split(',')]
                if len(parts) >= 7:
                    name, drv, used_s, tot_s, util_s, temp_s, pwr_s = parts[:7]
                    used_mib = float(used_s)
                    tot_mib = float(tot_s)
                    used_gb = used_mib / 1024.0
                    tot_gb = tot_mib / 1024.0
                    pct = (used_mib / tot_mib * 100.0) if tot_mib else 0.0
                    util = float(util_s)
                    vram_color = RED if pct >= 75 else (YELLOW if pct >= 55 else GREEN)
                    util_color = GREEN if util >= 50 else WHITE

                    lines.append(f'{BOLD}{WHITE}  GPU 型號  : {CYAN}{name}{RESET}  {DIM}(Driver {drv}){RESET}')
                    lines.append(
                        f'{BOLD}{WHITE}  即時顯存  : {vram_color}{used_gb:5.2f} GB / {tot_gb:5.2f} GB'
                        f'  ({int(used_mib):,} / {int(tot_mib):,} MiB, {pct:4.1f}%){RESET}'
                    )
                    lines.append(f'  VRAM 使用 : [{make_bar(pct, 44)}]')
                    lines.append(
                        f'{BOLD}{WHITE}  GPU 使用率: {util_color}{int(util):3d} %{RESET}'
                        f'   {BOLD}{WHITE}溫度: {WHITE}{temp_s} °C{RESET}'
                        f'   {BOLD}{WHITE}功耗: {WHITE}{pwr_s} W{RESET}'
                    )

                    if t0 - last_hist_t >= 1.0:
                        last_hist_t = t0
                        history.append((now_dt.strftime('%H:%M:%S'), used_gb, int(used_mib), pct, int(util)))
                        if len(history) > 8:
                            history.pop(0)

            lines.append(f'{DIM}{sep}{RESET}')

            # Show real nvidia-smi GPU table (top section) + llama-server process row only (no personal apps)
            if full.returncode == 0:
                raw_lines = full.stdout.splitlines()
                gpu_table = []
                llama_rows = []
                in_proc = False
                for rl in raw_lines:
                    if '| Processes:' in rl:
                        in_proc = True
                        if gpu_table and gpu_table[-1].startswith('+---'):
                            gpu_table.pop()
                    if not in_proc:
                        gpu_table.append(rl)
                    else:
                        if 'llama-server' in rl.lower():
                            llama_rows.append(rl)
                # Trim trailing blank lines of gpu_table
                while gpu_table and not gpu_table[-1].strip():
                    gpu_table.pop()
                lines.extend(gpu_table)
                lines.append('')
                lines.append(f'{BOLD}{WHITE}  [CUDA 推理程序偵測 (llama-server.exe)]{RESET}')
                if llama_rows:
                    for lr in llama_rows:
                        lines.append(f'{GREEN}  {lr.strip()}{RESET}')
                else:
                    lines.append(f'{DIM}  (目前無執行中的 llama-server.exe 程序){RESET}')

            lines.append(f'{DIM}{sep}{RESET}')
            lines.append(f'{BOLD}{WHITE}  [即時顯存變化紀錄 (每 1 秒取樣)]{RESET}')
            for ts, ugb, umib, upct, uutil in history:
                c = RED if upct >= 75 else (YELLOW if upct >= 55 else GREEN)
                lines.append(
                    f'  {DIM}{ts}{RESET}  {c}{ugb:5.2f} GB{RESET} ({umib:5,d} MiB)  '
                    f'[{make_bar(upct, 24)}]  GPU {uutil:3d}%'
                )

            out = f'{ESC}[H' + '\n'.join(f'{ln}{ESC}[K' for ln in lines) + f'\n{ESC}[J'
            sys.stdout.write(out)
            sys.stdout.flush()

            elapsed = time.monotonic() - t0
            if elapsed < 0.5:
                time.sleep(0.5 - elapsed)
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write(f'{ESC}[?25h{RESET}')
        sys.stdout.flush()


if __name__ == '__main__':
    main()
