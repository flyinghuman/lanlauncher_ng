//! A channel folder on disk: what is there, reading pieces, publishing and receiving files.

use std::{
    collections::HashSet,
    fs::{self, File, OpenOptions},
    io::{Read, Seek, SeekFrom, Write},
    path::{Path, PathBuf},
    sync::{Arc, Mutex},
    time::Duration,
};

use anyhow::{Context, Result, ensure};
use serde::{Deserialize, Serialize};

use crate::manifest::{FileEntry, Manifest, PIECE_SIZE, Piece, part_path, safe_path};

/// The pieces of one manifest inside one folder.
pub struct Channel {
    pub manifest: Arc<Manifest>,
    pub pieces: Vec<Piece>,
    dir: PathBuf,
    have: Mutex<Vec<bool>>,
}

fn read_at(path: &Path, offset: u64, len: u64) -> Result<Vec<u8>> {
    let mut file = File::open(path)?;
    file.seek(SeekFrom::Start(offset))?;
    let mut data = vec![0; len as usize];
    file.read_exact(&mut data)?;
    Ok(data)
}

fn hash(data: &[u8]) -> String {
    blake3::hash(data).to_hex().to_string()
}

impl Channel {
    /// Describe every file below `dir` (publisher side). Returns the channel and the manifest
    /// bytes. Files unchanged since the last call (size and time) are not read again.
    pub fn publish(dir: &Path, cache: &Path, exclude: &[String]) -> Result<(Self, Vec<u8>)> {
        let known = Cache::load(cache);
        let mut files = Vec::new();
        let mut seen = Cache::default();
        for name in names(dir, exclude)? {
            let path = dir.join(safe_path(&name)?);
            let stamp = Stamp::of(&path)?;
            let entry = match known.entry(&name, stamp) {
                Some(entry) => entry.clone(),
                None => describe(&path, name)?,
            };
            seen.files.push(Cached { entry: entry.clone(), modified: stamp.modified });
            files.push(entry);
        }
        seen.save(cache)?;
        let manifest = Manifest { piece_size: PIECE_SIZE, files };
        let bytes = serde_json::to_vec(&manifest)?;
        let pieces = manifest.pieces();
        let have = Mutex::new(vec![true; pieces.len()]);
        Ok((Self { manifest: Arc::new(manifest), pieces, dir: dir.to_owned(), have }, bytes))
    }

    /// Prepare `dir` to receive a manifest: keep every piece that is already there, either from
    /// an interrupted download or unchanged from the previous version of a file. `cache` records
    /// finished files, so a complete channel is recognised without reading it.
    pub fn receive(dir: &Path, manifest: Manifest, cache: &Path) -> Result<Self> {
        let known = Cache::load(cache);
        let pieces = manifest.pieces();
        let mut have = vec![false; pieces.len()];
        for (index, entry) in manifest.files.iter().enumerate() {
            let target = dir.join(safe_path(&entry.path)?);
            let part = part_path(&target);
            let own: Vec<usize> = (0..pieces.len()).filter(|&i| pieces[i].file == index).collect();
            let matches = |path: &Path, i: usize| {
                let piece = pieces[i];
                read_at(path, piece.offset, piece.len).is_ok_and(|d| hash(&d) == manifest.piece_hash(&piece))
            };
            // The hashes of an untouched finished file are known.
            let finished = Stamp::of(&target).ok().and_then(|stamp| known.entry(&entry.path, stamp));
            let complete = match finished {
                Some(old) => old.pieces == entry.pieces && old.size == entry.size,
                None => fs::metadata(&target).is_ok_and(|m| m.len() == entry.size) && own.iter().all(|&i| matches(&target, i)),
            };
            if complete {
                own.iter().for_each(|&i| have[i] = true);
                let _ = fs::remove_file(&part);
                continue;
            }
            fs::create_dir_all(target.parent().context("file without folder")?)?;
            let resumed = part.exists();
            let file = OpenOptions::new().write(true).create(true).truncate(false).open(&part)?;
            file.set_len(entry.size)?;
            drop(file);
            for &i in &own {
                let piece = pieces[i];
                if resumed && matches(&part, i) {
                    have[i] = true;
                } else if matches(&target, i) {
                    write_at(&part, piece.offset, &read_at(&target, piece.offset, piece.len)?)?;
                    have[i] = true;
                }
            }
        }
        Ok(Self { manifest: Arc::new(manifest), pieces, dir: dir.to_owned(), have: Mutex::new(have) })
    }

