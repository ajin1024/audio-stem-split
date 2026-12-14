"""Download and SHA-256 verify the 6 offline model weights listed in weights.json.

Run this ONCE during initial setup (with internet access).
Afterward, split.py runs 100% offline via isolate.py.

Optional environment variable for faster HuggingFace downloads in China:
  HF_ENDPOINT=https://hf-mirror.com
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import sys
import urllib.request

ROOT = Path(__file__).resolve().parent
MODELS_DIR = ROOT / 'models'
WEIGHTS_FILE = ROOT / 'weights.json'


def build_urls(hf_endpoint: str) -> dict[str, str]:
    hf = hf_endpoint.rstrip('/')
    demucs = 'https://dl.fbaipublicfiles.com/demucs/hybrid_transformer'
    return {
        '04573f0d-f3cf25b2.th': f'{demucs}/04573f0d-f3cf25b2.th',
        '5c90dfd2-34c22ccb.th': f'{demucs}/5c90dfd2-34c22ccb.th',
        '92cfc3b6-ef3bcb9c.th': f'{demucs}/92cfc3b6-ef3bcb9c.th',
        'd12395a8-e57c48e6.th': f'{demucs}/d12395a8-e57c48e6.th',
        'f7e0c4bc-ba3fe64a.th': f'{demucs}/f7e0c4bc-ba3fe64a.th',
        'moss/last_best_checkpoint.pt': (
            f'{hf}/alibabasglab/MossFormer2_SE_48K/resolve/main/last_best_checkpoint.pt'
        ),
    }


def sha256_file(path: Path) -> str:
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + '.part')
    req = urllib.request.Request(url, headers={'User-Agent': 'audio-stem-split-setup/1.0'})
    with urllib.request.urlopen(req, timeout=120) as resp, tmp.open('wb') as out:
        total = int(resp.headers.get('Content-Length') or 0)
        done = 0
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if total > 0:
                pct = done * 100.0 / total
                print(f'\r  {dest.name}: {done / 1e6:.1f} / {total / 1e6:.1f} MB ({pct:.1f}%)', end='', flush=True)
        print()
    tmp.replace(dest)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--hf-endpoint',
        default=os.environ.get('HF_ENDPOINT', 'https://huggingface.co'),
        help='HuggingFace base URL (default: $HF_ENDPOINT or https://huggingface.co)',
    )
    parser.add_argument(
        '--only',
        choices=['all', 'speech', 'music'],
        default='all',
        help='Download all 6 weights, only speech (MossFormer2), or only music (HTDemucs)',
    )
    args = parser.parse_args()

    expected = json.loads(WEIGHTS_FILE.read_text('utf-8-sig'))
    urls = build_urls(args.hf_endpoint)

    targets = []
    for rel, digest in expected.items():
        is_moss = rel.startswith('moss/')
        if args.only == 'speech' and not is_moss:
            continue
        if args.only == 'music' and is_moss:
            continue
        targets.append((rel, digest, urls[rel]))

    for rel, digest, url in targets:
        dest = MODELS_DIR / rel
        if dest.is_file() and sha256_file(dest) == digest:
            print(f'[OK] Already verified: {rel}')
            continue
        print(f'[DOWNLOAD] {rel}\n  from {url}')
        download(url, dest)
        actual = sha256_file(dest)
        if actual != digest:
            dest.unlink(missing_ok=True)
            print(f'[ERROR] SHA-256 mismatch for {rel}: expected {digest}, got {actual}', file=sys.stderr)
            return 1
        print(f'[VERIFIED] {rel} ({digest[:12]}...)')

    print('\nAll requested weights are downloaded and SHA-256 verified.')
    print('Next step: run split.ps1 --check (Windows) or bash split.sh --check (macOS/Linux).')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
