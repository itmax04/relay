# Subagent usage report (read-only over ~/.claude/projects/**/subagents). stdlib only.
# Usage: python3 -I scripts/subagent_report.py   (edit `since` below for the window)
# Baseline 2026-11-03..17 for sdlc:reviewer: 56 runs, 811 calls (14.5/run, median 12),
# Opus 393 calls (48%), 18 of 56 runs with Opus, $35.18 (Opus+Sonnet only; Fable/Haiku unpriced).
# Prices: Opus 5.5 $4/$5/$0.20/$20 per MTok (input/5-min write/read/output), Sonnet half.
import json,glob,os,sys,statistics as st,collections
root=os.path.expanduser("~/.claude/projects")
since=float(__import__("datetime").datetime(2026,11,3).timestamp())
P={"opus":(4,5,.2,20),"sonnet":(2,2.5,.1,10)}
def fam(m):
    m=m or ""
    return "opus" if "opus" in m else "sonnet" if "sonnet" in m else "haiku" if "haiku" in m else "other:"+m
def cost(f,u):
    p=P.get(f)
    if not p: return 0
    return (u.get("input_tokens",0)*p[0]+u.get("cache_creation_input_tokens",0)*p[1]+u.get("cache_read_input_tokens",0)*p[2]+u.get("output_tokens",0)*p[3])/1e6
runs=[]
for mf in glob.glob(root+"/**/subagents/*.meta.json",recursive=True):
    if os.path.getmtime(mf)<since: continue
    meta=json.load(open(mf)); jf=mf[:-10]+".jsonl"
    if not os.path.exists(jf): continue
    seen=set(); calls=collections.Counter(); c=collections.Counter(); newtok=0
    for l in open(jf):
        try:d=json.loads(l)
        except: continue
        m=d.get("message") or {}
        if d.get("type")!="assistant" or "usage" not in m: continue
        k=(m.get("id"),d.get("requestId"))
        if k in seen: continue
        seen.add(k); f=fam(m.get("model")); calls[f]+=1; c[f]+=cost(f,m["usage"])
    runs.append((meta.get("agentType"),calls,c,meta))
by=collections.defaultdict(list)
for r in runs: by[r[0]].append(r)
def rep(name,rs):
    n=len(rs); tc=sum(sum(r[1].values()) for r in rs); oc=sum(r[1]["opus"] for r in rs)
    cost_=sum(sum(r[2].values()) for r in rs)
    perrun=[sum(r[1].values()) for r in rs]
    opusruns=sum(1 for r in rs if r[1]["opus"]>0)
    print(f"{name}: runs={n} calls={tc} calls/run mean={tc/n:.1f} median={st.median(perrun)} opus_calls={oc} ({100*oc/tc:.0f}%) runs_with_opus={opusruns} ({100*opusruns/n:.0f}%) cost=${cost_:.2f} per_run=${cost_/n:.2f}")
    fm=collections.Counter()
    for r in rs: fm.update(r[1])
    print("  calls by model:",dict(fm))
for a,rs in sorted(by.items(),key=lambda x:-len(x[1])): rep(a,rs)
rev=by["sdlc:reviewer"]
print("reviewer meta model/effort:",collections.Counter((r[3].get("model"),r[3].get("effort"),r[3].get("pickedEffortModel")) for r in rev))
print("max/min calls:",max(sum(r[1].values()) for r in rev),min(sum(r[1].values()) for r in rev))
