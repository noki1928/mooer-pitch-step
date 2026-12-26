use sharc::{NullBus, Sharc, Width};
mod dual;
fn main() {
    dual::probe(&mut load());
}
fn put(s: &mut Sharc, a: u32, x: f32) {
    s.write_dm32(a, &[x.to_bits()]).unwrap();
}
fn get(s: &Sharc, a: u32) -> f32 {
    f32::from_bits(s.read_dm32(a).unwrap())
}
fn reg(s: &mut Sharc, r: usize, x: u32) {
    s.core.pe[0].r[r] = (x as u64) << 8;
}
fn load() -> Sharc {
    let mut s = Sharc::new(266_000_000);
    let raw = std::fs::read(std::env::args().nth(1).unwrap()).unwrap();
    assert_eq!(raw.len(), 524288);
    let b: Vec<_> = raw.iter().map(|x| x.reverse_bits()).collect();
    let u = |i: usize| u32::from_le_bytes(b[i..i + 4].try_into().unwrap());
    let mut p = 0x600;
    loop {
        let (t, n, a) = (u(p), u(p + 4) as usize, u(p + 8));
        if t == 0 {
            break;
        }
        p += 12;
        if t == 3 {
            for j in 0..n {
                let i = p + j * 2;
                let v = u16::from_le_bytes([b[i], b[i + 1]]);
                s.side
                    .mem
                    .write(a + j as u32, Width::W16, v as u64)
                    .unwrap();
            }
        } else if t == 4 {
            for j in 0..n {
                s.write_dm32(a + j as u32, &[u(p + j * 4)]).unwrap();
            }
        }
        p += match t {
            1 | 2 => 0,
            3 => n.div_ceil(2) * 4,
            4 => n * 4,
            5 => n.div_ceil(2) * 12,
            6 => n * 8,
            _ => panic!(),
        };
    }
    for k in [6, 14] {
        s.core.dag.m[k] = 1;
        s.core.dag.m[k + 1] = u32::MAX;
    }
    s.core.dag.i[6] = 0xb9000;
    s.core.dag.i[7] = 0xb8ff0;
    s
}
fn run(s: &mut Sharc, from: u32, to: u32) -> u64 {
    s.core.pc = from;
    if std::env::var_os("LAB11_STEP").is_none() {
        s.breakpoints.insert(to);
        let exit = s.run(&mut NullBus, 3_000_000, None);
        s.breakpoints.remove(&to);
        assert_eq!(s.core.pc, to, "{:?}", exit);
        return exit.cycles;
    }
    let mut cycles = 0;
    while s.core.pc != to {
        let pc = s.core.pc;
        cycles += s
            .step(&mut NullBus)
            .unwrap_or_else(|e| panic!("at {pc:x}: {e:?}")) as u64;
        assert!(cycles < 3_000_000, "stalled at {pc:x}");
    }
    cycles
}