    /// Bytes of the channel, and how many of them are here.
    pub fn progress(&self) -> (u64, u64) {
        let have = self.have.lock().unwrap();
        let here = self.pieces.iter().zip(have.iter()).filter(|(_, h)| **h).map(|(p, _)| p.len).sum();
        (self.pieces.iter().map(|p| p.len).sum(), here)
    }

    pub fn have(&self) -> Vec<bool> {
        self.have.lock().unwrap().clone()
    }

    pub fn missing(&self) -> Vec<usize> {
        let have = self.have.lock().unwrap();
        (0..have.len()).filter(|&i| !have[i]).collect()
    }

    /// The file positioned at a piece, and the piece's length. Pieces are passed on in small
    /// blocks so that memory stays low however many peers are served.
    pub fn reader(&self, index: usize) -> Result<(File, u64)> {
        ensure!(self.have.lock().unwrap().get(index) == Some(&true), "piece not available");
        let piece = self.pieces[index];
        let target = self.dir.join(safe_path(&self.manifest.files[piece.file].path)?);
        // While the file is incomplete, or old, the current bytes are in the part file.
        let mut file = File::open(part_path(&target)).or_else(|_| File::open(&target))?;
        file.seek(SeekFrom::Start(piece.offset))?;
        Ok((file, piece.len))
    }

    /// Store a piece as it arrives; it only counts once it matches the manifest.
    pub fn writer(self: &Arc<Self>, index: usize) -> Result<PieceWriter> {
        let piece = *self.pieces.get(index).context("no such piece")?;
        let target = self.dir.join(safe_path(&self.manifest.files[piece.file].path)?);
        let mut file = OpenOptions::new().write(true).open(part_path(&target))?;
        file.seek(SeekFrom::Start(piece.offset))?;
        Ok(PieceWriter { channel: self.clone(), index, file, hasher: blake3::Hasher::new(), left: piece.len })
    }

    /// Give complete files their real names, remove files the channel no longer has and
    /// remember what was finished.
    pub fn finish(&self, cache: &Path) -> Result<()> {
        ensure!(self.missing().is_empty(), "channel is not complete");
        let previous = Cache::load(cache);
        let mut done = Cache::default();
        let mut wanted = HashSet::new();
        for entry in &self.manifest.files {
            let target = self.dir.join(safe_path(&entry.path)?);
            let part = part_path(&target);
            if entry.size == 0 {
                fs::create_dir_all(target.parent().context("file without folder")?)?;
                fs::write(&target, b"")?;
                let _ = fs::remove_file(&part);
            } else if part.exists() {
                // Windows refuses while a peer is reading the old file; that lasts milliseconds.
                let mut tries = 0;
                while let Err(err) = fs::rename(&part, &target) {
                    tries += 1;
                    ensure!(tries < 50, "cannot replace {}: {err}", entry.path);
                    std::thread::sleep(Duration::from_millis(100));
                }
            }
            done.files.push(Cached { entry: entry.clone(), modified: Stamp::of(&target)?.modified });
            wanted.insert(entry.path.as_str());
        }
        for old in &previous.files {
            if !wanted.contains(old.entry.path.as_str()) {
                let target = self.dir.join(safe_path(&old.entry.path)?);
                let _ = fs::remove_file(part_path(&target));
                let _ = fs::remove_file(target);
            }
        }
        done.save(cache)
    }
}

/// Size and modification time: enough to tell that a file was not touched.
#[derive(Clone, Copy)]
struct Stamp {
    size: u64,
    modified: u128,
}

impl Stamp {
    fn of(path: &Path) -> Result<Self> {
        let meta = fs::metadata(path)?;
        let modified = meta.modified()?.duration_since(std::time::UNIX_EPOCH)?.as_nanos();
        Ok(Self { size: meta.len(), modified })
    }
}

#[derive(Serialize, Deserialize)]
struct Cached {
    entry: FileEntry,
    modified: u128,
}

/// The files whose piece hashes are known.
#[derive(Default, Serialize, Deserialize)]
struct Cache {
    files: Vec<Cached>,
}

