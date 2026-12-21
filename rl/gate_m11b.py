import sys,json,os,numpy as np
sys.path.insert(0,'/Users/master/Desktop/Projects/Droids/rl')
from sim import ResidualEnv, TRAIN, OOD, WIDE
from baselines import PIPred, load_pred, run_episode, rms
from to_npz import NumpyPolicy
from sim import build_rig, limit
def run(run_dir,kind,seed,ranges):
    cfg=json.load(open(run_dir+'/config.json')); cfg.pop('wide',None); pol=NumpyPolicy(run_dir+'/policy.npz')
    env=ResidualEnv(**cfg); obs,_=env.reset(options={'kind':kind,'seed':seed,'ranges':ranges})
    err=[];th=[]
    for _ in range(1000):
        obs,_,_,_,i=env.step([pol.residual(obs)/env.res_max]); err.append(i['err']); th.append(env.theta)
    return rms(np.abs(np.array(err[50:]))), float(np.abs(np.diff(th)).sum()/20.0)
def base(kind,seed,ranges):
    c=PIPred(**load_pred('pred_params.json')); rig=build_rig(kind,seed,ranges); th=0;err=[];T=[]
    for _ in range(1000):
        th=limit(c.track(rig.read()),th); rig.step(th); err.append(rig.err()); T.append(th)
    return rms(np.abs(np.array(err[50:]))), float(np.abs(np.diff(T)).sum()/20.0)
def boot(d):
    m=np.random.default_rng(0).choice(d,(5000,len(d))).mean(1); return d.mean(),np.percentile(m,2.5),np.percentile(m,97.5)
if __name__=='__main__':
    run_dir=sys.argv[1]; m=sys.argv[2] if len(sys.argv)>2 else 'rig'
    rngs={'ood':OOD,'rig':TRAIN,'held':dict(WIDE,_mode='test'),'seen':dict(WIDE,_mode='train')}[m]
    allD=[]
    for kind in ['still','sine0.25','random']:
        C=[run(run_dir,kind,300000+i,rngs) for i in range(int(os.environ.get("N","30")))]; B=[base(kind,300000+i,rngs) for i in range(int(os.environ.get("N","30")))]
        d=np.array([c[0]-b[0] for c,b in zip(C,B)]); m,lo,hi=boot(d); allD+=list(d)
        print(f"{kind:9s} B rms {np.mean([b[0] for b in B]):.2f} C rms {np.mean([c[0] for c in C]):.2f}  C-B {m:+.3f} [{lo:+.3f},{hi:+.3f}]  travel B {np.mean([b[1] for b in B]):.0f} C {np.mean([c[1] for c in C]):.0f} deg/s")
    m,lo,hi=boot(np.array(allD)); print(f"pooled C-B {m:+.3f} [{lo:+.3f},{hi:+.3f}]")
