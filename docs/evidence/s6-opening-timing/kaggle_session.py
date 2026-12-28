"""SubstituteRank S6 opening on a Kaggle GPU session (D-043).

Clones the committed repo from its git bundle (so the run record names the real commit), links the read-only
artifacts, builds the pinned env, then runs `final_eval open --device cuda` for this session's systems,
resuming from the previous session's stopped run when there is one. experiments/ is copied to /kaggle/working
every few minutes, so a session cut by the time limit keeps every system it finished (DONE.json)."""
import glob, os, shutil, subprocess, sys, threading, time

SESSION = "__SESSION__"
SYSTEMS = "__SYSTEMS__"          # comma-separated, in freeze order
PROTOCOLS = "__PROTOCOLS__"      # comma-separated, or "all"
DEVICE = "__DEVICE__"            # cuda on a GPU session, cpu on a CPU session
FREEZE = "experiments/20261225-062712-eval-final-freeze-s13/freeze.json"
LEAKAGE = "experiments/20261225-062644-data-final-leakage-s13/metrics.json"
R, OUT, KIT = "/root/substituterank", "/kaggle/working", "/root/kit"
t_start = time.time()


def sh(cmd, check=True):
    print(f"+ [{time.time() - t_start:.0f}s] {cmd}", flush=True)
    return subprocess.run(cmd, shell=True, check=check)


def find(pattern):
    hits = sorted(glob.glob(f"/kaggle/input/**/{pattern}", recursive=True))
    return hits[0] if hits else None


sh(f"git clone -q -b main {find('repo.bundle')} {R}")
sh(f"cd {R} && git log --oneline -1")
os.makedirs(KIT, exist_ok=True)
shutil.copy(find("requirements.txt"), KIT)
art = os.path.dirname(os.path.dirname(find("models/models")))
for sub in ["models/models", "processed/data"] + [f"{os.path.basename(d)}/indexes" for d in glob.glob(f"{art}/idx-*")]:
    sh(f"cp -rs {art}/{sub} {R}/")
prev = find("state/experiments")  # the previous session's experiments/ (a kernel source), if any
resume = None
if prev:
    sh(f"cp -r {prev}/. {R}/experiments/")
    # each run copies in what it resumed, so the run with the most finished systems holds them all
    stopped = sorted(glob.glob(f"{R}/experiments/*-eval-final-opening-s13"),
                     key=lambda d: (len(glob.glob(f"{d}/per_query/*/DONE.json")), d))
    resume = stopped[-1] if stopped and glob.glob(f"{stopped[-1]}/per_query/*/DONE.json") else None
sh("pip install -q uv")
sh(f"cd {R} && uv venv -q -p 3.12 .venv && uv pip install -q -p .venv -r {KIT}/requirements.txt "
   f"&& uv pip install -q -p .venv --no-deps -e .")
sh(f"cd {R} && .venv/bin/python -c \"import torch;print(torch.__version__, torch.cuda.is_available() and torch.cuda.get_device_name(0))\"")
sh(f"cd {R} && git status --porcelain | head")

stop = threading.Event()


def sync():
    while not stop.wait(300):
        subprocess.run(f"mkdir -p {OUT}/state && cp -ru {R}/experiments {OUT}/state/", shell=True)


threading.Thread(target=sync, daemon=True).start()
cmd = (f"cd {R} && .venv/bin/python -m substituterank.evaluation.final_eval open --config configs/final.yaml "
       f"--freeze {FREEZE} --leakage {LEAKAGE} --frozen-evaluation --approved-by owner --device {DEVICE} "
       f"--systems {SYSTEMS}" + ("" if PROTOCOLS == "all" else f" --protocols {PROTOCOLS}") + (f" --resume {os.path.relpath(resume, R)}" if resume else ""))
rc = sh(f"{cmd} > {OUT}/open-{SESSION}.log 2>&1", check=False).returncode
sh(f"grep -v -i 'Loading weights' {OUT}/open-{SESSION}.log | tail -20", check=False)
stop.set()
sh(f"mkdir -p {OUT}/state && cp -ru {R}/experiments {OUT}/state/")
sh(f"cd {R} && uv pip freeze -p .venv > {OUT}/pip-freeze-{SESSION}.txt", check=False)
print(f"session {SESSION} done in {time.time() - t_start:.0f} s, rc {rc}", flush=True)
