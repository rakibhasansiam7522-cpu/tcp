from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse
import os, zipfile, subprocess, threading, time, requests, uuid

app = FastAPI()

ZIP_FILE = "owntcp2.zip"
BASE_RUNTIME = ".runtime"

USERS = {}  # session_id -> data


# ---------------- UTIL ----------------
def now():
    return time.strftime("%H:%M:%S")

def get_user(req: Request):
    sid = req.cookies.get("sid")
    if not sid or sid not in USERS:
        sid = str(uuid.uuid4())
        USERS[sid] = {
            "uid": "",
            "password": "",
            "process": None,
            "logs": [],
            "dir": os.path.join(BASE_RUNTIME, sid)
        }
        os.makedirs(USERS[sid]["dir"], exist_ok=True)
    return sid, USERS[sid]

def log(user, msg):
    user["logs"].append(f"[{now()}] {msg}")
    if len(user["logs"]) > 500:
        user["logs"].pop(0)

# ---------------- BOT CONTROL ----------------
def extract_bot(user):
    bot_dir = os.path.join(user["dir"], "bot")
    if not os.path.exists(bot_dir):
        os.makedirs(bot_dir, exist_ok=True)
        with zipfile.ZipFile(ZIP_FILE, "r") as z:
            z.extractall(bot_dir)
        log(user, "Bot extracted")

def inject_creds(user):
    path = os.path.join(user["dir"], "bot", "diablo.txt")
    if os.path.exists(path):
        with open(path, "r") as f:
            data = f.read()
        data = data.replace("uid=uid_here", f"uid={user['uid']}")
        data = data.replace("password=pass_here", f"password={user['password']}")
        with open(path, "w") as f:
            f.write(data)
        log(user, "Credentials injected")

def run_bot(user):
    try:
        extract_bot(user)
        inject_creds(user)
        log(user, "Bot starting...")
        p = subprocess.Popen(
            ["python", "main.py"],
            cwd=os.path.join(user["dir"], "bot"),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True
        )
        user["process"] = p
        for line in p.stdout:
            log(user, line.strip())
    except Exception as e:
        log(user, f"ERROR: {e}")

def stop_bot(user):
    p = user["process"]
    if p and p.poll() is None:
        p.terminate()
        user["process"] = None
        log(user, "Bot stopped")

