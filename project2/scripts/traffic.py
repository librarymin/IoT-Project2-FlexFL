import shutil
import difflib
from collections import Counter
from pathlib import Path

import engine


def patch(src):
    engine.instrument(src)
    shutil.copy("codec.py", src/"flexfl/update_codec.py")
    p=src/"flexfl/builtins/WorkerManager.py"
    s=p.read_text()
    def edit(old,new):
        nonlocal s
        assert s.count(old)==1, old
        s=s.replace(old,new)
    edit("from typing import", """import hashlib
import os
from flexfl.update_codec import encode, decode
from typing import""")
    edit("        self.worker_info = {}", """        self.compress_updates = os.environ.get("FINAL_CODEC") == "1"
        self.update_seq = 0
        self.worker_info = {}""")
    edit("        self.c.send(node_id, data)",'''        if self.c.id != 0 and node_id == 0 and type_ == 1:
            self.update_seq += 1
            raw = data
            if self.compress_updates:
                data = encode(raw, 1)
            self.c.send(node_id, data)
            Logger.log("update_sent", seq=self.update_seq, app=len(data)+4, compressed=data is not raw, raw_app=len(raw)+4,
                       digest=hashlib.sha256(raw).hexdigest())
            return
        self.c.send(node_id, data)''')
    for indent, dest in [(8,"node_id"),(16,"i")]:
        pad=" "*indent
        call=pad+f"self.c.send({dest}, data)"
        # The worker branch contains a nested send; match whole lines only.
        old="\n"+call+"\n"
        edit(old, old+pad+'if self.c.id == 0 and type_ == 0:\n'+pad+'    Logger.log("model_sent", app=len(data)+4)\n')
    edit("        data = self.m.decode(data)",'''        app_size = len(data)+4
        raw = decode(data) if self.c.id == 0 and self.compress_updates else data
        data = self.m.decode(raw)
        if self.c.id == 0 and data["type"] == 1:
            Logger.log("update_decoded", worker=node_id, app=app_size,
                       digest=hashlib.sha256(raw).hexdigest())''')
    compile(s,str(p),"exec");p.write_text(s)
    diff=[]
    for f in [p,src/"flexfl/fl_algos/DecentralizedAsync.py"]:
        rel=f.relative_to(src); old=Path("upstream/src")/rel
        diff.extend(difflib.unified_diff(old.read_text().splitlines(True) if old.exists() else [],f.read_text().splitlines(True),str(old),str(f)))
    Path("changes.diff").write_text("".join(diff))

def audit(name,target):
    d=Path(name)
    master,=d.glob("results/*/part-0/log_0.jsonl")
    sent={}; idx=Counter(); parts={}; decoded={}; tasks={}; order=[]
    for part in range(1,11):
        f,=master.parent.parent.glob(f"part-{part}/log_*.jsonl")
        w=int(f.stem.split("_")[-1]);parts[w]=part
        duration = None
        for e in engine.read_events(f):
            if e["event"]=="local_train_time":
                duration=e["seconds"]
            if e["event"]=="update_sent":
                key=(w,e["seq"])
                assert key not in sent
                assert duration is not None
                sent[key]=dict(worker=w,partition=part,applied=0,task=0,local_train_s=duration,**e)
                duration=None
    for e in engine.read_events(master):
        what=e["event"]
        if what=="update_decoded":
            w=e["worker"];idx[w]+=1;key=(w,idx[w]); r=sent[key]
            assert r["digest"]==e["digest"] and r["app"]==e["app"]
            assert w not in decoded
            decoded[w]=key
        elif what=="result_received":
            key=decoded.pop(e["worker"]);tasks[e["task"]]=key;sent[key]["task"]=e["task"]
        elif what=="applied":
            r=sent[tasks[e["task"]]];assert not r["applied"]
            r["applied"]=e["after"];order.append(r["partition"])
    assert not decoded and len(tasks)==len(sent)==sum(idx.values()) and len(order)==target
    rows=list(sent.values());engine.csvfile(d/"send-audit.csv",rows)
    return rows,order
