//! Fetch the pieces of a channel from every peer that has it, in random piece order.

use std::{
    collections::{HashMap, HashSet},
    sync::{
        Arc, Mutex,
        atomic::{AtomicU64, Ordering},
    },
    time::Duration,
};

use anyhow::{Context, Result, bail};
use iroh::{EndpointAddr, EndpointId, PublicKey, endpoint::Connection};
use tokio::{sync::Semaphore, task::JoinSet, time::Instant};

use crate::{
    channel::{BadPiece, Channel},
    net::{BLOCK, Node, Pool, Request, open, peer_addr, request},
};

/// Requests in flight to one peer and in total.
const PER_PEER: usize = 4;
const IN_FLIGHT: usize = 16;
/// Without any new piece for this long the caller looks for peers and a newer revision again.
const STALL: Duration = Duration::from_secs(30);

struct Queue {
    needed: Vec<usize>,
    claimed: HashSet<usize>,
    seed: u64,
}

impl Queue {
    fn new(needed: Vec<usize>, seed: u64) -> Self {
        Self { needed, claimed: HashSet::new(), seed: seed | 1 }
    }

    fn claim(&mut self, has: &[u8]) -> Option<usize> {
        if self.needed.is_empty() {
            return None;
        }
        self.seed ^= self.seed << 13;
        self.seed ^= self.seed >> 7;
        self.seed ^= self.seed << 17;
        let start = (self.seed % self.needed.len() as u64) as usize;
        let found = (0..self.needed.len())
            .map(|step| self.needed[(start + step) % self.needed.len()])
            .find(|i| !self.claimed.contains(i) && has.get(*i) == Some(&1))?;
        self.claimed.insert(found);
        Some(found)
    }

    fn done(&mut self, index: usize) {
        self.needed.retain(|&i| i != index);
        self.claimed.remove(&index);
    }
}

/// A claimed piece goes back to the queue however its worker ends, also when it is aborted.
struct Claim {
    queue: Arc<Mutex<Queue>>,
    index: usize,
}

impl Drop for Claim {
    fn drop(&mut self) {
        self.queue.lock().unwrap().claimed.remove(&self.index);
    }
}

/// How long a peer that sent wrong data is left alone; a publisher whose files changed
/// while it served them is asked again afterwards.
const BAD_DATA_PAUSE: Duration = Duration::from_secs(300);

/// When a peer may be dialled again: ever later while it keeps failing, long after bad data.
#[derive(Default)]
pub struct Backoff {
    failed: HashMap<EndpointId, (u32, Instant)>,
}

impl Backoff {
    pub fn allowed(&self, peer: &EndpointId) -> bool {
        self.failed.get(peer).is_none_or(|(_, at)| Instant::now() >= *at)
    }

    /// A ban that ran out leaves an ordinary peer, so that later failures count again.
    fn forget_old_ban(&mut self, peer: &EndpointId) {
        if self.failed.get(peer).is_some_and(|(count, at)| *count == u32::MAX && Instant::now() >= *at) {
            self.failed.remove(peer);
        }
    }

    pub fn failed(&mut self, peer: EndpointId) {
        self.forget_old_ban(&peer);
        let entry = self.failed.entry(peer).or_insert((0, Instant::now()));
        if entry.0 != u32::MAX {
            entry.0 += 1;
            entry.1 = Instant::now() + Duration::from_secs(1 << entry.0.min(6));
        }
    }

    pub fn ban(&mut self, peer: EndpointId) {
        self.failed.insert(peer, (u32::MAX, Instant::now() + BAD_DATA_PAUSE));
    }

    pub fn succeeded(&mut self, peer: &EndpointId) {
        self.forget_old_ban(peer);
        if self.failed.get(peer).is_some_and(|(count, _)| *count != u32::MAX) {
            self.failed.remove(peer);
        }
    }
}

/// What a running download reports.
#[derive(Default)]
pub struct Progress {
    pub downloaded: AtomicU64,
    /// Peers in use, and whether each is reached directly rather than through a relay.
    pub peers: Mutex<HashMap<EndpointId, bool>>,
}

pub struct Swarm {
    pub pool: Pool,
    pub node: Node,
    pub channel: PublicKey,
    /// Hash of the manifest being fetched.
    pub manifest: String,
    pub data: Arc<Channel>,
    pub progress: Arc<Progress>,
    pub backoff: Arc<Mutex<Backoff>>,
}

