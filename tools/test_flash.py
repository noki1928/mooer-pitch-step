"""Offline protocol test. No serial port or pedal is used."""
import sys
import tempfile
from pathlib import Path
import flash

class Device:
    def __init__(self, data):
        self.data=bytearray(data)
        self.rx=bytearray()
        self.sectors=[]
        self.addr=None
        self.fail=False
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def reset_input_buffer(self):self.rx.clear()
    def read(self,n):
        b=bytes(self.rx[:n])
        del self.rx[:n]
        return b
    def readline(self):return self.read(len(self.rx))
    def write(self,b):
        if self.addr is not None:
            self.buf.extend(b)
            if len(self.buf)==4096:
                a=self.addr
                self.data[a:a+4096]=self.buf
                self.sectors.append(a)
                self.rx.extend(b'ERR_VERIFY\n' if self.fail else f'OK_SECTOR 0x{a:06X}\n'.encode())
                self.addr=None
                self.fail=False
        elif b==b'i':self.rx.extend(b'JEDEC ID: C8 40 13\n')
        elif b==b'd':self.rx.extend(b'DUMP'+len(self.data).to_bytes(4,'little')+self.data)
        else:
            assert len(b)==5 and b[:1]==b'S'
            self.addr=int.from_bytes(b[1:],'little')
            self.buf=bytearray()
        return len(b)

def run(*args):
    sys.argv=['flash.py','fake',*args]
    flash.main()

if __name__=='__main__':
    base=Path(sys.argv[1]).read_bytes()
    assert flash.digest(base) in (flash.stock,flash.lab12)
    dev=Device(base)
    flash.serial.Serial=lambda *a,**kw:dev
    flash.time.sleep=lambda n:None
    with tempfile.TemporaryDirectory() as tmp:
        flash.root=Path(tmp)
        run('backup')
        backup=next((flash.root/'backups').glob('*.bin'))
        assert not dev.sectors and backup.read_bytes()==base
        dev.fail=True
        try:run('install')
        except RuntimeError as err:assert str(err)=='sector verification'
        else:raise AssertionError('failure undetected')
        assert dev.data==base
        dev.sectors.clear()
        run('install')
        run('verify')
        assert dev.data==flash.firmware.read_bytes()
        assert sorted(dev.sectors)==flash.diff(base,dev.data)
        run('restore',str(backup))
        assert dev.data==base
        dev.data[0]^=1
        dev.sectors.clear()
        try:run('install')
        except RuntimeError as err:assert str(err)=='unrecognized U13'
        else:raise AssertionError('unrecognized chip content accepted')
        assert not dev.sectors
        print('PASS',flash.digest(base))
