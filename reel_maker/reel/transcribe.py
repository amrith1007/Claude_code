"""Speech to words with timestamps: NVIDIA Parakeet TDT 0.6B v2 (int8) through sherpa-onnx, on CPU.

Long recordings are cut into <= ~40 s chunks at the quietest point near each boundary,
so memory stays small and timestamps stay accurate. Each word gets `s` (start, from the
model) and `e` (end, from the audio energy, since the model gives token starts only).
"""
import numpy as np, soundfile as sf
from . import config

_rec = None


def recognizer():
    global _rec
    if _rec is None:
        import sherpa_onnx
        m = config.ASR_DIR
        _rec = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=f"{m}/encoder.int8.onnx", decoder=f"{m}/decoder.int8.onnx", joiner=f"{m}/joiner.int8.onnx",
            tokens=f"{m}/tokens.txt", model_type="nemo_transducer", num_threads=4)
    return _rec


def _decode(audio, sr):
    s = recognizer().create_stream(); s.accept_waveform(sr, audio); recognizer().decode_stream(s)
    return s.result


def envelope(audio, sr, hop=0.01):
    """RMS in dB per `hop` seconds (20 ms windows)."""
    h = int(sr * hop); n = len(audio) // h
    x = audio[:n * h].reshape(n, h)
    x2 = np.concatenate([x[1:], x[-1:]], 0)
    r = np.sqrt((np.concatenate([x, x2], 1) ** 2).mean(1))
    return 20 * np.log10(r + 1e-7)


def _chunks(audio, sr, target=35.0, span=8.0):
    env = envelope(audio, sr)
    out, a, n = [], 0, len(audio)
    while n - a > (target + span) * sr:
        lo, hi = int((a / sr + target - span) * 100), int((a / sr + target + span) * 100)
        k = lo + int(np.argmin(np.convolve(env[lo:hi], np.ones(15) / 15, "same")))
        b = k * sr // 100
        out.append((a, b)); a = b
    out.append((a, n))
    return out


def transcribe(wav_path, log=print):
    audio, sr = sf.read(wav_path, dtype="float32")
    if audio.ndim > 1: audio = audio.mean(1)
    words = []
    chunks = _chunks(audio, sr)
    for ci, (a, b) in enumerate(chunks):
        log(f"transcribing {ci + 1}/{len(chunks)}")
        res = _decode(audio[a:b], sr)
        off = a / sr; cur = None
        for tok, st in zip(res.tokens, res.timestamps):          # a token starting with a space begins a word
            if tok.startswith(" ") or cur is None:
                if cur and cur["w"]: words.append(cur)
                cur = dict(w=tok.strip(), s=round(st + off, 3))
            else:
                cur["w"] += tok
        if cur and cur["w"]: words.append(cur)
    _word_ends(words, audio, sr)
    return words


def _word_ends(words, audio, sr):
    """End of each word: where the energy falls to near the noise floor before the next word.
    Bounded by the next word's start; the last word also by the end of the audio."""
    env = envelope(audio, sr)
    floor = np.percentile(env, 10)
    speech = np.percentile(env, 90)
    thr = floor + 0.25 * (speech - floor)
    dur = len(audio) / sr
    for i, w in enumerate(words):
        nxt = words[i + 1]["s"] if i + 1 < len(words) else dur
        k = int(w["s"] * 100) + 8                           # at least 80 ms of word
        kmax = min(int(nxt * 100), len(env) - 1, int(w["s"] * 100) + 150)
        while k < kmax and not (env[k:k + 12] < thr).all():  # 120 ms of quiet ends the word
            k += 1
        w["e"] = round(min(max(k / 100, w["s"] + 0.08), nxt), 3)