impl Swarm {
    /// Returns when every piece is there; fails if nothing arrives any more.
    pub async fn download(self, seeds: Vec<EndpointAddr>) -> Result<()> {
        let id = self.pool.endpoint.id();
        let seed = u64::from_le_bytes(id.as_bytes()[..8].try_into()?) ^ u64::from(std::process::id());
        let queue = Arc::new(Mutex::new(Queue::new(self.data.missing(), seed)));
        let limit = Arc::new(Semaphore::new(IN_FLIGHT));
        let mut busy = HashSet::from([id]);
        let mut tasks: JoinSet<(EndpointId, Result<()>)> = JoinSet::new();
        let mut candidates: HashMap<EndpointId, EndpointAddr> = HashMap::new();
        candidates.extend(seeds.iter().map(|s| (s.id, s.clone())));
        let (mut received, mut last_piece) = (self.data.progress().1, Instant::now());
        let mut gossip: Option<Connection> = None;

        while !queue.lock().unwrap().needed.is_empty() {
            // Peers that dialled us.
            if let Some(shared) = self.node.channels.lock().unwrap().get(&self.channel) {
                for (id, addrs) in &shared.peers {
                    candidates.entry(*id).or_insert_with(|| peer_addr(*id, addrs));
                }
            }
            for peer in candidates.values() {
                if busy.contains(&peer.id) || !self.backoff.lock().unwrap().allowed(&peer.id) {
                    continue;
                }
                busy.insert(peer.id);
                let one = OnePeer {
                    swarm: (self.pool.clone(), self.channel, self.manifest.clone()),
                    data: self.data.clone(),
                    queue: queue.clone(),
                    limit: limit.clone(),
                    progress: self.progress.clone(),
                    node: self.node.clone(),
                };
                let peer = peer.clone();
                tasks.spawn(async move { (peer.id, one.run(peer).await) });
            }
            // Ask one reachable peer whom else it knows.
            if gossip.as_ref().is_none_or(|c| c.close_reason().is_some()) {
                let live: Vec<_> = self.progress.peers.lock().unwrap().keys().copied().collect();
                gossip = match live.first().and_then(|id| candidates.get(id)) {
                    Some(peer) => self.pool.connect(peer).await.ok(),
                    None => None,
                };
            }
            if let Some(conn) = &gossip {
                if let Ok((reply, _)) = request(conn, &Request::Peers { channel: self.channel }).await {
                    for (id, addrs) in reply.peers {
                        candidates.entry(id).or_insert_with(|| peer_addr(id, &addrs));
                    }
                }
            }
            tokio::select! {
                Some(joined) = tasks.join_next() => {
                    let (id, result) = joined?;
                    busy.remove(&id);
                    self.progress.peers.lock().unwrap().remove(&id);
                    if let Err(err) = result {
                        log!("peer {}: {err:#}", id.fmt_short());
                        let mut backoff = self.backoff.lock().unwrap();
                        if err.is::<BadPiece>() { backoff.ban(id) } else { backoff.failed(id) }
                    }
                }
                _ = tokio::time::sleep(Duration::from_millis(500)) => {}
            }
            let here = self.data.progress().1;
            if here > received {
                (received, last_piece) = (here, Instant::now());
                for id in self.progress.peers.lock().unwrap().keys() {
                    self.backoff.lock().unwrap().succeeded(id);
                }
            } else if last_piece.elapsed() > STALL {
                bail!("no_source");
            }
        }
        self.progress.peers.lock().unwrap().clear();
        tasks.shutdown().await;
        Ok(())
    }
}

struct OnePeer {
    swarm: (Pool, PublicKey, String),
    data: Arc<Channel>,
    queue: Arc<Mutex<Queue>>,
    limit: Arc<Semaphore>,
    progress: Arc<Progress>,
    node: Node,
}