impl Cache {
    fn load(path: &Path) -> Self {
        fs::read(path).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default()
    }

    fn save(&self, path: &Path) -> Result<()> {
        crate::manifest::write_atomic(path, &serde_json::to_vec(self)?)
    }

    fn entry(&self, name: &str, stamp: Stamp) -> Option<&FileEntry> {
        self.files
            .iter()
            .find(|c| c.entry.path == name && c.entry.size == stamp.size && c.modified == stamp.modified)
            .map(|c| &c.entry)
    }
}

fn describe(path: &Path, name: String) -> Result<FileEntry> {
    let mut file = File::open(path)?;
    let (mut pieces, mut size) = (Vec::new(), 0u64);
    loop {
        let mut data = Vec::new();
        (&mut file).take(PIECE_SIZE).read_to_end(&mut data)?;
        if data.is_empty() {
            return Ok(FileEntry { path: name, size, pieces });
        }
        size += data.len() as u64;
        pieces.push(hash(&data));
    }
}

/// The publishable files below `dir`, sorted, without the excluded top-level entries.
fn names(dir: &Path, exclude: &[String]) -> Result<Vec<String>> {
    let mut names = Vec::new();
    list_files(dir, "", &mut names)?;
    names.retain(|name| {
        let top = name.split('/').next().unwrap_or_default();
        !exclude.iter().any(|excluded| excluded == top)
    });
    names.sort();
    Ok(names)
}

/// Changes whenever a file below `dir` is added, removed or modified; reads no file.
pub fn folder_stamp(dir: &Path, exclude: &[String]) -> Result<String> {
    let mut hasher = blake3::Hasher::new();
    for name in names(dir, exclude)? {
        let stamp = Stamp::of(&dir.join(safe_path(&name)?))?;
        hasher.update(format!("{name}\0{}\0{}\0", stamp.size, stamp.modified).as_bytes());
    }
    Ok(hasher.finalize().to_hex().to_string())
}

pub struct PieceWriter {
    channel: Arc<Channel>,
    index: usize,
    file: File,
    hasher: blake3::Hasher,
    left: u64,
}

impl PieceWriter {
    pub fn push(&mut self, data: &[u8]) -> Result<()> {
        if data.len() as u64 > self.left {
            return Err(BadPiece.into());
        }
        self.left -= data.len() as u64;
        self.hasher.update(data);
        self.file.write_all(data)?;
        Ok(())
    }

    pub fn commit(self) -> Result<()> {
        let channel = &self.channel;
        if self.left != 0 || self.hasher.finalize().to_hex().as_str() != channel.manifest.piece_hash(&channel.pieces[self.index]) {
            return Err(BadPiece.into());
        }
        channel.have.lock().unwrap()[self.index] = true;
        Ok(())
    }
}

/// A peer sent data that is not what the publisher signed.
#[derive(Debug)]
pub struct BadPiece;

impl std::fmt::Display for BadPiece {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("piece does not match its checksum")
    }
}

impl std::error::Error for BadPiece {}

fn write_at(path: &Path, offset: u64, data: &[u8]) -> Result<()> {
    let mut file = OpenOptions::new().write(true).open(path)?;
    file.seek(SeekFrom::Start(offset))?;
    file.write_all(data)?;
    Ok(())
}

