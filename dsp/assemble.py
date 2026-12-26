"""VISA overlay for the simulator only. No SPI loader or hardware entry."""
from pathlib import Path
import struct,sys,math
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from verify import baseline_image

base=0x127900
buf=0xb3294
history=[x+256 for x in (0xb256c,0xb276e,0xb2970,0xb2b72)]
words=[]
def emit(*w):words.extend(w)
def imm(r,x):emit(0xf00+r,x>>16,x&65535)
def ix(i,x):imm(16+i,x)
def fl(r,x):imm(r,struct.unpack('<I',struct.pack('<f',x))[0])
def loop(n,*body):
    # VISA hardware loops require four full-width tail instructions.
    # PASS R0 has no effect on the next iteration's live data.
    emit(0xc00+(n>>8),(n&255)<<8,len(body)+12,*body,*([0x013e,0x0002,0x1000]*4))
def align(offset):
    assert len(words)<=offset
    words.extend([1]*(offset-len(words)))
def save(name):
    data=struct.pack('<%dH'%len(words),*words)
    (root/(name+'.visa')).write_bytes(data)
    print(name,len(words),'parcels')

# Copy history from unused upper halves. No access to the DOWN window.
ix(5,buf)
for src in history:
    ix(4,src)
    loop(256,0x9990,1,0x9bb0)
# R2 = oldest sample offset supplied by the caller. Same wrap rule as stock.
ix(2,0xc26ec)
emit(0x703f,0x123f,0x0f81,0x0400,0x043e,0xa03f)
loop(1024,0xc321,0x161a,0,0x0400,0x7123,0x08bf,1,0x9390,0x043e,0xb03f,0xc522,0x9bb0)
# Slide by one block, including the first 128 fresh samples.
ix(4,buf+128)
for dst in history:
    ix(5,dst)
    loop(256,0x9990,1,0x9bb0)
# Symmetric 2048-point window (half stored by simulator in analysis table).
ix(4,buf)
ix(5,buf)
ix(3,0xb2d8a)
loop(1024,0x9990,0x9791,0xcf01,0x9bb0)
ix(3,0xb2d8a+1023)
loop(1024,0x9990,0x97d1,0xcf01,0x9bb0)
align(272)
# In-place real split: Z[k] and conj(Z[1024-k]). DC has no mirror load.
ix(0,buf)
ix(1,buf+2047)
ix(2,buf)
emit(0x9190,0x9191,0xc801,0xc111,0x95b0,0x95b1)
dc,ds=math.cos(math.pi/1024),math.sin(math.pi/1024)
for r,v in [(8,dc),(9,ds),(10,dc),(11,ds),(12,.5)]:
    fl(r,v)
loop(255,0x9190,0x9191,0x93d3,0x93d2,
     0xc240,0xc842,0xc251,0xc953,0xc261,0xc863,0xc272,0xc970,
     0xc2d6,0xcfD8,0xc84d,0xc2d7,0xcfd9,0xc84d,
     0xc2d7,0xcfd8,0xc85d,0xc2d6,0xcfd9,0xc95d,
     0xcf4c,0xcf5c,0x95b4,0x95b5,
     0xc2d8,0xcfda,0xc2e9,0xcfeb,0xc9de,0xcf9a,0xcf8b,0xc898,0xc28d)
align(368)
# Clear bins 256..512, before the stock real-spectrum completion routine.
ix(5,buf+512)
emit(0xc100)
loop(257,0x9bb0,0x9bb0)
# The 1024-point inverse is sampled every second real value. Apply the
# synthesis window and compensate for the increased overlap and FFT size.
align(400)
ix(3,buf)
ix(4,0xb3c20)
emit(0xfa4,4)
fl(8,.25)
loop(512,0x9710,0x9991,0xcf01,0xcf08,0x9bb0)
align(448)
# Continuous fixed-x4 entry, isolated from the boot stream. Caller supplies
# R2 ring head, valid I6/I7 frame, both windows, and primed spectrum.
def jump(target):
    offset=target-(base+len(words))
    return [0x73e,(offset>>16)&255,offset&65535]
def call(target):
    ret=base+len(words)+6
    emit(0x1804,target>>16,target&65535,0x9ff2,0x9fc0,ret>>16,ret&65535)
def copy(src,dst):
    ix(4,src)
    ix(5,dst)
    loop(256,0x9990,1,0x9bb0)
