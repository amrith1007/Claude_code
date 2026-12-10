"""Transcribe work/raw/audio16k.wav with word timestamps -> work/raw/words.json.
Uses NVIDIA Parakeet TDT 0.6B v2 (int8) through sherpa-onnx, on CPU."""
import json, os
import sherpa_onnx, soundfile as sf

D = os.environ.get("REEL_WORK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "work"))
m = f"{D}/models/parakeet"
rec = sherpa_onnx.OfflineRecognizer.from_transducer(
    encoder=f"{m}/encoder.int8.onnx", decoder=f"{m}/decoder.int8.onnx", joiner=f"{m}/joiner.int8.onnx",
    tokens=f"{m}/tokens.txt", model_type="nemo_transducer", num_threads=4)
audio, sr = sf.read(f"{D}/raw/audio16k.wav", dtype="float32")
s = rec.create_stream(); s.accept_waveform(sr, audio); rec.decode_stream(s)
res = s.result
words, cur = [], None
for tok, st in zip(res.tokens, res.timestamps):           # tokens starting with a space begin a word
    if tok.startswith(" ") or cur is None:
        if cur: words.append(cur)
        cur = dict(w=tok.strip(), s=round(st, 2))
    else:
        cur["w"] += tok
if cur: words.append(cur)
for i, w in enumerate(words):
    w["e"] = round(words[i + 1]["s"] if i + 1 < len(words) else len(audio) / sr, 2)
json.dump(words, open(f"{D}/raw/words.json", "w"))
print(res.text)
print(" ".join(f"{w['w']}@{w['s']}" for w in words))
