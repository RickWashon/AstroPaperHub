"""Real pinned model tests; synthetic sentences, not astronomy quality claims."""
import json
from pathlib import Path
import socket

import numpy as np
import pytest

from astropaperhub.embedding import Encoder, MODEL_ROOT, paper_text


def test_real_local_encoder_masking_truncation_and_semantics(monkeypatch):
    def deny_network(*args, **kwargs):
        raise AssertionError('Local embedding must not perform network requests')
    monkeypatch.setattr(socket.socket, 'connect', deny_network)
    model = Encoder()
    texts = ['Gravitational lensing of a distant quasar.',
             'Multiple images of an active galaxy caused by deflection of light.',
             'A recipe for banana bread.']
    vectors, flags = model.encode(texts)
    assert vectors.shape == (3, 384) and vectors.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-6)
    assert flags == [False, False, False]
    assert vectors[0] @ vectors[1] > vectors[0] @ vectors[2] + .15
    # Incremental encoding is invariant to batch peers and their padding/quantization scales.
    alone, _ = model.encode([texts[0]])
    np.testing.assert_array_equal(alone[0], vectors[0])
    _, long_flags = model.encode(['quasar ' * 600])
    assert long_flags == [True]
    assert paper_text(' Title ', None) == 'Title'
    assert paper_text(' Title ', '  ') == 'Title'
    assert paper_text(' Title ', ' Abstract ') == 'Title\n\nAbstract'


def test_model_missing_or_corrupt_fails_explicitly(tmp_path):
    manifest = json.loads((MODEL_ROOT/'manifest.json').read_text())
    (tmp_path/'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(FileNotFoundError):
        Encoder(tmp_path)
    (tmp_path/manifest['files'][0]['path']).write_bytes(b'not a model')
    with pytest.raises(ValueError, match='integrity failure'):
        Encoder(tmp_path)
