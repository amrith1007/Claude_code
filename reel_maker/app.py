#!/usr/bin/env python3
"""Local web app: upload a raw speech video + a song (+ logo), get a finished reel.

  .venv/bin/python app.py            # then open http://127.0.0.1:7860
  .venv/bin/python app.py --port 8000 --host 0.0.0.0

Jobs run one at a time in a background thread (rendering uses every CPU core).
"""
import argparse, json, os, queue, sys, threading, time, traceback, uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from flask import Flask, abort, jsonify, request, send_file  # noqa: E402
from werkzeug.utils import secure_filename  # noqa: E402
from reel import config, pipeline, broll  # noqa: E402

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 << 30
UP = os.path.join(config.WORK, "uploads")
JOBS = {}
Q = queue.Queue()


def _float(v):
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def new_job(files, opts):
    jid = uuid.uuid4().hex[:10]
    JOBS[jid] = dict(id=jid, status="queued", progress=0.0, stage="waiting in queue", log=[], files=files,
                     opts=opts, created=time.time(), result=None, error=None)
    Q.put(jid)
    return jid


def worker():
    while True:
        jid = Q.get()
        j = JOBS[jid]
        j["status"] = "running"

        def log(msg):
            j["log"].append(str(msg)); print(f"[{jid}] {msg}", flush=True)

        def progress(f, stage):
            j["progress"] = round(float(f), 3); j["stage"] = stage

        try:
            out = os.path.join(config.WORK, "out", f"reel_{jid}.mp4")
            o, f = j["opts"], j["files"]
            rep = pipeline.make_reel(f["video"], f["song"], f.get("logo"), o["broll"], o["start"], o["end"],
                                     out, log=log, progress=progress)
            p = rep["plan"]
            j["result"] = dict(
                s0=p["s0"], s1=p["s1"], scut=p["scut"], drop=p["drop"], soundbite=p["soundbite"]["text"],
                captions=[dict(kind=c["kind"], text=c["text"], a=c["a"]) for c in p["caps"]],
                broll=[dict(a=b[0], b=b[1], clip=os.path.basename(b[2])) for b in p["broll"]],
                sentences=p["sentences"], levels=rep["levels"], seconds=rep["seconds"], total=rep["total"],
                crop=p["crop"])
            j["status"] = "done"
        except Exception as e:
            j["error"] = str(e); j["status"] = "error"
            log("ERROR: " + str(e)); traceback.print_exc()


@app.get("/")
def index():
    return PAGE.replace("{{BROLL_OK}}", "true" if broll.key() else "false")


@app.get("/api/config")
def api_config():
    return jsonify(broll_available=bool(broll.key()))


@app.post("/api/jobs")
def create():
    jid_dir = os.path.join(UP, uuid.uuid4().hex[:10]); os.makedirs(jid_dir, exist_ok=True)
    files = {}
    for k in ("video", "song", "logo"):
        f = request.files.get(k)
        if f and f.filename:
            p = os.path.join(jid_dir, f"{k}_" + (secure_filename(f.filename) or k))
            f.save(p); files[k] = p
    if "video" not in files or "song" not in files:
        return jsonify(error="please choose a video and a song"), 400
    opts = dict(broll=request.form.get("broll") in ("1", "true", "on") and bool(broll.key()),
                start=_float(request.form.get("start")), end=_float(request.form.get("end")))
    return jsonify(id=new_job(files, opts))


@app.post("/api/jobs/<jid>/rerun")
def rerun(jid):
    old = JOBS.get(jid) or abort(404)
    d = request.get_json(force=True, silent=True) or {}
    opts = dict(broll=bool(d.get("broll")) and bool(broll.key()), start=_float(d.get("start")), end=_float(d.get("end")))
    return jsonify(id=new_job(old["files"], opts))


@app.get("/api/jobs/<jid>")
def status(jid):
    j = JOBS.get(jid) or abort(404)
    ahead = sum(1 for x in JOBS.values() if x["status"] == "queued" and x["created"] < j["created"])
    return jsonify({k: j[k] for k in ("id", "status", "progress", "stage", "result", "error", "opts")} | dict(log=j["log"][-40:], ahead=ahead))


