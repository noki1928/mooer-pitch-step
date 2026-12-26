"""Probe stock and Dual Octave with simulated selector reads."""
import os,struct,subprocess,tempfile
from pathlib import Path
from lab13 import here,build,check
import numpy as np
CHORDS=[(110,165,220,330),(82.41,123.47,164.81,207.65),
        (110,138.59,164.81,220),(130.81,164.81,196,261.63),
        (196,246.94,293.66,392)]

sim=os.environ.get('LAB13_SIM',here/'target/release/lab11')
factory=here.parent/'stock.bin'
new=here.parent/'firmware/Mooer-Pitch-Step-Dual-Octave-v1.0-U13.bin'
sr=36000

def probe(image,steps,src=(110.,)):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'signal'
        t=np.arange(128*len(steps))/sr
        x=sum(.025*np.cos(2*np.pi*f*t+.4*j) for j,f in enumerate(src)).astype('f')
        with path.open('wb') as out:
            for j,step in enumerate(steps):
                out.write(struct.pack('<III',*step))
                out.write(x[j*128:j*128+128].tobytes())
        p=subprocess.run([sim,image,path],capture_output=True,text=True,
                         env=dict(os.environ,LAB11_IMAGE='1',LAB13_PROBE='1'))
        if p.returncode:raise RuntimeError(p.stderr[-700:])
        for line in p.stderr.splitlines():check('own DAG' in line,line)
        trace=np.array([[float(x) for x in line.split()] for line in
                        path.with_suffix('.trace').read_text().splitlines()])
        return np.fromfile(str(path)+'.out','f'),trace

def peaks(x,n=1):
    a=abs(np.fft.rfft(x*np.hanning(len(x)),n=sr*10))
    idx=np.where((a[1:-1]>a[:-2]) & (a[1:-1]>a[2:]))[0]+1
    return np.sort(idx[np.argsort(-a[idx])[:n]])/10

def compare():
    for src in CHORDS:
        steps=[(2,0,4095)]*128
        ref,_=probe(factory,steps,src)
        check(np.sqrt(np.mean(ref*ref))>.0001,'silent stock')
        got,_=probe(new,steps,src)
        print('UP',src,'different samples vs stock:',
              np.count_nonzero(got!=ref),'stock peaks',peaks(ref[4096:],4),flush=True)
        check(np.array_equal(ref,got),'factory output mismatch')
    for mode in (1,2):
        steps=[(mode,x,4095) for x in (4095,3072,2048,1024,0,2048,4095) for _ in range(24)]
        ref,_=probe(factory,steps)
        got,_=probe(new,steps)
        print('mode',mode,'sweep max difference',max(abs(got-ref)),flush=True)
        check(np.array_equal(ref,got),'factory sweep')

def sweep():
    steps=[(4,round(4095*(1-j/8)),4095) for j in range(9) for _ in range(104)]
    got,tr=probe(new,steps)
    check(np.all(tr[:,2]==2),'wrong route')
    print('peak cycles',tr[:,-1].max())
    for j in range(9):
        end=104*(j+1)
        freq=peaks(got[128*(end-72):128*end])
        print('S&U',j,'index',tr[end-1,4],'peak',freq,'target',round(110*2**(j/4),2),flush=True)
        check(len(freq)==1 and abs(12*np.log2(freq[0]/110)-3*j)<.55,'sweep')
    for src in CHORDS:
        x,tr=probe(new,[(4,0,4095)]*160,src)
        freq=peaks(x[4096:],4)
        print('S&U',src,freq,flush=True)
        check(len(freq)==4 and max(abs(freq-4*np.array(src)))<.5,'chord')

def boundaries():
    # +OCT sweep at toe; include both sides of the old hard switch.
    stops=(0,2048,3900,3980,4010,4095,3980,0)
    modes=(4,)*len(stops)+(2,4,1,2)
    steps=[(m,0,k) for m,k in zip(modes,stops+(4095,)*4) for _ in range(90)]
    x,tr=probe(new,steps)
    for j,m in enumerate(modes):
        i=90*(j+1)
        p=peaks(x[(i-56)*128:i*128])
        target=110*2**(2*steps[i-1][2]/4095) if m==4 else (220 if m==2 else 55)
        print('selector',m,'knob',steps[i-1][2],'peak',p,'expected',round(target,2),flush=True)
        check(len(p)==1 and abs(12*np.log2(p[0]/target))<.55,'selector')
    print('selector peak cycles',tr[:,-1].max(),flush=True)
    check(tr[:,-1].max()<266000000*128/sr,'timing')

if __name__=='__main__':
    check(new.read_bytes()==build(),'rebuild')
    compare()
    sweep()
    boundaries()
