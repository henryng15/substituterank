"""SubstituteRank B5 full run (one λ₁) on a free Kaggle T4 session (docs/plans/B5_CLEAN_LABEL_PLAN.md, step 4).

Modelled on ../s6-opening-timing/kaggle_session.py. Fill the placeholders (sed) before `kaggle kernels push`:
  __SESSION__    a session tag, e.g. l1-03-s1
  __L1__         0.3 or 1.0: picks run `b5-full-l1-<L1>` of configs/teacher_b5_full.yaml
  __PRECISION__  bf16 (as frozen B4; T4 has no native bf16, so it is emulated) or fp32
Kernel inputs (kernel-metadata.json):
  - code dataset: repo.bundle (git bundle of the commit to run, branch main) and requirements.txt
  - artifact dataset:
      models/models/deberta-v3-base-pretrained/                 the base encoder (B5 starts from it, like B4)
      processed/data/processed/{examples,products}.parquet, splits/, data_quality.json,
                               constraint_training/clean-v1.jsonl   the clean-label hand-off
      seed/experiments/frozen-openings.jsonl, the pilot run's run.json (train.pilot_run_id path) and the
                       `clean_labels build` run folder (its run.json names the hand-off and hashes)
  - optional kernel source: this kernel's previous session (its state/experiments), to resume a cut run
The plan is resolved and checked with teacher_runs.plan_configs (every E04 rule, the REQ-37 choices) and the one
run is trained with train_reranker, which resumes from the last checkpoint. experiments/ is copied to
/kaggle/working every 5 minutes; the kept model is copied there at the end.
"""
import glob, os, shutil, subprocess, threading, time

SESSION = "__SESSION__"
L1 = "__L1__"
PRECISION = "__PRECISION__"
PLAN = "configs/teacher_b5_full.yaml"
R, OUT, KIT = "/root/substituterank", "/kaggle/working", "/root/kit"
RUN_CFG = f"/root/b5-full-l1-{L1}.yaml"       # outside the repo: the run record keeps git_dirty false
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
for sub in ["models/models", "processed/data"]:
    sh(f"cp -rs {art}/{sub} {R}/")       # real folders of symlinked files: models/ stays writable
sh(f"mkdir -p {R}/experiments && cp -r {art}/seed/experiments/. {R}/experiments/")
prev = find("state/experiments")      # the previous session's experiments/, if any
if prev:
    sh(f"cp -r {prev}/. {R}/experiments/")
sh("pip install -q uv")
sh(f"cd {R} && uv venv -q -p 3.12 .venv && uv pip install -q -p .venv -r {KIT}/requirements.txt "
   f"&& uv pip install -q -p .venv --no-deps -e .")
sh(f"cd {R} && .venv/bin/python -c \"import torch;print(torch.__version__, torch.cuda.is_available() and torch.cuda.get_device_name(0))\"")

resolve = f"""
import yaml
from substituterank.common.config import load_config
from substituterank.training.teacher_runs import plan_configs
cfg = next(c for name, _, c in plan_configs(load_config('{PLAN}')) if name == 'b5-full-l1-{L1}')
cfg['compute']['precision'] = '{PRECISION}'
open('{RUN_CFG}', 'w').write(yaml.safe_dump(cfg, sort_keys=False))
print('resolved', cfg['run_tag'], cfg['loss'], cfg['compute'])
"""
open("/root/resolve.py", "w").write(resolve)
sh(f"cd {R} && .venv/bin/python /root/resolve.py")
sh(f"cd {R} && git status --porcelain | head")

# a cut session leaves a run folder with checkpoints and no finished record: resume the latest one
runs = sorted(glob.glob(f"{R}/experiments/*-reranker-teacher-esci-rank-constraint-full-b5-full-l1-{L1}-s13"))
def unfinished(d):
    return not os.path.exists(f"{d}/run.json") or '"outcome": "failed"' in open(f"{d}/run.json").read()


resume = next((d for d in reversed(runs) if glob.glob(f"{d}/checkpoints/step-*") and unfinished(d)), None)

stop = threading.Event()


def sync():
    while not stop.wait(300):
        subprocess.run(f"mkdir -p {OUT}/state && cp -ru {R}/experiments {OUT}/state/", shell=True)


threading.Thread(target=sync, daemon=True).start()
cmd = (f"cd {R} && .venv/bin/python -m substituterank.training.train_reranker --config {RUN_CFG} --device cuda"
       + (f" --resume {os.path.relpath(resume, R)}" if resume else ""))
rc = sh(f"{cmd} > {OUT}/b5-{SESSION}.log 2>&1", check=False).returncode
sh(f"grep -v -i 'Loading weights' {OUT}/b5-{SESSION}.log | tail -20", check=False)
stop.set()
sh(f"mkdir -p {OUT}/state && cp -ru {R}/experiments {OUT}/state/")
suffix = {"0.3": "03", "1.0": "10"}[L1]
model = f"{R}/models/teacher-b5-deberta-v3-base-full-l1-{suffix}"
if os.path.isdir(model):
    sh(f"mkdir -p {OUT}/models && cp -rL {model} {OUT}/models/")
sh(f"cd {R} && uv pip freeze -p .venv > {OUT}/pip-freeze-{SESSION}.txt", check=False)
print(f"session {SESSION} done in {time.time() - t_start:.0f} s, rc {rc}", flush=True)