@app.get("/api/jobs/<jid>/video")
def video(jid):
    j = JOBS.get(jid) or abort(404)
    if j["status"] != "done": abort(404)
    p = os.path.join(config.WORK, "out", f"reel_{jid}.mp4")
    return send_file(p, mimetype="video/mp4", conditional=True,
                     as_attachment=request.args.get("dl") == "1", download_name=f"reel_{jid}.mp4")


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Reel maker</title>
<style>
:root{--bg:#f6f6f4;--card:#fff;--fg:#151515;--mut:#6b6b6b;--line:#e2e2de;--acc:#151515;--accfg:#fff;--bar:#151515;--err:#b3261e}
@media (prefers-color-scheme:dark){:root{--bg:#121212;--card:#1c1c1c;--fg:#eee;--mut:#9a9a9a;--line:#2e2e2e;--acc:#eee;--accfg:#111;--bar:#eee;--err:#ff8a80}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:980px;margin:0 auto;padding:24px 16px 60px}h1{font-size:22px;margin:0 0 4px}p.sub{color:var(--mut);margin:0 0 20px}
.grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}@media(max-width:760px){.grid{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}
label{display:block;font-weight:600;margin:12px 0 4px}label:first-child{margin-top:0}.hint{color:var(--mut);font-weight:400;font-size:13px}
input[type=file]{width:100%;font:inherit}input[type=number]{width:100%;padding:7px 9px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg);font:inherit}
.row{display:flex;gap:10px}.row>div{flex:1}
.toggle{display:flex;align-items:center;gap:8px;margin-top:14px;font-weight:600}.toggle input{width:18px;height:18px}
button{font:inherit;font-weight:600;border:0;border-radius:9px;padding:10px 16px;background:var(--acc);color:var(--accfg);cursor:pointer}
button.sec{background:transparent;color:var(--fg);border:1px solid var(--line)}button:disabled{opacity:.45;cursor:default}
details{margin-top:12px}summary{cursor:pointer;color:var(--mut)}
.bar{height:8px;background:var(--line);border-radius:99px;overflow:hidden;margin:10px 0 6px}.bar>i{display:block;height:100%;width:0;background:var(--bar);transition:width .4s}
#stage{color:var(--mut)}pre{white-space:pre-wrap;font-size:12px;max-height:220px;overflow:auto;background:var(--bg);padding:8px;border-radius:8px;margin:8px 0 0}
video{width:100%;max-height:70vh;background:#000;border-radius:10px;display:block}
.sent{display:flex;gap:8px;align-items:baseline;padding:6px 0;border-top:1px solid var(--line);font-size:14px}.sent .t{color:var(--mut);font-variant-numeric:tabular-nums;white-space:nowrap}
.sent .x{flex:1}.sent.in{font-weight:600}.sent button{padding:3px 8px;font-size:12px}
.err{color:var(--err);font-weight:600}.kv{font-size:13px;color:var(--mut)}.chips span{display:inline-block;border:1px solid var(--line);border-radius:99px;padding:1px 8px;margin:2px;font-size:12px}
.hidden{display:none}
</style></head><body><main>
<h1>Reel maker</h1><p class="sub">Raw speech video + song &rarr; finished 1080&times;1920 reel. Everything runs on this computer.</p>
<div class="grid">
<form class="card" id="f">
  <label>Speech video <span class="hint">any size; screen recordings are cropped to the picture</span></label><input type="file" name="video" accept="video/*" required>
  <label>Song <span class="hint">mp3, wav, m4a or a video with audio</span></label><input type="file" name="song" accept="audio/*,video/*" required>
  <label>Logo end card <span class="hint">optional, 1080&times;1920; plain white if empty</span></label><input type="file" name="logo" accept="image/*">
  <div class="toggle"><input type="checkbox" id="broll" name="broll"><label for="broll" style="margin:0">B-roll from Pixabay</label></div>
  <div class="hint" id="brollhint"></div>
  <details><summary>Soundbite override (seconds in the raw video)</summary>
   <div class="row"><div><label>Start</label><input type="number" step="0.01" min="0" name="start" id="start" placeholder="auto"></div>
   <div><label>End</label><input type="number" step="0.01" min="0" name="end" id="end" placeholder="auto"></div></div></details>
  <div style="margin-top:16px;display:flex;gap:10px"><button id="go" type="submit">Generate reel</button>
  <button id="again" type="button" class="sec hidden">Regenerate with these settings</button></div>
</form>
<div class="card" id="out">
  <div id="idle" class="kv">Your reel will appear here. A 15 s reel takes a few minutes.</div>
  <div id="prog" class="hidden"><div><b id="pct">0%</b> <span id="stage"></span></div><div class="bar"><i id="barfill"></i></div>
    <details><summary>Log</summary><pre id="log"></pre></details></div>
  <div id="res" class="hidden"><video id="vid" controls playsinline></video>
    <div style="margin:10px 0;display:flex;gap:10px;align-items:center"><a id="dl"><button type="button">Download MP4</button></a><span class="kv" id="meta"></span></div>
    <div class="kv" id="bite"></div><div class="chips" id="caps"></div></div>
  <div id="error" class="err hidden"></div>
</div></div>
<div class="card hidden" id="tx" style="margin-top:16px"><b>Transcript</b> <span class="hint">pick a different soundbite, then Regenerate</span><div id="sents"></div></div>
</main>
<script>
const BROLL_OK={{BROLL_OK}};const $=id=>document.getElementById(id);let job=null,last=null;
if(!BROLL_OK){$('broll').disabled=true;$('brollhint').textContent='Off: set PIXABAY_API_KEY before starting the app to enable it.';}
function show(id,on){$(id).classList.toggle('hidden',!on)}
async function start(url,opts){show('idle',false);show('res',false);show('error',false);show('prog',true);$('go').disabled=true;$('again').disabled=true;
  const r=await fetch(url,opts);const j=await r.json();if(!r.ok){fail(j.error||'upload failed');return}job=j.id;poll()}
function fail(m){$('error').textContent=m;show('error',true);show('prog',false);$('go').disabled=false;$('again').disabled=false}
$('f').onsubmit=e=>{e.preventDefault();const fd=new FormData($('f'));fd.set('broll',$('broll').checked?'1':'0');$('stage').textContent='uploading';start('/api/jobs',{method:'POST',body:fd})};
$('again').onclick=()=>start('/api/jobs/'+last+'/rerun',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({start:$('start').value,end:$('end').value,broll:$('broll').checked})});
async function poll(){const r=await fetch('/api/jobs/'+job);const j=await r.json();
  const p=Math.round(j.progress*100);$('pct').textContent=p+'%';$('barfill').style.width=p+'%';
  $('stage').textContent=j.status==='queued'?('waiting for '+j.ahead+' job(s) ahead'):j.stage;$('log').textContent=j.log.join('\n');
  if(j.status==='done')return done(j);if(j.status==='error')return fail(j.error);setTimeout(poll,1000)}
function fmt(t){return t.toFixed(2)+'s'}
function done(j){last=j.id;show('prog',false);show('res',true);$('go').disabled=false;$('again').disabled=false;show('again',true);
  const r=j.result;$('vid').src='/api/jobs/'+j.id+'/video?t='+Date.now();$('dl').href='/api/jobs/'+j.id+'/video?dl=1';
  $('meta').textContent=r.total.toFixed(1)+' s reel · music '+r.levels.music_below_speech_db+' dB under speech, drop +'+r.levels.drop_lift_db+' dB';
  $('bite').textContent='Soundbite '+fmt(r.s0)+'–'+fmt(r.s1)+' · close-up at '+fmt(r.scut)+' · drop at '+fmt(r.drop)+' in the song'+(r.broll.length?' · '+r.broll.length+' B-roll clip(s)':'');
  $('caps').innerHTML='';r.captions.forEach(c=>{const s=document.createElement('span');s.textContent=c.kind+': '+c.text;$('caps').appendChild(s)});
  $('start').placeholder=r.s0;$('end').placeholder=r.s1;show('tx',true);$('sents').innerHTML='';
  r.sentences.forEach(s=>{const d=document.createElement('div');d.className='sent'+(s.s>=r.s0-0.3&&s.e<=r.s1+0.3?' in':'');
    d.innerHTML='<span class="t"></span><span class="x"></span>';d.querySelector('.t').textContent=fmt(s.s)+'–'+fmt(s.e);d.querySelector('.x').textContent=s.text;
    const a=document.createElement('button');a.className='sec';a.type='button';a.textContent='start';a.onclick=()=>{$('start').value=s.s.toFixed(2);$('start').closest('details').open=true};
    const b=document.createElement('button');b.className='sec';b.type='button';b.textContent='end';b.onclick=()=>{$('end').value=s.e.toFixed(2);$('end').closest('details').open=true};
    d.append(a,b);$('sents').appendChild(d)})}
</script></body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=7860)
    a = ap.parse_args()
    pipeline.check_setup()
    threading.Thread(target=worker, daemon=True).start()
    print(f"Reel maker: open http://{a.host if a.host != '0.0.0.0' else '127.0.0.1'}:{a.port}", flush=True)
    app.run(host=a.host, port=a.port, threaded=True)


if __name__ == "__main__":
    main()
