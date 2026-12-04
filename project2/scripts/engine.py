"""Run in the fresh suite directory created by run.sh."""
import csv
import difflib
import json
import os
import shutil
import socket
import statistics as st
import subprocess
import sys
import time
import threading
from collections import Counter
from pathlib import Path

SLOW = (1, 2)  # Stable data partitions; Zenoh connection IDs change on launch.
SEEDS = range(42, 47)


def csvfile(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def instrument(src):
    shutil.copytree("upstream/src", src)
    p = src/"flexfl/fl_algos/DecentralizedAsync.py"
    original = p.read_text()
    s = original
    def insert(old, new):
        nonlocal s
        if s.count(old) != 1:
            raise ValueError(old)
        s = s.replace(old, new)
    insert("import time", "import time\nimport os")
    insert("        self.iteration = 0", """        self.version = 0
        self.serial = 0
        self.tasks = {}
        self.delay = float(os.environ.get("RESULT_DELAY", "0"))
        self.iteration = 0""")
    insert("    def setup(self):", """    def trace_assignment(self, node):
        assert node not in self.tasks
        self.serial += 1
        self.tasks[node] = (self.serial, self.version)
        Logger.log("assignment", task=self.serial, worker=node, sent=self.version)

    def setup(self):""")
    insert("        self.working = set(pool)", "        for node in pool:\n            self.trace_assignment(node)\n        self.working = set(pool)")
    insert("    def on_worker_disconnect", "        self.trace_assignment(new_worker)\n\n    def on_worker_disconnect")
    insert("        Logger.log(Logger.WORKING_END)", """        Logger.log(Logger.WORKING_END)
        if self.delay:
            time.sleep(self.delay)""")
    insert("        self.working.discard(sender_id)", """        task, sent = self.tasks.pop(sender_id)
        Logger.log("result_received", task=task, worker=sender_id, sent=sent, current=self.version)
        self.working.discard(sender_id)""")
    insert("        self.send_work()\n        self.handle_iteration()", """        before = self.version
        self.version += 1
        Logger.log("applied", task=task, worker=sender_id, sent=sent, before=before, after=self.version, lag=before-sent)
        self.send_work()
        self.handle_iteration()""")
    compile(s,str(p),"exec")
    p.write_text(s)
    Path("instrumentation.diff").write_text("".join(difflib.unified_diff(original.splitlines(True),s.splitlines(True))))


def read_events(p):
    return [json.loads(line) for line in p.read_text().splitlines() if line]


def trial(name, delay, seed, src, data, template, *, server_z=False, worker_z=(),
          scenario="", early=False, timeout=120, legacy_src=None, legacy_roles=()):
    if (worker_z and (not server_z or 0 in legacy_roles)) or set(worker_z) & set(legacy_roles):
        raise ValueError("Compressed workers require a decoding server")
    d = Path(name)
    d.mkdir()
    for i in range(11):
        dest=d/"data/UNSW"/f"node_{i}"
        dest.mkdir(parents=True)
        for f in (data/"UNSW"/dest.name).glob("*.npy"):
            os.link(f,dest/f.name)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    procs=[]; commands=[]
    exited=[]
    injection=None
    hold_until=None
    target=7 if early else 70
    observers=[]
    def watch(process):
        process.wait()
        exited.append(time.time())
    started=time.monotonic()
    try:
        for i, base in enumerate(template):
            cmd=list(base)
            cmd[cmd.index("--zenoh_port")+1]=str(port)
            cmd[cmd.index("--seed")+1]=str(seed)
            cmd[cmd.index("--results_folder")+1]=f"part-{i}"
            cmd.extend(["--da_penalty","0.3","--patience","11","--target_score","2"])
            if early:
                cmd[cmd.index("--target_score")+1]="-2"
            env=dict(os.environ,PYTHONPATH=str(legacy_src if i in legacy_roles else src),RESULT_DELAY=str(delay if i in SLOW else 0),
                FINAL_CODEC=str(int(server_z if i==0 else i in worker_z)), FINAL_SCENARIO=scenario)
            commands.append(dict(cmd=cmd, delay=env["RESULT_DELAY"],codec=env["FINAL_CODEC"],scenario=scenario,source=env["PYTHONPATH"]))
            with (d/f"node-{i}.log").open("wb") as log:
                procs.append(subprocess.Popen(cmd,cwd=d,env=env,stdout=log,stderr=subprocess.STDOUT))
            watcher=threading.Thread(target=watch,args=(procs[-1],))
            watcher.start()
            observers.append(watcher)
            if i==0:
                for _ in range(min(60,timeout)):
                    if procs[0].poll() is not None: raise RuntimeError(f"{d}: manager failed")
                    if subprocess.check_output(["ss","-Hltn",f"sport = :{port}"]).strip(): break
                    time.sleep(1)
                else: raise TimeoutError("manager readiness")
        while any(p.poll() is None for p in procs):
            if scenario and injection is None and (d/"ready-68.json").exists():
                try: ready=json.loads((d/"ready-68.json").read_text())
                except json.JSONDecodeError: continue
                assert ready["version"]==68 and len(ready["pending"])==2
                victim=ready["worker"]
                matches=[f for f in d.glob(f"results/*/part-*/log_{victim}.jsonl")]
                if len(matches)!=1: raise RuntimeError("Cannot map victim to process")
                partition=int(matches[0].parent.name.split("-")[-1])
                injection=dict(**ready,partition=partition,scenario=scenario,issued_at=time.time())
                (d/"injection.json").write_text(json.dumps(injection,indent=2))
                if scenario=="disconnect":
                    procs[partition].terminate()
                else:
                    hold_until=time.monotonic()+2
                (d/"allow-dispatch").touch()
            if hold_until and time.monotonic()>=hold_until:
                (d/"release-update").touch()
                (d/"release.json").write_text(json.dumps({"timestamp":time.time()}))
                hold_until=None
            if any(p.poll() not in (0,None) for p in procs):
                raise RuntimeError(f"{d}: process error; see node logs")
            if time.monotonic()-started>timeout:
                raise TimeoutError(f"{d}: exceeded {timeout}s")
            time.sleep(.15)
        if any(p.returncode for p in procs): raise RuntimeError(f"{d}: nonzero exit")
    finally:
        (d/"commands.json").write_text(json.dumps(commands,indent=2))
        for p in procs:
            if p.poll() is None: p.kill()
        for p in procs: p.wait()
        for watcher in observers: watcher.join()
    (d/"process-exits.json").write_text(json.dumps([p.returncode for p in procs]))
    elapsed=time.monotonic()-started
    if scenario and injection is None: raise RuntimeError("No verified t=68 injection")
    master,=d.glob("results/*/part-0/log_0.jsonl")
    nodes={}
    for i in range(1,11):
        f,=master.parent.parent.glob(f"part-{i}/log_*.jsonl")
        nodes[int(f.stem.split("_")[-1])]=i
    rows=read_events(master)
    sent={}; received=set(); updates=[]; vals=[]
    for r in rows:
        e=r["event"]
        if e=="assignment":
            assert r["task"] not in sent and r["sent"]==len(updates)
            sent[r["task"]]=(r["worker"],r["sent"])
        if e=="cancelled":
            assert r["task"] in sent
        if e=="result_received":
            assert sent[r["task"]]==(r["worker"],r["sent"]) and r["task"] not in received
            received.add(r["task"])
        if e=="applied":
            assert r["task"] in received and r["before"]==len(updates) and r["after"]==len(updates)+1
            updates.append(dict(**r,partition=nodes[r["worker"]]))
        if e=="epoch":
            assert len(updates)==7*r["epoch"]
            vals.append(dict(updates=len(updates),mcc=r["mcc"],loss=r["loss"]))
    assert len(vals)==target//7 and len(updates)==target and len({u["task"] for u in updates})==target
    csvfile(d/"updates.csv",updates);csvfile(d/"validation.csv",vals)
    stamps={r["event"]:r["timestamp"] for r in rows if r["event"] in ("start","end")}
    final_validation=[r['timestamp'] for r in rows if r['event']=='validation_end'][-1]
    summary=dict(final_validation=final_validation, train_to_validation_s=final_validation-stamps['start'],
                 shutdown_s=max(exited)-final_validation,name=name,seed=seed,delay=delay,mcc=vals[-1]["mcc"],loss=vals[-1]["loss"],
                 train_seconds=stamps["end"]-stamps["start"],elapsed_seconds=elapsed)
    for i in SLOW:
        lags=[u["lag"] for u in updates if u["partition"]==i]
        summary[f"count_{i}"]=len(lags)
        summary[f"lag_hist_{i}"]=json.dumps(dict(sorted(Counter(lags).items())))
    csvfile(d/"result.csv",[summary])
    print(name,f"completed, {target} updates",flush=True)
    return summary,vals
