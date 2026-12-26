"""Physical SPI order. Deltas contain zero-based offsets and octal bytes."""
import hashlib,struct
from pathlib import Path
here=Path(__file__).resolve().parent
STOCK='ef48fb492ef2583d063277239951e042b3a9315ef0144c20a0ebeedc178fc58b'
REV=bytes(int(f'{i:08b}'[::-1],2) for i in range(256))
def check(ok,msg):
    if not ok: raise ValueError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def off(pc):
    check(0x124354<=pc<=0x12514a,hex(pc))
    return 0x10f3c+2*(pc-0x124354)
def baseline_image(version):
    b=bytearray((here.parent/'stock.bin').read_bytes())
    check(sha(b)==STOCK,'unsupported stock image')
    for row in (here/f'base{version}.delta').read_text().splitlines():
        addr,value=row.split()
        b[int(addr)]=int(value,8)
    return bytes(b)
def headers(raw):
    b=raw.translate(REV)
    p=0x600
    out=[]
    while True:
        t,n,a=struct.unpack_from('<III',b,p)
        out.append((p,t,n,a))
        if not t: break
        p+=12+{1:0,2:0,3:(n+1)//2*4,4:n*4,5:(n+1)//2*12,6:n*8}[t]
    return out
