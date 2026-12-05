"""Fetch only pinned public model artifacts. No corpus/query/private data is sent."""
import hashlib
import json
import os
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1] / 'models/minilm'


def main():
    manifest = json.loads((ROOT / 'manifest.json').read_text())
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        for entry in manifest['files']:
            target = ROOT / entry['path']
            if target.exists():
                content = target.read_bytes()
                if len(content) != entry['bytes'] or hashlib.sha256(content).hexdigest() != entry['sha256']:
                    raise ValueError(f'Existing model artifact failed integrity check: {target.name}')
                continue
            url = f"https://huggingface.co/{manifest['model_id']}/resolve/{manifest['revision']}/{entry['source_path']}"
            temporary = target.with_suffix(target.suffix + '.part')
            output = temporary.open('xb')
            try:
                digest = hashlib.sha256(); size = 0
                with output, client.stream('GET', url) as response:
                    response.raise_for_status()
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > entry['bytes']:
                            raise ValueError(f'Model artifact exceeds declared size: {target.name}')
                        digest.update(chunk); output.write(chunk)
                if size != entry['bytes'] or digest.hexdigest() != entry['sha256']:
                    raise ValueError(f'Downloaded model artifact failed integrity check: {target.name}')
                os.replace(temporary, target)
            finally:
                temporary.unlink(missing_ok=True)
    print(json.dumps({'model': manifest['model_id'], 'revision': manifest['revision'],
                      'verified_artifact_bytes': sum(f['bytes'] for f in manifest['files'])}))


if __name__ == '__main__':
    main()
