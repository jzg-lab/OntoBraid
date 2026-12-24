use ring::rand::{SecureRandom, SystemRandom};
use std::{fmt::Write, io};
pub(crate) type Result<T> = io::Result<T>;

pub(crate) fn bad(reason: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, reason)
}
pub fn valid_id(name: &str) -> bool {
    (1..=64).contains(&name.len())
        && name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_'))
}
pub fn hex(data: &[u8]) -> String {
    let mut s = String::with_capacity(2 * data.len());
    for b in data {
        write!(s, "{b:02x}").unwrap()
    }
    s
}
pub fn random<const N: usize>() -> Result<[u8; N]> {
    let mut data = [0; N];
    SystemRandom::new()
        .fill(&mut data)
        .map_err(|_| bad("randomness unavailable"))?;
    Ok(data)
}
pub fn nonce() -> Result<String> {
    Ok(hex(&random::<16>()?))
}