# ---------------- UI ----------------
@app.get("/", response_class=HTMLResponse)
def ui(req: Request):
    sid, _ = get_user(req)
    html = """
<!DOCTYPE html>
<html>
<head>
<title>Premium Bot Panel</title>
<style>
body{margin:0;background:#020617;color:#e5e7eb;font-family:system-ui}
.container{max-width:1100px;margin:auto;padding:20px}
.card{background:#0f172a;border-radius:16px;padding:16px;margin-bottom:16px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}
button{padding:10px;width:100%;border:none;border-radius:12px;background:#38bdf8;color:#000;font-weight:600;cursor:pointer}
input{width:100%;padding:10px;margin-bottom:10px;border-radius:10px;border:none;background:#020617;color:#fff}
.logs{background:#000;color:#22c55e;height:260px;overflow:auto;padding:12px;border-radius:12px;font-family:monospace}
.badge{font-size:12px;opacity:.7}
</style>
</head>
<body>
<div class="container">
<h2>⚡ Premium Multi-User Bot Panel</h2>

<div class="grid">

<div class="card">
<h3>🔐 Credentials</h3>
<input id="uid" placeholder="UID">
<input id="pass" placeholder="Password">
<button onclick="save()">Save</button>
<button onclick="clearCred()">Delete</button>
<div id="credres" class="badge"></div>
</div>

<div class="card">
<h3>🤖 Bot Control</h3>
<button onclick="start()">Start</button>
<button onclick="stop()">Stop</button>
<button onclick="restart()">Restart</button>
<div id="status" class="badge"></div>
</div>

<div class="card">
<h3>👤 Guest</h3>
<input id="gname" placeholder="Name">
<input id="greg" placeholder="Region">
<button onclick="guest()">Create</button>
<div id="guestres" class="badge"></div>
</div>

<div class="card">
<h3>➕ Friend</h3>
<input id="fuid" placeholder="Guest UID">
<input id="fpass" placeholder="Guest Password">
<input id="tuid" placeholder="Target UID">
<button onclick="friend()">Add</button>
<div id="friendres" class="badge"></div>
</div>

</div>

<div class="card">
<h3>📜 Live Logs</h3>
<div id="logs" class="logs">Loading...</div>
</div>

</div>

<script>
async function save(){
 let r = await fetch('/cred',{method:'POST',body:new URLSearchParams({uid:uid.value,password:pass.value})});
 credres.innerText = JSON.stringify(await r.json());
}
async function clearCred(){
 let r = await fetch('/cred',{method:'DELETE'});
 credres.innerText = JSON.stringify(await r.json());
}
async function start(){ status.innerText = JSON.stringify(await (await fetch('/start')).json()); }
async function stop(){ status.innerText = JSON.stringify(await (await fetch('/stop')).json()); }
async function restart(){ status.innerText = JSON.stringify(await (await fetch('/restart')).json()); }
async function guest(){
 let r = await fetch('/guest',{method:'POST',body:new URLSearchParams({name:gname.value,region:greg.value})});
 guestres.innerText = JSON.stringify(await r.json());
}
async function friend(){
 let r = await fetch('/friend',{method:'POST',body:new URLSearchParams({uid:fuid.value,password:fpass.value,target:tuid.value})});
 friendres.innerText = JSON.stringify(await r.json());
}
async function logs(){
 let r = await fetch('/logs'); let d = await r.json();
 logsDiv.innerText = d.join('\\n');
 logsDiv.scrollTop = logsDiv.scrollHeight;
}
const logsDiv=document.getElementById('logs');
setInterval(logs,2000);
logs();
</script>
</body>
</html>
"""
    res = HTMLResponse(html)
    res.set_cookie("sid", sid)
    return res

# ---------------- API ----------------
@app.post("/cred")
def save_cred(req: Request, uid: str = Form(...), password: str = Form(...)):
    _, u = get_user(req)
    u["uid"], u["password"] = uid, password
    return {"saved": True, "uid": uid}

@app.delete("/cred")
def del_cred(req: Request):
    _, u = get_user(req)
    u["uid"] = u["password"] = ""
    return {"deleted": True}

@app.get("/start")
def start(req: Request):
    _, u = get_user(req)
    if u["process"] and u["process"].poll() is None:
        return {"status": "already running"}
    threading.Thread(target=run_bot, args=(u,), daemon=True).start()
    return {"status": "started"}

@app.get("/stop")
def stop(req: Request):
    _, u = get_user(req)
    stop_bot(u)
    return {"status": "stopped"}

@app.get("/restart")
def restart(req: Request):
    _, u = get_user(req)
    stop_bot(u)
    threading.Thread(target=run_bot, args=(u,), daemon=True).start()
    return {"status": "restarted"}

@app.post("/guest")
def guest(req: Request, name: str = Form(...), region: str = Form(...)):
    _, u = get_user(req)
    r = requests.get(f"https://diablo-guest-api.vercel.app/gen?name={name}&count=1&region={region.upper()}").json()
    return r["accounts"][0]

@app.post("/friend")
def friend(req: Request, uid: str = Form(...), password: str = Form(...), target: str = Form(...)):
    r = requests.get(
        f"https://danger-friend-manager.vercel.app/adding_friend?uid={uid}&password={password}&friend_uid={target}"
    ).json()
    return r

@app.get("/logs")
def logs(req: Request):
    _, u = get_user(req)
    return JSONResponse(u["logs"])

# ---------------- RUN ----------------
if __name__ == "__main__":
    import uvicorn
    os.makedirs(BASE_RUNTIME, exist_ok=True)
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