impl OnePeer {
    async fn run(self, peer: EndpointAddr) -> Result<()> {
        let (pool, channel, manifest) = self.swarm;
        let id = peer.id;
        let conn = pool.connect(&peer).await?;
        if let Some(shared) = self.node.channels.lock().unwrap().get_mut(&channel) {
            shared.stat(id).conn = Some(conn.clone());
        }
        let has = Arc::new(Mutex::new(Vec::<u8>::new()));
        let mut workers: JoinSet<Result<()>> = JoinSet::new();
        {
            let (conn, has, manifest, progress) = (conn.clone(), has.clone(), manifest.clone(), self.progress.clone());
            workers.spawn(async move {
                loop {
                    let ask = Request::Have { channel, manifest: manifest.clone() };
                    // A peer that is still looking at its files does not have the revision yet.
                    if let Ok((_, bits)) = request(&conn, &ask).await {
                        *has.lock().unwrap() = bits;
                    }
                    if let Some(reason) = conn.close_reason() {
                        return Err(reason).context("connection closed");
                    }
                    let direct = conn.paths().iter().any(|path| path.is_selected() && !path.is_relay());
                    progress.peers.lock().unwrap().insert(id, direct);
                    tokio::time::sleep(Duration::from_millis(250)).await;
                }
            });
        }
        for _ in 0..PER_PEER {
            let (conn, has, data, queue, limit) = (conn.clone(), has.clone(), self.data.clone(), self.queue.clone(), self.limit.clone());
            let (manifest, progress, node) = (manifest.clone(), self.progress.clone(), self.node.clone());
            workers.spawn(async move {
                loop {
                    let permit = limit.acquire().await?;
                    let next = {
                        let mut queue = queue.lock().unwrap();
                        if queue.needed.is_empty() {
                            return Ok(());
                        }
                        queue.claim(&has.lock().unwrap())
                    };
                    let Some(index) = next else {
                        drop(permit);
                        tokio::time::sleep(Duration::from_millis(50)).await;
                        continue;
                    };
                    // Declared before the queue is locked again, so it drops after that lock.
                    let _claim = Claim { queue: queue.clone(), index };
                    let ask = Request::Piece { channel, manifest: manifest.clone(), index };
                    // A peer that sends wrong data or fails is dropped; others take the piece.
                    let result = receive(&conn, &ask, &data, index, &progress.downloaded).await;
                    if result.is_ok() {
                        let size = data.pieces.get(index).map_or(0, |piece| piece.len);
                        if let Some(shared) = node.channels.lock().unwrap().get_mut(&channel) {
                            shared.stat(id).received += size;
                        }
                    }
                    let mut queue = queue.lock().unwrap();
                    match result {
                        Ok(()) => queue.done(index),
                        Err(err) => {
                            return Err(err.context(format!("piece {index}")));
                        }
                    }
                }
            });
        }
        // The first worker to end decides: all pieces fetched, or this peer is unusable.
        match workers.join_next().await {
            Some(result) => result?,
            None => Ok(()),
        }
    }
}

/// Stream one piece to disk and check it.
async fn receive(conn: &Connection, ask: &Request, data: &Arc<Channel>, index: usize, downloaded: &AtomicU64) -> Result<()> {
    let (reply, mut recv) = open(conn, ask).await?;
    let mut writer = data.writer(index)?;
    if data.pieces.get(index).is_none_or(|piece| piece.len != reply.body) {
        return Err(BadPiece.into());
    }
    let mut left = reply.body;
    let mut block = vec![0; BLOCK];
    while left > 0 {
        let size = left.min(BLOCK as u64) as usize;
        recv.read_exact(&mut block[..size]).await?;
        left -= size as u64;
        downloaded.fetch_add(size as u64, Ordering::Relaxed);
        (writer, block) = tokio::task::spawn_blocking(move || writer.push(&block[..size]).map(|()| (writer, block))).await??;
    }
    writer.commit()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test(start_paused = true)]
    async fn failing_peers_wait_longer_and_bad_data_bans() {
        let peer = iroh::SecretKey::generate().public();
        let mut backoff = Backoff::default();
        assert!(backoff.allowed(&peer));
        backoff.failed(peer);
        assert!(!backoff.allowed(&peer));
        tokio::time::advance(Duration::from_secs(3)).await;
        assert!(backoff.allowed(&peer));
        backoff.failed(peer);
        tokio::time::advance(Duration::from_secs(3)).await;
        assert!(!backoff.allowed(&peer));
        backoff.ban(peer);
        backoff.failed(peer);
        backoff.succeeded(&peer);
        tokio::time::advance(Duration::from_secs(60)).await;
        assert!(!backoff.allowed(&peer));
        tokio::time::advance(BAD_DATA_PAUSE).await;
        assert!(backoff.allowed(&peer));
        backoff.failed(peer);
        assert!(!backoff.allowed(&peer));
    }

    #[test]
    fn an_aborted_worker_gives_its_piece_back() {
        let queue = Arc::new(Mutex::new(Queue::new(vec![0], 1)));
        let index = queue.lock().unwrap().claim(&[1]).unwrap();
        drop(Claim { queue: queue.clone(), index });
        assert_eq!(queue.lock().unwrap().claim(&[1]), Some(0));
    }
}
