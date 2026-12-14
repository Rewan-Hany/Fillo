"""Inference only. Run python -m app.neural once to populate the offline cache."""
from functools import lru_cache
import json
import logging
import os
from pathlib import Path

import numpy as np

REPO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"


def files(offline):
    from huggingface_hub import hf_hub_download
    return [Path(hf_hub_download(REPO, name, revision=REVISION,
                                 local_files_only=offline)).resolve()
            for name in ("tokenizer.json", "sentence_bert_config.json",
                         "onnx/model_quint8_avx2.onnx")]


@lru_cache(maxsize=1)
def model():
    import onnxruntime as ort
    from tokenizers import Tokenizer
    vocab, config, network = files(True)
    tokenizer = Tokenizer.from_file(str(vocab))
    tokenizer.enable_truncation(max_length=json.loads(config.read_text())["max_seq_length"])
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>"), pad_token="<pad>")
    return tokenizer, ort.InferenceSession(str(network), providers=["CPUExecutionProvider"])


def encode(texts):
    tokenizer, session = model()
    tokens = tokenizer.encode_batch(texts)
    mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
    output = session.run(None, {
        "input_ids": np.array([t.ids for t in tokens], dtype=np.int64),
        "attention_mask": mask, "token_type_ids": np.zeros_like(mask)
    })[0]
    pooled = (output * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
    return pooled / np.linalg.norm(pooled, axis=1, keepdims=True)


@lru_cache(maxsize=1)
def references(aliases):
    return encode(list(aliases))


def similarities(labels, groups):
    if not labels or os.getenv("FILLO_EMBEDDINGS") == "0":
        return None
    try:
        aliases = tuple(s for group in groups for s in group)
        vectors = references(aliases)
        scores = np.vstack([encode(labels[i:i+16]) @ vectors.T
                            for i in range(0, len(labels), 16)])
        offsets = np.cumsum([0] + [len(g) for g in groups[:-1]])
        return np.maximum.reduceat(scores, offsets, axis=1).clip(-1, 1)
    except Exception as error:
        logging.getLogger(__name__).warning("MiniLM unavailable (%s). Run python -m app.neural",
                                            type(error).__name__)
        return None


if __name__ == "__main__":
    files(False)
    encode(["Email", "الاسم"])
    print("MiniLM ready for offline inference.")
