"""Refresh the manifest from the downloaded files and their pinned publisher records."""
from pathlib import Path
import subprocess
import sys

if __name__ == '__main__':
    verifier = Path(__file__).resolve().parents[1] / 'verify_models.py'
    for model in ('12b-q8', '27b-iq3'):
        subprocess.run([sys.executable, str(verifier), '--only', model], check=True)
