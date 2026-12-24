//! The piece protocol over iroh: every request has its own stream.
//!
//! Frames are a little-endian length followed by JSON (request, reply header) and, for
//! manifests and pieces, the raw bytes announced by the header.

use std::{
    collections::{HashMap, HashSet},
    fs::File,
    io::Read,
    net::SocketAddr,
    sync::{Arc, Mutex},
    time::Duration,
};

use anyhow::{Context, Result, bail, ensure};
use iroh::{
    Endpoint, EndpointAddr, EndpointId, PublicKey,
    endpoint::{Connection, RecvStream, SendStream},
    protocol::{AcceptError, ProtocolHandler},
};
use serde::{Deserialize, Serialize};
use tokio::{sync::Semaphore, time::timeout};

use crate::{channel::Channel, manifest::Head};

pub const ALPN: &[u8] = b"llng/share/1";
const MAX_HEADER: usize = 1 << 20;
const MAX_BODY: u64 = 64 << 20;
/// Pieces are moved between disk and network in blocks of this size.
pub const BLOCK: usize = 128 << 10;
/// Peers remembered per channel; the reply listing them must stay below MAX_HEADER.
const MAX_PEERS: usize = 256;
/// A peer that takes no data for this long loses its upload slot.
const SEND_STALL: Duration = Duration::from_secs(60);

#[derive(Debug, Serialize, Deserialize)]
pub enum Request {
    Head { channel: PublicKey },
    Manifest { channel: PublicKey },
    Have { channel: PublicKey, manifest: String },
    Piece { channel: PublicKey, manifest: String, index: usize },
    Peers { channel: PublicKey },
}

/// What follows the reply header.
enum Body {
    Bytes(Vec<u8>),
    Piece(File, u64),
}

#[derive(Debug, Default, Serialize, Deserialize)]
pub struct Reply {
    pub head: Option<Head>,
    pub peers: Vec<(EndpointId, Vec<SocketAddr>)>,
    pub body: u64,
    pub error: Option<String>,
}

/// Peers remembered per channel for the view; the oldest closed ones make room.
const MAX_STATS: usize = 200;

/// What went to and came from one peer since the program started.
#[derive(Default)]
pub struct PeerStat {
    pub received: u64,
    pub sent: u64,
    /// The latest connection, and the address last seen on it.
    pub conn: Option<Connection>,
    pub address: String,
}

/// What this node knows about one channel.
#[derive(Default)]
pub struct Shared {
    pub head: Option<Head>,
    pub manifest: Arc<Vec<u8>>,
    pub data: Option<Arc<Channel>>,
    /// Peers seen for this channel, offered to others.
    pub peers: HashMap<EndpointId, Vec<SocketAddr>>,
    /// Who may fetch this channel; everybody if unset.
    pub allow: Option<HashSet<EndpointId>>,
    pub paused: bool,
    pub uploaded: u64,
    pub stats: HashMap<EndpointId, PeerStat>,
}

impl Shared {
    pub fn stat(&mut self, peer: EndpointId) -> &mut PeerStat {
        if self.stats.len() >= MAX_STATS && !self.stats.contains_key(&peer) {
            let gone = self.stats.iter().find(|(_, s)| s.conn.as_ref().is_none_or(|c| c.close_reason().is_some()));
            if let Some(id) = gone.map(|(id, _)| *id) {
                self.stats.remove(&id);
            }
        }
        self.stats.entry(peer).or_default()
    }
}

#[derive(Clone)]
pub struct Node {
    pub channels: Arc<Mutex<HashMap<PublicKey, Shared>>>,
    /// Bounds the memory used for pieces being sent.
    sending: Arc<Semaphore>,
}

impl std::fmt::Debug for Node {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("Node")
    }
}

impl Node {
    pub fn new() -> Self {
        Self { channels: Default::default(), sending: Arc::new(Semaphore::new(16)) }
    }

    fn answer(&self, conn: &Connection, addrs: Vec<SocketAddr>, request: Request) -> Result<(Reply, Body)> {
        let peer = conn.remote_id();
        let mut reply = Reply::default();
        let mut channels = self.channels.lock().unwrap();
        let (channel, wanted) = match &request {
            Request::Head { channel } | Request::Manifest { channel } | Request::Peers { channel } => (channel, None),
            Request::Have { channel, manifest } | Request::Piece { channel, manifest, .. } => {
                (channel, Some(manifest.clone()))
            }
        };
        // A channel someone may not have looks the same as one that is not there.
        let Some(shared) = channels
            .get_mut(channel)
            .filter(|s| !s.paused && s.allow.as_ref().is_none_or(|allow| allow.contains(&peer)))
        else {
            bail!("unknown channel")
        };
        if let Some(wanted) = wanted {
            ensure!(shared.head.as_ref().is_some_and(|h| h.manifest == wanted), "other revision");
        }
        shared.stat(peer).conn = Some(conn.clone());
        let body = match request {
            Request::Head { .. } => {
                reply.head = shared.head.clone();
                Vec::new()
            }
            Request::Manifest { .. } => shared.manifest.as_ref().clone(),
            Request::Peers { .. } => {
                reply.peers = shared.peers.iter().filter(|(id, _)| **id != peer).map(|(i, a)| (*i, a.clone())).collect();
                Vec::new()
            }
            Request::Have { .. } => {
                if shared.peers.len() >= MAX_PEERS && !shared.peers.contains_key(&peer) {
                    if let Some(other) = shared.peers.keys().next().copied() {
                        shared.peers.remove(&other);
                    }
                }
                shared.peers.insert(peer, addrs);
                shared.data.as_ref().map(|d| d.have().into_iter().map(u8::from).collect()).unwrap_or_default()
            }
            Request::Piece { index, .. } => {
                let data = shared.data.clone().context("no data")?;
                let size = data.pieces.get(index).map_or(0, |piece| piece.len);
                shared.uploaded += size;
                shared.stat(peer).sent += size;
                drop(channels);
                let (file, len) = data.reader(index)?;
                reply.body = len;
                return Ok((reply, Body::Piece(file, len)));
            }
        };
        reply.body = body.len() as u64;
        Ok((reply, Body::Bytes(body)))
    }