copy(0xb256c,0xb276e)
copy(0xb2970,0xb2b72)
emit(*words[:272])
imm(4,buf)
imm(8,buf)
call(0x127362)
emit(*words[272:368])
ix(3,0xb2970)
ix(5,buf)
imm(14,256)
imm(15,buf)
emit(*jump(0x1244e9))
back_analysis=base+len(words)
imm(11,256)
fl(13,1.)
fl(15,.25)
imm(10,3000)
imm(7,(-3000)&0xffffffff)
emit(0xfa3,(-3000)&65535,0xfa2,3001)
for a,x in [(0xb328e,64),(0xb328f,0),(0xb3c1c,0)]:
    imm(0,x)
    emit(0x1100,a>>16,a&65535)
emit(*jump(0x1248cb))
back_phase=base+len(words)
emit(*words[368:400])
emit(*jump(0x124935))
back_inverse=base+len(words)
emit(0x161e,0xffff,0xf5fc)  # I5 = I6 - 2564, stock resampler scratch
emit(*words[400:448])
# Stock overlap loop multiplies by the synthesis window itself.
imm(1,512)
emit(*jump(0x124974))
def branch(pc,dest):
    delta=dest-pc
    return [0x73e,(delta>>16)&255,delta&65535]
patches={0x1244ec:[256],0x1244fa:[256],0x1244fc:[0x4380,0],0x124923:[256]}
# Use unity in place of the second window multiplier in the copied block.
assert words[-6-48+16]==0xcf01
words[-6-48+16]=1
# Relocate private copies of the hot paths. Nothing overwrites the original
# analysis or DOWN code. Rebase delayed call returns and cross-range jumps.
from verify import off,REV,sha
image=baseline_image('09')
assert sha(image)=='fa841adda7fa604a4ee9310aae3252e7881817392680fc90fc1221f591c8516f'
raw=image.translate(REV)
locations={}
for lo,hi in [(0x1244e9,0x124522),(0x1248cb,0x124933),(0x124935,0x124954),
              (0x124974,0x1249d5),(0x124b83,0x124b9a)]:
    if lo==0x124b83:emit(1,1,1)
    for pc in range(lo,hi):
        locations[pc]=base+len(words)
        emit(struct.unpack_from('<H',raw,off(pc))[0])
def replace(pc,seq):
    i=pc-base
    words[i:i+len(seq)]=seq
for pc,seq in patches.items():
    if len(seq)!=3:replace(locations[pc],seq)
for pc,to in [(0x12451f,back_analysis),(0x124930,back_phase),(0x124951,back_inverse)]:
    replace(locations[pc],branch(locations[pc],to))
for old in (0x1244f0,0x124504,0x124512,0x124919,0x12493d,0x12494a):
    ret=locations[old]+6
    replace(ret-1,[ret>>16,ret&65535])
for old,to in [(0x12490e,0x124b90),(0x124b97,0x124911),(0x1249a9,0x124b83),
               (0x124b8d,0x1249ac),(0x1249cc,0x1248cb)]:
    seq=branch(locations[old],locations[to])
    if old==0x1249cc:seq[0]=0x0710;seq[1]|=0x400
    replace(locations[old],seq)
for i in range(448,1024):
    if words[i]==0x73e:
        dest=base+i+((words[i+1]<<16|words[i+2])-(1<<24))
        if dest in locations:replace(base+i,branch(base+i,locations[dest]))
end=locations[0x1249d4]+1
assert end+3==locations[0x124b83]
align(1344)
# Exit through the native window generator and DSP state reset, with the
# processing task stopped. The real ISR handoff is not simulated.
imm(4,0xb2d8a)
imm(8,1)
imm(12,1024)
call(0x1277be)
call(0x124706)
emit(0x1125,0xb,0x328e)
imm(4,buf)
imm(8,0)
imm(12,2048)
call(0x127012)
align(1392)
# Enter x4 after stopping DOWN. Use IFFT scratch for the full symmetric window.
call(0x124706)
imm(4,buf)
imm(8,1)
imm(12,2048)
call(0x1277be)
ix(4,buf)
ix(5,0xb2d8a)
fl(1,.125)
fl(2,.8)
loop(1024,0x9990,0xc801,0xcf02,0x9bb0)
imm(4,0xb3c20)
imm(8,1)
imm(12,512)
call(0x1277be)
align(1472)
assert base+len(words)<=0x128000
(root/'entry.txt').write_text(f'{end}\n')
save('lab11')
