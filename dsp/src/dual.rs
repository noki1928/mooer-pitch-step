use super::{get,put,reg,run,Sharc};

// Each record: physical mode, stroke ADC, +OCT, then 128 mono samples.
// Emulate the stock mode read, analysis, synthesis and queue consumption.
// ADC sampling, interrupts and the analog signal path remain external.
pub fn probe(s:&mut Sharc) {
    let path=std::env::args().nth(2).unwrap();
    let data=std::fs::read(&path).unwrap();
    assert_eq!(data.len()%(131*4),0);
    let mut out=Vec::new();
    let mut trace=String::new();
    let set=|s:&mut Sharc,a,x|s.write_dm32(a,&[x]).unwrap();
    reg(s,8,1);
    run(s,0x125dc5,0x125dd8);
    assert!(get(s,0xb2d8a+512)>0.99);
    for (f,frame) in data.chunks_exact(131*4).enumerate() {
        let word=|i:usize|u32::from_le_bytes(frame[4*i..4*i+4].try_into().unwrap());
        let mode=word(0);
        set(s,0xb63a0,mode&1);
        set(s,0xb63a1,(mode>>2)&1);
        set(s,0xb63a2,(mode>>1)&1);
        set(s,0xb63a7,word(2));
        set(s,0xb63a6,4095);
        let mut ticks=run(s,0x12600f,0x126028);
        let routed=s.read_dm32(0xc2a78).unwrap();
        set(s,0xc2a68,word(1));
        // Execute the block-boundary part of the ISR, including the
        // original split-range filter and the actual bank-ready store.
        reg(s,9,((f%8+1)*128) as u32);
        reg(s,10,1f32.to_bits());
        reg(s,13,0);
        ticks+=run(s,0x12620b,0x126275);
        assert_eq!(s.read_dm32(0xc2a62+(f%2) as u32),Some(1));
        for j in 0..128 {
            put(s,0xc2aec+((128*f+j)%1024) as u32,f32::from_bits(word(j+3)));
        }
        ticks+=run(s,0x125e93,0x125e7f);
        assert_eq!(s.core.dag.i[7],0xb8ff0);
        let read=s.read_dm32(0xc2a66).unwrap();
        let write=s.read_dm32(0xb3c1d).unwrap();
        let idx=s.read_dm32(0xb328d).unwrap();
        let active=s.read_dm32(0xb276d).unwrap();
        let pos=get(s,0xb254d);
        assert!(read<3000 && write<3000 && idx<=128 && pos.is_finite());
        trace.push_str(&format!("{f} {mode} {routed} {pos} {idx} {active} {read} {write} {ticks}\n"));
        for j in 0..128 {
            let a=0xb4622+(read+j)%3000;
            let x=get(s,a);
            assert!(x.is_finite());
            out.extend(x.to_le_bytes());
            put(s,a,0.);
        }
        set(s,0xc2a66,(read+128)%3000);
    }
    std::fs::write(format!("{path}.out"),out).unwrap();
    std::fs::write(format!("{path}.trace"),trace).unwrap();
}