    async fn serve(&self, conn: Connection, mut send: SendStream, mut recv: RecvStream) -> Result<()> {
        let request: Request = serde_json::from_slice(&read_frame(&mut recv).await?)?;
        let _permit = self.sending.acquire().await?;
        let addrs = direct_addrs(&conn);
        let (node, asking) = (self.clone(), conn.clone());
        let answer = tokio::task::spawn_blocking(move || node.answer(&asking, addrs, request)).await?;
        let (reply, body) = match answer {
            Ok(answer) => answer,
            Err(err) => (Reply { error: Some(err.to_string()), ..Reply::default() }, Body::Bytes(Vec::new())),
        };
        write_frame(&mut send, &serde_json::to_vec(&reply)?).await?;
        match body {
            Body::Bytes(bytes) => timeout(SEND_STALL, send.write_all(&bytes)).await??,
            Body::Piece(mut file, mut left) => {
                while left > 0 {
                    let block = left.min(BLOCK as u64) as usize;
                    let (returned, data) = tokio::task::spawn_blocking(move || {
                        let mut data = vec![0; block];
                        file.read_exact(&mut data).map(|()| (file, data))
                    })
                    .await??;
                    file = returned;
                    left -= block as u64;
                    timeout(SEND_STALL, send.write_all(&data)).await??;
                }
            }
        }
        send.finish()?;
        // Keep the permit until the peer has the data, so queued bodies stay bounded.
        let _ = timeout(SEND_STALL, send.stopped()).await;
        Ok(())
    }
}

impl ProtocolHandler for Node {
    async fn accept(&self, conn: Connection) -> Result<(), AcceptError> {
        while let Ok((send, recv)) = conn.accept_bi().await {
            let (node, conn) = (self.clone(), conn.clone());
            tokio::spawn(async move {
                if let Err(err) = node.serve(conn, send, recv).await {
                    log!("request failed: {err:#}");
                }
            });
        }
        Ok(())
    }
}

/// The addresses a peer is reached at without a relay.
pub fn direct_addrs(conn: &Connection) -> Vec<SocketAddr> {
    conn.paths()
        .iter()
        .filter_map(|path| match path.remote_addr() {
            iroh::TransportAddr::Ip(addr) => Some(*addr),
            _ => None,
        })
        .collect()
}

pub fn peer_addr(id: EndpointId, addrs: &[SocketAddr]) -> EndpointAddr {
    addrs.iter().fold(EndpointAddr::new(id), |peer, addr| peer.with_ip_addr(*addr))
}

async fn write_frame(send: &mut SendStream, data: &[u8]) -> Result<()> {
    send.write_all(&(data.len() as u32).to_le_bytes()).await?;
    send.write_all(data).await?;
    Ok(())
}

async fn read_frame(recv: &mut RecvStream) -> Result<Vec<u8>> {
    let mut len = [0; 4];
    recv.read_exact(&mut len).await?;
    let len = u32::from_le_bytes(len) as usize;
    ensure!(len <= MAX_HEADER, "oversized message");
    let mut data = vec![0; len];
    recv.read_exact(&mut data).await?;
    Ok(data)
}

/// Send a request and read the reply header; the body is still in the stream.
pub async fn open(conn: &Connection, request: &Request) -> Result<(Reply, RecvStream)> {
    let (mut send, mut recv) = conn.open_bi().await?;
    write_frame(&mut send, &serde_json::to_vec(request)?).await?;
    send.finish()?;
    let reply: Reply = serde_json::from_slice(&read_frame(&mut recv).await?)?;
    if let Some(error) = &reply.error {
        bail!("peer: {error}");
    }
    ensure!(reply.body <= MAX_BODY, "oversized body");
    Ok((reply, recv))
}

pub async fn request(conn: &Connection, request: &Request) -> Result<(Reply, Vec<u8>)> {
    let (reply, mut recv) = open(conn, request).await?;
    let mut body = vec![0; reply.body as usize];
    recv.read_exact(&mut body).await?;
    Ok((reply, body))
}

/// One connection per peer, shared by all channels.
#[derive(Clone)]
pub struct Pool {
    pub endpoint: Endpoint,
    open: Arc<Mutex<HashMap<EndpointId, Connection>>>,
}

impl Pool {
    pub fn new(endpoint: Endpoint) -> Self {
        Self { endpoint, open: Default::default() }
    }

    pub async fn connect(&self, peer: &EndpointAddr) -> Result<Connection> {
        if let Some(conn) = self.open.lock().unwrap().get(&peer.id).filter(|c| c.close_reason().is_none()) {
            return Ok(conn.clone());
        }
        let conn = tokio::time::timeout(Duration::from_secs(15), self.endpoint.connect(peer.clone(), ALPN)).await??;
        self.open.lock().unwrap().insert(peer.id, conn.clone());
        Ok(conn)
    }
}
