"""SubstituteRank B-A0 on a free Kaggle T4 session (D-049).

Clones the committed repo from its git bundle (so the run record names the real commit), links the read-only
artifacts, builds the pinned env, then runs `b_a0 train` and `b_a0 evaluate` on validation P-A only.
The config is the working-tree `configs/b_a0.yaml` (compute.platform kaggle), shipped beside the bundle and kept
outside the clone so the tree stays clean. Checkpoints go to /kaggle/working/models and experiments/ is copied to
/kaggle/working every few minutes, so a session cut by the time limit keeps what it finished."""
import glob, os, shutil, subprocess, threading, time

R, OUT, KIT = "/root/substituterank", "/kaggle/working", "/root/kit"
APPROVAL = "owner (2026-12-26 delegation)"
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
shutil.copy(find("b_a0.yaml"), KIT)
art = os.path.dirname(os.path.dirname(find("processed/data")))
sh(f"cp -rs {art}/processed/data {R}/")  # B-A0 reads only data/processed (examples, products, splits)
sh("pip install -q uv")
sh(f"cd {R} && uv venv -q -p 3.12 .venv && uv pip install -q -p .venv -r {KIT}/requirements.txt "
   f"&& uv pip install -q -p .venv --no-deps -e .")
sh(f"cd {R} && .venv/bin/python -c \"import torch;print(torch.__version__, torch.cuda.is_available() and torch.cuda.get_device_name(0))\"")
sh(f"cd {R} && git status --porcelain | head")
sh("nvidia-smi --query-gpu=name,memory.total --format=csv", check=False)

stop = threading.Event()


def sync():
    while not stop.wait(300):
        subprocess.run(f"mkdir -p {OUT}/state && cp -ru {R}/experiments {OUT}/state/", shell=True)


threading.Thread(target=sync, daemon=True).start()
py = f"cd {R} && .venv/bin/python -m substituterank.evaluation.b_a0"
common = f"--config {KIT}/b_a0.yaml --device cuda --models-dir {OUT}/models --tracker none"
rc = sh(f"{py} train {common} --approved-by '{APPROVAL}' --compute-approved-by '{APPROVAL}' "
        f"> {OUT}/train.log 2>&1", check=False).returncode
sh(f"grep -v -i 'Loading weights' {OUT}/train.log | tail -30", check=False)
if rc == 0:
    rc = sh(f"{py} evaluate {common} > {OUT}/evaluate.log 2>&1", check=False).returncode
    sh(f"tail -20 {OUT}/evaluate.log", check=False)
stop.set()
sh(f"mkdir -p {OUT}/state && cp -ru {R}/experiments {OUT}/state/")
sh(f"rm -rf {OUT}/models/ce-ms-marco-minilm-l12-v2-pretrained", check=False)  # the base is public; keep only B-A0
sh(f"cd {R} && uv pip freeze -p .venv > {OUT}/pip-freeze.txt", check=False)
print(f"B-A0 session done in {time.time() - t_start:.0f} s, rc {rc}", flush=True)
