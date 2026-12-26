"""Build an offline dual-mode image without modifying the stock UP routine."""
import struct,sys
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from verify import headers,sha,check,REV,STOCK

stock=(here.parent/'stock.bin').read_bytes()
from integrate import result as lab
check(sha(stock)==STOCK and sha(lab)=='de4e49ea0229ffda2d9ae9adc8dc1af578771cf4803f242b5a155fb25d6ea277','input')
S,L=stock.translate(REV),lab.translate(REV)
def offset(pc):
    p,t,n,a=next(r for r in headers(lab) if r[1]==3 and r[3]<=pc<r[3]+r[2])
    return p+12+2*(pc-a)
def jump(pc,target,op=0x73e,db=0):
    delta=target-pc
    check(-2**23<=delta<2**23,'branch')
    return [op,db|((delta>>16)&255),delta&65535]
def pack(seq):return struct.pack('<%dH'%len(seq),*seq)
def call(pc,target):
    ret=pc+6
    return [0x1804,target>>16,target&65535,0x9ff2,0x9fc0,ret>>16,ret&65535]

def build():
    # Keep Lab11 analysis and reset hooks. Restore all stock constants and
    # the complete original UP handler including its original PC addresses.
    b=bytearray(L)
    b[0x17ac:0x1bb8]=S[0x17ac:0x1bb8]
    lo,hi=0x124853,0x124bc8
    b[offset(lo):offset(hi)]=S[offset(lo):offset(hi)]
    start=headers(lab)[-1][0]
    extra=0x127e64
    delta=extra-lo
    table=0xb6400
    code=bytearray(L[offset(lo):offset(hi)])
    def write(pc,seq):
        x=pack(seq)
        if pc>=extra:
            i=(pc-extra)*2
            check(i+len(x)<=len(code),'copy bounds')
            code[i:i+len(x)]=x
        else:
            i=offset(pc)
            b[i:i+len(x)]=x
    # Relocation sites decoded from the SHA-pinned Lab11 VISA listing.
    for pc in (0x124919,0x12493d,0x12494a,0x12495e,0x124a45,
               0x124a69,0x124a76,0x124a8a,0x124ba0):
        hi16,lo16=struct.unpack_from('<HH',L,offset(pc)+2)
        write(pc+delta,call(pc+delta,hi16<<16|lo16))
    for pc,dest in [(0x12489a,0x127a50),(0x1248b2,0x124354),(0x1249de,0x124354)]:
        w,flags=struct.unpack_from('<HH',L,offset(pc))
        write(pc+delta,jump(pc+delta,dest,w,flags&0x400))
    for pc in (0x124968,0x124a94,0x124b6d,0x124b72):
        a=table+(0 if pc==0x124b6d else 0x82)
        write(pc+delta+1,[a>>16,a&65535])
    for pc,to in [(0x127a5b,0x124b01),(0x127a7c,0x12489d),(0x127a86,0x124b01),
                  (0x127a8e,0x124b01),(0x127aa9,0x124b01)]:
        write(pc,jump(pc,to+delta,struct.unpack_from('<H',L,offset(pc))[0]))
    # The stock switch reader writes the S&U bit (4) at C2EED before OR.
    # Route it through full-stroke UP *before* filtering and mode dispatch.
    # Preserve the physical selector separately for the custom algorithm.
    def pos():return extra+len(code)//2
    def emit(seq):code.extend(pack(seq))
    write(0x126025,jump(0x126025,pos()))
    emit([0x0f82,4,0xc3b2])
    emit(jump(pos(),pos()+5,0x720))
    emit([0x0f8b,2])
    emit([0x110b,0xc,0x2a78])
    emit(jump(pos(),0x126028))
    write(0x12790c,[0x1002,0xc,0x2eed,0x0f01,0,4])
    # Each analysis posts to both consumers. Retire the unused UP flags
    # during DOWN so that returning to UP cannot replay a stale bank.
    write(0x125eca,jump(0x125eca,pos()))
    emit([0x1125,0xb,0x2549,0x1125,0xb,0x254a])
    emit(call(pos(),0x124bc8))
    emit(jump(pos(),0x125ed1))
    write(0x125ed4,jump(0x125ed4,pos()))
    emit([0x1002,0xc,0x2eed,0x0f81,4,0xc321])
    emit(jump(pos(),pos()+13,0x700))
    emit(call(pos(),lo))
    emit(jump(pos(),0x125edb))
    emit(call(pos(),extra))
    emit(jump(pos(),0x125edb))
    if len(code)%4:emit([1])
    end=pos()
    check(end<=0x12c000,'program range')
    # Independent UP +24 table in NW RAM above the last loader allocation
    # (B63CB) and below the B8000 stack. No changes to the stock UP table.
    data=L[0x17ac:0x1bb8]
    records=struct.pack('<III',3,len(code)//2,extra)+code+struct.pack('<III',4,len(data)//4,table)+data
    tail=start+0x60c
    check(b[tail:tail+len(records)]==b'\xff'*len(records),'loader padding')
    b[start:tail+len(records)]=records+b[start:tail]
    result=bytes(b).translate(REV)
    check(len(result)==len(stock) and result[0x20000:]==stock[0x20000:],'layout')
    check(b[offset(lo):offset(hi)]==S[offset(lo):offset(hi)] and b[0x17ac:0x1bb8]==S[0x17ac:0x1bb8],'factory UP')
    check(headers(result)[-1][0]==start+len(records),'terminator')
    return result
if __name__=='__main__':
    result=build()
    check(sha(result)=='f1aa7a2b00933c0f2ef9cf20670ac0563017868888baa2d8749fb1358407f4ba','release mismatch')
    (here/'rebuilt.bin').write_bytes(result)
    print(sha(result))
