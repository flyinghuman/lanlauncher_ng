//! What a channel contains: the signed head, the file list and the piece hashes.

use std::path::{Path, PathBuf};

use anyhow::{Result, bail, ensure};
use iroh::{PublicKey, SecretKey, Signature};
use serde::{Deserialize, Serialize};

pub const PIECE_SIZE: u64 = 4 << 20;
const PART_SUFFIX: &str = ".part";

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct FileEntry {
    pub path: String,
    pub size: u64,
    /// BLAKE3 of every `piece_size` bytes, hex.
    pub pieces: Vec<String>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Manifest {
    pub piece_size: u64,
    pub files: Vec<FileEntry>,
}

/// Names the current manifest of a channel; only the channel key can sign it.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Head {
    pub revision: u64,
    pub manifest: String,
    pub signature: Vec<u8>,
}

/// One piece of one file.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Piece {
    pub file: usize,
    pub offset: u64,
    pub len: u64,
}

impl Head {
    fn message(channel: &PublicKey, revision: u64, manifest: &str) -> Vec<u8> {
        let mut message = b"llng-share-head-v1\0".to_vec();
        message.extend_from_slice(channel.as_bytes());
        message.extend_from_slice(&revision.to_le_bytes());
        message.extend_from_slice(manifest.as_bytes());
        message
    }

    pub fn sign(key: &SecretKey, revision: u64, manifest: String) -> Self {
        let signature = key.sign(&Self::message(&key.public(), revision, &manifest));
        Self { revision, manifest, signature: signature.to_bytes().to_vec() }
    }

    pub fn verify(&self, channel: &PublicKey) -> Result<()> {
        let bytes: [u8; 64] = self.signature.as_slice().try_into()?;
        channel.verify(
            &Self::message(channel, self.revision, &self.manifest),
            &Signature::from_bytes(&bytes),
        )?;
        Ok(())
    }
}

/// A relative path that stays inside the channel folder on Linux and Windows.
pub fn safe_path(name: &str) -> Result<PathBuf> {
    ensure!(!name.is_empty() && name.len() < 1024, "unsafe file name");
    let mut path = PathBuf::new();
    for part in name.split('/') {
        if part.is_empty()
            // Hidden names (and with them "." and "..") are reserved for local state.
            || part.starts_with('.')
            || part.ends_with(PART_SUFFIX)
            || part.ends_with(['.', ' '])
            || part.contains(['\\', ':', '*', '?', '"', '<', '>', '|'])
            || part.chars().any(char::is_control)
            || (cfg!(windows) && is_device_name(part))
        {
            bail!("unsafe file name");
        }
        path.push(part);
    }
    Ok(path)
}

/// Names Windows treats as devices, with or without an extension.
fn is_device_name(part: &str) -> bool {
    let stem = part.split('.').next().unwrap_or("").trim_end().to_ascii_uppercase();
    matches!(stem.as_str(), "CON" | "PRN" | "AUX" | "NUL")
        || matches!(stem.as_bytes(), [b'C', b'O', b'M', b'1'..=b'9'] | [b'L', b'P', b'T', b'1'..=b'9'])
}

/// Replace a small state file in one step.
pub fn write_atomic(path: &Path, data: &[u8]) -> Result<()> {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)?;
    }
    let temporary = part_path(path);
    std::fs::write(&temporary, data)?;
    std::fs::rename(temporary, path)?;
    Ok(())
}

pub fn part_path(target: &Path) -> PathBuf {
    let mut name = target.as_os_str().to_owned();
    name.push(PART_SUFFIX);
    PathBuf::from(name)
}

impl Manifest {
    pub fn parse(bytes: &[u8]) -> Result<Self> {
        let manifest: Manifest = serde_json::from_slice(bytes)?;
        ensure!(manifest.piece_size > 0 && manifest.piece_size <= 64 << 20, "bad piece size");
        for file in &manifest.files {
            safe_path(&file.path)?;
            ensure!(
                file.pieces.len() as u64 == file.size.div_ceil(manifest.piece_size),
                "piece count does not match the size of a file"
            );
        }
        Ok(manifest)
    }

    pub fn hash(bytes: &[u8]) -> String {
        blake3::hash(bytes).to_hex().to_string()
    }

    /// All pieces of the channel in the order both sides number them.
    pub fn pieces(&self) -> Vec<Piece> {
        let size = self.piece_size;
        self.files
            .iter()
            .enumerate()
            .flat_map(|(file, entry)| {
                (0..entry.pieces.len() as u64).map(move |i| Piece {
                    file,
                    offset: i * size,
                    len: size.min(entry.size - i * size),
                })
            })
            .collect()
    }

    pub fn piece_hash(&self, piece: &Piece) -> &str {
        &self.files[piece.file].pieces[(piece.offset / self.piece_size) as usize]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn head_is_bound_to_key_revision_and_manifest() {
        let key = SecretKey::generate();
        let head = Head::sign(&key, 2, "abc".into());
        assert!(head.verify(&key.public()).is_ok());
        assert!(head.verify(&SecretKey::generate().public()).is_err());
        assert!(Head { revision: 3, ..head.clone() }.verify(&key.public()).is_err());
        assert!(Head { manifest: "abd".into(), ..head }.verify(&key.public()).is_err());
    }

    #[test]
    fn unsafe_names_are_refused() {
        for name in ["", "/etc/x", "../x", "a/../b", "c:x", ".state", "a\\b", "x.part", "a//b", "trailing."] {
            assert!(safe_path(name).is_err(), "{name}");
        }
        assert_eq!(safe_path("media/cover.jpg").unwrap(), PathBuf::from("media").join("cover.jpg"));
    }

    #[test]
    fn last_piece_is_short() {
        let manifest = Manifest {
            piece_size: 4,
            files: vec![
                FileEntry { path: "a".into(), size: 9, pieces: vec![String::new(); 3] },
                FileEntry { path: "empty".into(), size: 0, pieces: vec![] },
                FileEntry { path: "b".into(), size: 4, pieces: vec![String::new()] },
            ],
        };
        let lens: Vec<_> = manifest.pieces().iter().map(|p| (p.file, p.offset, p.len)).collect();
        assert_eq!(lens, [(0, 0, 4), (0, 4, 4), (0, 8, 1), (2, 0, 4)]);
    }
}
