"""Pinned local CPU embedding; takes text, never performs network access."""
import hashlib
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

MODEL_ROOT = Path(__file__).resolve().parents[2] / 'models/minilm'


def paper_text(title: str, abstract: str | None) -> str:
    return title.strip() + ('\n\n' + abstract.strip() if abstract and abstract.strip() else '')


class Encoder:
    def __init__(self, root: Path = MODEL_ROOT):
        self.manifest = json.loads((root / 'manifest.json').read_text())
        for entry in self.manifest['files']:
            content = (root / entry['path']).read_bytes()
            if len(content) != entry['bytes'] or hashlib.sha256(content).hexdigest() != entry['sha256']:
                raise ValueError(f'Model artifact integrity failure: {entry["path"]}')
        self.tokenizer = Tokenizer.from_file(str(root / 'tokenizer.json'))
        self.tokenizer.enable_truncation(max_length=self.manifest['max_tokens'], stride=0)
        self.tokenizer.enable_padding(pad_id=0, pad_token='[PAD]')
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(root / 'model_quint8_avx2.onnx'),
                                            sess_options=options, providers=['CPUExecutionProvider'])

    def _window_vector(self, encoded):
        inputs = {'input_ids': np.array([encoded.ids], dtype=np.int64),
                  'attention_mask': np.array([encoded.attention_mask], dtype=np.int64),
                  'token_type_ids': np.array([encoded.type_ids], dtype=np.int64)}
        tokens = self.session.run(None, inputs)[0]
        mask = inputs['attention_mask'][..., None].astype(np.float32)
        vector = (tokens * mask).sum(axis=1) / mask.sum(axis=1)
        vector /= np.linalg.norm(vector, axis=1, keepdims=True)
        if vector.shape != (1, self.manifest['dimensions']) or not np.isfinite(vector).all():
            raise ValueError('Embedding model returned invalid vectors')
        return vector[0]

    def encode(self, texts: list[str]) -> tuple[np.ndarray, list[bool]]:
        # Keep the original first-window baseline reproducible.
        vectors = []; truncated = []
        for text in texts:
            encoded = self.tokenizer.encode(text)
            vectors.append(self._window_vector(encoded)); truncated.append(bool(encoded.overflowing))
        return np.stack(vectors), truncated

    def encode_complete(self, texts: list[str]) -> tuple[np.ndarray, list[int], list[int]]:
        vectors = []; counts = []; token_counts = []
        for text in texts:
            encoded = self.tokenizer.encode(text)
            windows = [encoded, *encoded.overflowing]
            # No overlap: each payload token contributes once. Special tokens do
            # not inflate the weight of a short final window. Each inference is
            # still one window, so dynamic quantization cannot depend on peers.
            weights = np.array([sum(1-x for x in w.special_tokens_mask) for w in windows], dtype=np.float32)
            if not weights.sum():
                raise ValueError('Cannot encode text without payload tokens')
            pooled = np.average(np.stack([self._window_vector(w) for w in windows]), axis=0, weights=weights)
            pooled /= np.linalg.norm(pooled)
            if not np.isfinite(pooled).all():
                raise ValueError('Window aggregation returned invalid vector')
            vectors.append(pooled); counts.append(len(windows)); token_counts.append(int(weights.sum()))
        return np.stack(vectors), counts, token_counts


WINDOW_POLICY = {
    'name': 'title-abstract-windows-v2', 'max_tokens': 256, 'stride': 0,
    'input': 'stripped title + two newlines + stripped nonempty abstract; title only if missing',
    'aggregation': 'payload-token-weighted mean of normalized window vectors, then L2',
    'batch_size': 1, 'dimensions': 384,
}
