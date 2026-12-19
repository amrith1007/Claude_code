"""Edit-planner checks on made-up transcripts (no media needed): python tests/test_edit.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reel import edit

def fake_words(text, wps=2.6, pause=0.55):
    out, t = [], 0.5
    for w in text.split():
        d = 0.12 + 0.045 * len(w.strip(".,!?"))
        out.append(dict(w=w, s=round(t, 2), e=round(t + d, 2)))
        t += max(d, 1 / wps) + (pause if w[-1] in ".!?" else 0.12 if w[-1] == "," else 0.02)
    return out

TEXTS = {
 "v11": "Hi everyone, welcome back to the channel. Today I want to talk about something people ask me all the time. "
        "To be successful at anything, the truth is you don't have to be special. You just have to be what most people aren't. "
        "Consistent, determined, and willing to work for it. No shortcuts. Let me know what you think in the comments below.",
 "money": "So yeah, I get this question a lot. Most people think getting rich is about luck. It isn't. "
          "It's about what you do every single day when nobody is watching. Save first, spend second. "
          "Invest in yourself before you invest in anything else. That's it. Thanks for watching and subscribe.",
 "fear": "Fear is a liar. It tells you that you're not ready, that you need more time, more money, more confidence. "
         "But nobody ever feels ready. The people you admire started scared. They just started anyway. Start today.",
}
def main():
  ok = True
  for name, text in TEXTS.items():
      w = fake_words(text)
      bite, caps, scut = edit.plan_edit(w)
      print(f"\n== {name}: {bite['s0']}-{bite['s1']} ({bite['dur']}s) scut={scut}\n   {bite['text']}")
      for c in caps:
          px = edit.text_px(c["text"]) if c["kind"] in ("phrase", "track") else 0
          print(f"   {c['kind']:6s} {c['a']:6.2f}-{c['b']:6.2f} {c['text']!r}" + (f"  {px:.0f}px" if px else ""))
          if px > 940: ok = False; print("   !! too wide for one line")
      if not (6 <= bite["dur"] <= 22): ok = False; print("   !! duration")
      if not (bite["s0"] < scut < bite["s1"]): ok = False; print("   !! cut")
      if any(caps[i]["b"] > caps[i + 1]["a"] for i in range(len(caps) - 1)): ok = False; print("   !! overlap")
  print("\nOK" if ok else "\nFAILED"); return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
