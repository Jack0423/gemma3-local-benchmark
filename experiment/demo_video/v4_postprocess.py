"""Post-process v4_raw.mp4 into F:\\LocalLLM\\期末繳交\\實機展示影片_v4.mp4.

- Entire live benchmark recording (M09 from questions_custom_v4.jsonl) is ~44.5s at 1.0x real-time!
- Pads 1920x1008 -> 1920x1080 with a dedicated 72px bottom subtitle bar (zero overlap).
- Burns the 4 Traditional Chinese subtitles aligned to the exact real-time phase timestamps.
"""
from pathlib import Path
import subprocess

ROOT = Path(r'F:\LocalLLM')
DEMO_DIR = ROOT / 'experiment' / 'demo_video'
RAW = DEMO_DIR / 'v4_raw.mp4'
OUT = ROOT / '期末繳交' / '實機展示影片_v4.mp4'
FONT = 'C\\:/Windows/Fonts/msjhbd.ttc'

# Raw video pre-roll before START_SIGNAL is ~0.8s
# Event timestamps:
#   12b-q4_gen_start  : 8.91 + 0.8 = 9.71s
#   12b-q4_hold_end   : 16.75 + 0.8 = 17.55s
#   27b-iq3_gen_start : 28.89 + 0.8 = 29.69s
#   record_end        : 43.61 + 0.8 = 44.41s
SUBS = [
    (0.00, 9.70, 'RTX 5070 Ti 16 GB 實機評測：先載入 12B Q4_K_M（模型約 7.5 GB）'),
    (9.70, 17.55, '12B Q4_K_M 實測題庫 M09：生成速度快（82.7 tok/s）、顯存餘裕充足'),
    (17.55, 29.70, '切換為 27B IQ3_M：顯存升至 12.5 GB 以上（全卡達 14.7 GB）'),
    (29.70, 48.00, '27B IQ3_M 同題實測：速度明顯較慢（48.6 tok/s），兩者皆正確解出 FINAL: 36'),
]


def esc_path(p: Path) -> str:
    return str(p).replace('\\', '/').replace(':', '\\:')


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sub_files = []
    for i, (_, _, text) in enumerate(SUBS, 1):
        sf = DEMO_DIR / f'v4_sub_{i}.txt'
        sf.write_text(text, encoding='utf-8')
        sub_files.append(sf)

    chain = [
        'trim=start=0.0:end=44.8',
        'setpts=PTS-STARTPTS',
        'fps=30',
        'pad=1920:1080:0:0:color=0x0d1117',
        'drawbox=x=0:y=1008:w=1920:h=2:color=0x30363d:t=fill',
    ]

    for (t0, t1, _), sf in zip(SUBS, sub_files):
        chain.append(
            f"drawtext=fontfile='{FONT}':textfile='{esc_path(sf)}':"
            f"fontsize=30:fontcolor=0xf0f6fc:x=(w-text_w)/2:y=1026:"
            f"enable='between(t,{t0:.2f},{t1:.2f})'"
        )

    vf = ','.join(chain)
    cmd = [
        'ffmpeg', '-hide_banner', '-loglevel', 'warning', '-y',
        '-i', str(RAW),
        '-vf', vf,
        '-c:v', 'libx264', '-crf', '18', '-preset', 'medium',
        '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
        str(OUT),
    ]
    print('Running ffmpeg post-process...', flush=True)
    subprocess.run(cmd, check=True)
    print(f'SAVED {OUT}', flush=True)


if __name__ == '__main__':
    main()
