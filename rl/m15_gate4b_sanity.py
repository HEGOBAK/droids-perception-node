import json, numpy as np, m15_pred as m, m15_gate1b as g
from baselines import PIPred, TUNED
base = json.load(open("m15_gate3a_params.json"))["G_cal"]["cfg"]
import m15_gate4a as a
for kind in ("random", "sine0.25"):
    for s in (900000, 900001, 900002):
        r0 = a.episode(("A", kind, s, base)); r1 = m.run(kind, s, base, lambda c: m.ABG(**c))
        print(kind, s, round(r0, 4), round(r1, 4))
