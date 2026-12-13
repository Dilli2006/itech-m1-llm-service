"""Choose the gate on a declared development slice; keep the other cases visible in evaluation."""
import json
from pathlib import Path
from retrieval import INDEX, search

ids = [1, 3, 5, 13, 17, 19, 21, 25, 27, 29]
gold = json.loads(Path("golden.json").read_text())
scores = [(r["id"], search().retrieve(r.get("standalone",r["question"]))[0][1], bool(r["page"]))
          for r in gold if r["id"] in ids]
values = sorted({s for _,s,_ in scores})
cuts = [values[0]-.001] + [(a+b)/2 for a,b in zip(values,values[1:])] + [values[-1]+.001]
def accuracy(cut):
    return sum((s>=cut)==found for _,s,found in scores)
threshold = max(cuts,key=lambda c:(accuracy(c),-c))
(INDEX/"gate.json").write_text(json.dumps(dict(threshold=threshold,development=scores),indent=2))
print("threshold",threshold,"correct",accuracy(threshold),"/",len(ids))
