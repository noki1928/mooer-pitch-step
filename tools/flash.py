"""U13 / ESP32-S3. Read twice and preserve an exact backup before writing."""
from pathlib import Path
import hashlib,struct,sys,time,serial

root=Path(__file__).resolve().parent.parent
stock='ef48fb492ef2583d063277239951e042b3a9315ef0144c20a0ebeedc178fc58b'
lab12='81f6c59759aeb5e2a9a0a80db4df2a1f8b3664e1a5aea6753eaf9512cd3ce238'
new='f1aa7a2b00933c0f2ef9cf20670ac0563017868888baa2d8749fb1358407f4ba'
firmware=root/'firmware/Mooer-Pitch-Step-Dual-Octave-v1.0-U13.bin'
size=524288
order=[0x19000,0x18000,0x17000,0x12000,0x11000,0x14000]
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def log(*args):
    print(*args,flush=True)
    with (root/'program.log').open('a') as f:print(time.strftime('%F %T'),*args,file=f)
def read_image(path,h):
    b=path.read_bytes()
    need(len(b)==size and digest(b)==h,'file hash')
    return b
def send(p,b):need(p.write(b)==len(b),'short USB write')
def dump(p):
    send(p,b'd')
    need(p.read(8)==b'DUMP'+struct.pack('<I',size),'dump header')
    b=p.read(size)
    need(len(b)==size,'short read')
    return b
def sector(p,image,addr):
    need(addr in order,'sector address')
    send(p,b'S'+struct.pack('<I',addr))
    for i in range(addr,addr+4096,256):
        send(p,image[i:i+256])
        time.sleep(.01)
    reply=p.readline().strip()
    log(repr(reply[:90]))
    need(reply==f'OK_SECTOR 0x{addr:06X}'.encode(),'sector verification')
def diff(x,y):return [a for a in range(0,size,4096) if x[a:a+4096]!=y[a:a+4096]]
def main():
    usage='flash.py PORT backup | install | restore BACKUP.bin | verify'
    need(len(sys.argv) in (3,4),usage)
    port,action=sys.argv[1:3]
    restore=action=='restore'
    need(action in ('backup','install','restore','verify') and len(sys.argv)==3+restore,usage)
    if restore:
        target=Path(sys.argv[3]).read_bytes()
        need(len(target)==size and digest(target) in (stock,lab12),'unrecognized backup')
    elif action!='backup':
        target=read_image(firmware,new)
    with serial.Serial(port,115200,timeout=20,write_timeout=3,exclusive=True) as p:
        p.dtr=False
        p.rts=False
        time.sleep(1.5)
        p.reset_input_buffer()
        send(p,b'i')
        need(p.readline().strip()==b'JEDEC ID: C8 40 13','wrong JEDEC')
        before=dump(p)
        log('before',digest(before))
        need(before==dump(p),'unstable SPI read')
        folder=root/'backups'
        folder.mkdir(exist_ok=True)
        path=folder/f'U13-{digest(before)}.bin'
        if not path.exists():
            with path.open('xb') as f:f.write(before)
        need(path.read_bytes()==before,'backup mismatch')
        log('backup',path.name)
        if action=='backup':return
        if before==target:
            log('VERIFIED 2 x 524288',digest(before))
            return
        need(action!='verify','release mismatch')
        need(digest(before) in ((new,) if restore else (stock,lab12)),'unrecognized U13')
        addresses=diff(before,target)
        need(set(addresses)<=set(order),'unexpected sectors')
        try:
            for a in (order[::-1] if restore else order):
                if a in addresses:sector(p,target,a)
            final=dump(p)
            need(final==target,'whole image mismatch')
            need(dump(p)==target,'second readback mismatch')
            log('VERIFIED 2 x 524288',digest(final))
        except Exception:
            log('Update failed. Checking whether original sectors need restoring.')
            time.sleep(5.5)
            p.reset_input_buffer()
            partial=dump(p)
            need(partial==dump(p),'unstable SPI read; keep RESET connected')
            changed=diff(before,partial)
            need(set(changed)<=set(order),'unexpected sectors; keep RESET connected')
            for a in changed:sector(p,before,a)
            need(dump(p)==before,'recovery mismatch; keep RESET connected')
            log('restored',digest(before))
            raise
if __name__=='__main__':main()
