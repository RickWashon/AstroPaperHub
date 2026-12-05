"""Enforce the application's uncompressed 100 MB delivery budget."""
import json
import subprocess
from pathlib import Path

LIMIT_BYTES = 100_000_000


def main():
    root = Path(__file__).resolve().parents[1]
    dist = root / 'frontend/dist'
    if not dist.is_dir():
        raise FileNotFoundError('Build the frontend before checking delivery size')
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).decode().split('\0')
    paths = {root / name for name in tracked if name}
    for path in dist.rglob('*'):
        if path.is_symlink():
            raise ValueError(f'Delivery must contain actual files, not links: {path.relative_to(root)}')
        if path.is_file():
            paths.add(path)
    # Downloaded model weights remain application delivery, even though not in Git.
    model_root = root / 'models/minilm'
    manifest = json.loads((model_root / 'manifest.json').read_text())
    for entry in manifest['files']:
        path = model_root / entry['path']
        if not path.is_file():
            raise FileNotFoundError(f'Fetch required model artifact before delivery check: {path}')
    paths.update(path for path in model_root.rglob('*') if path.is_file() or path.is_symlink())
    sizes = []
    for path in paths:
        if path.is_symlink():
            raise ValueError(f'Delivery must contain actual files, not links: {path.relative_to(root)}')
        stat = path.stat()
        sizes.append(max(stat.st_size, stat.st_blocks * 512))
    total = sum(sizes)
    print(json.dumps({'scope': 'git-tracked files, frontend/dist and model resources; uncompressed',
                      'file_count': len(paths), 'bytes': total, 'limit_bytes': LIMIT_BYTES,
                      'within_budget': total <= LIMIT_BYTES}))
    return 0 if total <= LIMIT_BYTES else 1


if __name__ == '__main__':
    raise SystemExit(main())
