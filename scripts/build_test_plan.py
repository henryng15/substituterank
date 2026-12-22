# Regenerates docs/plans/TEST_PLAN.md from the BMAD story Verification tables. Run from the repo root: python3 scripts/build_test_plan.py
import re, glob, os, collections, tomllib
root='docs/bmad/initiative-substituterank/tickets'
epics=tomllib.load(open(f'{root}/tickets.toml','rb'))['epic']
MK=['unit','data','fixture','smoke','integration','api','gate','needs_data','slow','gpu','bench','manual']
rows_all=[]; per_epic=[]
for e in epics:
    slug=e['slug']; ed=f'{root}/{slug}'
    tp=f'{ed}/tickets/tickets.toml'
    if not os.path.exists(tp): per_epic.append((e,[])); continue
    stories=[]
    for s in tomllib.load(open(tp,'rb'))['entry']:
        files=glob.glob(f'{ed}/tickets/story-*.md')
        f=next((x for x in files if s['title'].lower()[:25] in open(x).read().lower()[:600]),None)
        rows=[]
        if f:
            txt=open(f).read()
            sec=txt.split('## Verification',1)[1] if '## Verification' in txt else ''
            sec=re.split(r'\n## ',sec,maxsplit=1)[0]
            intab=False
            for l in sec.split('\n'):
                if re.match(r'\|\s*Case',l): intab=True; continue
                if not l.startswith('|'): intab=False; continue
                if intab and not re.match(r'\|\s*:?-',l):
                    c=[x.strip() for x in l.strip('|').split('|')]
                    if len(c)>=4:
                        chk=c[-1]; marks=[m for m in MK if re.search(r'\b'+m+r'\b',re.sub(r'tests/\S+','',chk))]
                        node=re.search(r'`?(tests/[^`\s]+)`?',chk)
                        rows.append(dict(id=c[0],chk=chk,marks=marks,node=node.group(1) if node else None))
        stories.append((s,f,rows)); rows_all+=[(slug,s['id'],r) for r in rows]
    per_epic.append((e,stories))
mc=collections.Counter(m for _,_,r in rows_all for m in r['marks'])
files=collections.Counter(r['node'].split('::')[0] for _,_,r in rows_all if r['node'])
manual=sum(1 for _,_,r in rows_all if not r['node'])
out=[]
w=out.append
w('# Test Plan: SubstituteRank\n')
w('Status: TARGET_ONLY. These are test **specifications** compiled from the BMAD Refined Stories under [docs/bmad/initiative-substituterank/tickets/](../bmad/initiative-substituterank/tickets/). No test code exists yet; `bmad-build` writes each test first, then the code. Fixture values, inputs and expected outputs live in each story\'s Verification table; this file is the index. Regenerate it with `python3 scripts/build_test_plan.py` after any story changes.\n')
w('Compiled 2026-12-21.\n')
w('## 1. How tests run\n')
w('Markers come from the architecture spine (test architecture section). Default CI on CPU runs `unit`, `fixture`, `smoke`, `api` and `integration` tests on hand-made fixtures only. Cost markers gate the rest:\n')
w('| Marker | Meaning | Runs in default CI |\n|---|---|---|')
desc={'unit':'pure function, no I/O','data':'data contract, schema or leakage check','fixture':'uses a hand-made tiny fixture','smoke':'end-to-end on fixtures in seconds','integration':'several stages together','api':'FastAPI `/search`, `/health`','gate':'milestone gate or freeze check','needs_data':'needs approved ESCI/MAVE downloads','slow':'minutes or more','gpu':'needs a GPU (RunPod, D-013)','bench':'latency benchmark on the serving machine','manual':'owner check, no pytest'}
for m in MK:
    if mc.get(m) or m in desc: w(f'| `{m}` | {desc[m]} | {"yes" if m in ("unit","fixture","smoke","api","integration","data") else "no"} | ')
w(f'\nRows without a pytest node id (manual or owner checks): {manual}.\n')
w('## 2. Summary\n')
w('| Epic | Stories | Test cases |\n|---|---|---|')
tot=0
for e,st in per_epic:
    n=sum(len(r) for _,_,r in st); tot+=n
    w(f'| E0{e["id"]} {e["title"]} | {len(st)} | {n} |')
w(f'| **Total** | **{sum(len(st) for _,st in per_epic)}** | **{tot}** |\n')
w('Marker counts (a test can carry several): '+', '.join(f'`{m}` {mc[m]}' for m in MK if mc.get(m))+'.\n')
w(f'Planned test files: {len(files)}.\n')
w('## 3. Planned test files\n')
w('| File | Cases |\n|---|---|')
for fpath,n in sorted(files.items()): w(f'| `{fpath}` | {n} |')
w('\n## 4. Catalog by epic and story\n')
for e,st in per_epic:
    w(f'### E0{e["id"]} {e["title"]}\n')
    if not st: w('Not refined (stretch tier, left thin).\n'); continue
    for s,f,rows in st:
        link=os.path.relpath(f,'docs/plans') if f else None
        w(f'#### {e["id"]}.{s["id"]} {s["title"]}\n')
        if link: w(f'Story: [{os.path.basename(f)}]({link}). After: {s.get("after",[])}. Owner step: {"yes" if s.get("hitl") else "no"}.\n')
        w('| Case | Check method |\n|---|---|')
        for r in rows: w(f'| {r["id"]} | {r["chk"]} |')
        w('')
open('docs/plans/TEST_PLAN.md','w').write('\n'.join(out))
print(tot, dict(mc), len(files), manual)
for e,st in per_epic: print(e['id'], [(s['id'],len(r), bool(f)) for s,f,r in st])