/// Regular files only; links and hidden files are not published.
fn list_files(root: &Path, prefix: &str, names: &mut Vec<String>) -> Result<()> {
    for entry in fs::read_dir(root.join(prefix))? {
        let entry = entry?;
        let name = entry.file_name().into_string().map_err(|_| anyhow::anyhow!("file name is not UTF-8"))?;
        let kind = entry.file_type()?;
        if name.starts_with('.') || kind.is_symlink() {
            continue;
        }
        let relative = if prefix.is_empty() { name } else { format!("{prefix}/{name}") };
        if kind.is_dir() {
            list_files(root, &relative, names)?;
        } else if safe_path(&relative).is_ok() {
            names.push(relative);
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn folder(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("llng-share-test-{}-{name}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    fn read(from: &Channel, index: usize) -> Vec<u8> {
        let (file, len) = from.reader(index).unwrap();
        let mut data = Vec::new();
        file.take(len).read_to_end(&mut data).unwrap();
        data
    }

    fn write(to: &Arc<Channel>, index: usize, data: &[u8]) -> Result<()> {
        let mut writer = to.writer(index)?;
        data.chunks(1000).try_for_each(|block| writer.push(block))?;
        writer.commit()
    }

    fn copy(from: &Channel, to: &Arc<Channel>) -> usize {
        let missing = to.missing();
        for &i in &missing {
            write(to, i, &read(from, i)).unwrap();
        }
        missing.len()
    }

    #[test]
    fn download_resumes_and_an_update_fetches_only_changed_pieces() {
        let (seed, leech, state) = (folder("seed"), folder("leech"), folder("state"));
        let (published, finished) = (state.join("published.json"), state.join("finished.json"));
        let mut data = vec![1u8; 2 * PIECE_SIZE as usize + 100];
        fs::create_dir(seed.join("sub")).unwrap();
        fs::write(seed.join("sub/game.bin"), &data).unwrap();
        fs::write(seed.join("old.txt"), b"old").unwrap();
        fs::write(seed.join(".hidden"), b"x").unwrap();
        fs::create_dir(seed.join("local")).unwrap();
        fs::write(seed.join("local/installed"), b"x").unwrap();
        let (first, bytes) = Channel::publish(&seed, &published, &["local".into()]).unwrap();
        let manifest = Manifest::parse(&bytes).unwrap();
        assert_eq!(manifest.files.len(), 2);

        let receive = |m: &Manifest| Arc::new(Channel::receive(&leech, m.clone(), &finished).unwrap());
        let receiver = receive(&manifest);
        write(&receiver, 1, &read(&first, 1)).unwrap();
        assert!(write(&receiver, 0, b"bad").unwrap_err().is::<BadPiece>());
        // Longer than the piece (3 bytes) is just as bad.
        assert!(write(&receiver, 0, b"too long").unwrap_err().is::<BadPiece>());
        // Interrupted and started again: the stored piece is still there.
        let receiver = receive(&manifest);
        assert_eq!(copy(&first, &receiver), receiver.pieces.len() - 1);
        receiver.finish(&finished).unwrap();
        assert_eq!(fs::read(leech.join("sub/game.bin")).unwrap(), data);

        data[PIECE_SIZE as usize + 5] = 2;
        fs::write(seed.join("sub/game.bin"), &data).unwrap();
        fs::remove_file(seed.join("old.txt")).unwrap();
        let (second, bytes) = Channel::publish(&seed, &published, &["local".into()]).unwrap();
        let next = Manifest::parse(&bytes).unwrap();
        let update = receive(&next);
        assert_eq!(copy(&second, &update), 1);
        update.finish(&finished).unwrap();
        assert_eq!(fs::read(leech.join("sub/game.bin")).unwrap(), data);
        assert!(!leech.join("old.txt").exists());
        for dir in [seed, leech, state] {
            let _ = fs::remove_dir_all(dir);
        }
    }

    #[test]
    fn an_untouched_finished_channel_is_not_read_again() {
        let (seed, leech, state) = (folder("seed2"), folder("leech2"), folder("state2"));
        let finished = state.join("finished.json");
        fs::write(seed.join("game.bin"), b"content").unwrap();
        let (first, bytes) = Channel::publish(&seed, &state.join("published.json"), &[]).unwrap();
        let manifest = Manifest::parse(&bytes).unwrap();
        let receiver = Arc::new(Channel::receive(&leech, manifest.clone(), &finished).unwrap());
        copy(&first, &receiver);
        receiver.finish(&finished).unwrap();
        // Same size and time: a second look must not notice the other bytes, because it reads none.
        let target = leech.join("game.bin");
        let modified = fs::metadata(&target).unwrap().modified().unwrap();
        fs::write(&target, b"CONTENT").unwrap();
        OpenOptions::new().write(true).open(&target).unwrap().set_modified(modified).unwrap();
        assert!(Channel::receive(&leech, manifest.clone(), &finished).unwrap().missing().is_empty());
        // Without the record the file is checked.
        assert_eq!(Channel::receive(&leech, manifest, &state.join("none")).unwrap().missing().len(), 1);
        for dir in [seed, leech, state] {
            let _ = fs::remove_dir_all(dir);
        }
    }
}
