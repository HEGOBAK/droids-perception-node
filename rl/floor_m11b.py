import sys,numpy as np
sys.path.insert(0,'/Users/master/Desktop/Projects/Droids/rl'); sys.path.insert(0,'.')
from gate import *
from sim import TRAIN
nop=dict(TRAIN,backlash=(0.0,0.0),deadband=(0.0,0.0))
for kind in ['sine0.25','random']:
    B=[base(kind,300000+i,TRAIN)[0] for i in range(30)]; F=[base(kind,300000+i,nop)[0] for i in range(30)]
    print(kind,'PRED rig',round(np.mean(B),2),'PRED with no play/deadband (floor, latency only)',round(np.mean(F),2))
