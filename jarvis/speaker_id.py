"""Excerpt from the speaker ID service that runs in the GPU container.

Who is talking? ECAPA-TDNN speaker embeddings (SpeechBrain) plus cosine similarity.
Each enrolled person has a few sample embeddings. A new clip matches a person only when its best
score clears a threshold and beats the runner-up by a margin, so two similar voices don't get mixed up.

It runs on the LAN with no auth. The result is never used to authorize anything on its own:
a recording or an imitation passes. See unlock_gate.py for how the client uses it.
"""
import io
import os

import numpy as np
import soundfile as sf
import torch
import torchaudio
from speechbrain.inference.speaker import EncoderClassifier

DATA_DIR = os.environ.get("DATA_DIR", "/data")
THRESHOLD = float(os.environ.get("THRESHOLD", "0.35"))  # best cosine score must reach this...
MARGIN = float(os.environ.get("MARGIN", "0.05"))        # ...and beat the runner-up by this
MIN_SECONDS = 1.0

torch.set_num_threads(2)
model = EncoderClassifier.from_hparams(
    source="speechbrain/spkrec-ecapa-voxceleb",
    savedir=os.path.join(DATA_DIR, "ecapa"),
    run_opts={"device": "cpu"},
)
people: dict[str, list[list[float]]] = {}  # name -> sample embeddings (stored chmod 600, never in git)


def embed(wav: bytes) -> np.ndarray:
    audio, rate = sf.read(io.BytesIO(wav), dtype="float32", always_2d=True)
    signal = torch.from_numpy(audio.mean(axis=1))
    if rate != 16000:
        signal = torchaudio.functional.resample(signal, rate, 16000)
    if len(signal) < MIN_SECONDS * 16000:
        raise ValueError(f"need at least {MIN_SECONDS:.0f} s of audio")
    with torch.no_grad():
        e = model.encode_batch(signal.unsqueeze(0)).squeeze().numpy()
    return e / np.linalg.norm(e)


def identify(e: np.ndarray) -> dict:
    scores = {}
    for name, samples in people.items():
        centre = np.mean(samples, axis=0)
        scores[name] = float(e @ centre / np.linalg.norm(centre))
    ranked = sorted(scores.values(), reverse=True)
    best = max(scores, key=scores.get) if scores else None
    ok = best and ranked[0] >= THRESHOLD and (len(ranked) < 2 or ranked[0] - ranked[1] >= MARGIN)
    return {"name": best if ok else None, "score": round(ranked[0], 3) if ranked else 0.0,
            "scores": {k: round(v, 3) for k, v in scores.items()}}
