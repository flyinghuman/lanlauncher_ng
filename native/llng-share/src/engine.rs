//! The channels of this node: publishing folders and keeping subscriptions up to date.

use std::{
    collections::{HashMap, HashSet},
    path::{Path, PathBuf},
    sync::{Arc, Mutex, atomic::Ordering},
    time::Duration,
};

use anyhow::{Context, Result, bail, ensure};
use iroh::{Endpoint, EndpointAddr, EndpointId, PublicKey, SecretKey, protocol::Router};
use serde::{Deserialize, Serialize};
use tokio::{
    sync::{Mutex as AsyncMutex, Notify, OwnedMutexGuard},
    task::JoinHandle,
    task::JoinSet,
    time::timeout,
};

use crate::{
    channel::{Channel, folder_stamp},
    manifest::{Head, Manifest, safe_path, write_atomic},
    net::{ALPN, Node, Pool, Request, peer_addr, request, Shared},
    swarm::{Backoff, Progress, Swarm},
};

/// How often an incomplete or a complete subscription looks for a new revision, and a
/// published folder for changes.
const CHECK: Duration = Duration::from_secs(10);
const IDLE: Duration = Duration::from_secs(if cfg!(test) { 2 } else { 60 });
const WATCH: Duration = Duration::from_secs(5);
const KEPT_PEERS: usize = 64;

/// Keys are created on first use and kept: tokens are derived from them.
pub fn key(path: &Path) -> Result<SecretKey> {
    if let Ok(bytes) = std::fs::read(path) {
        return Ok(SecretKey::from_bytes(&bytes.as_slice().try_into()?));
    }
    let key = SecretKey::generate();
    std::fs::create_dir_all(path.parent().context("key without folder")?)?;
    let mut options = std::fs::OpenOptions::new();
    options.write(true).create_new(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
    std::io::Write::write_all(&mut options.open(path)?, &key.to_bytes())?;
    Ok(key)
}

/// `llng1:<channel key><publisher node id>`, both as hex.
pub fn token(channel: PublicKey, node: EndpointId) -> String {
    format!("llng1:{channel}{node}")
}

pub fn parse_token(text: &str) -> Result<(PublicKey, EndpointId)> {
    let hex = text.strip_prefix("llng1:").context("invalid_token")?;
    ensure!(hex.len() == 128 && hex.is_ascii(), "invalid_token");
    Ok((hex[..64].parse()?, hex[64..].parse()?))
}

#[derive(Clone, Default)]
struct State {
    /// checking, downloading, complete, publishing or waiting
    phase: &'static str,
    error: Option<String>,
}

/// A peer named by the caller, such as a paired LAN server.
#[derive(Clone, Debug, PartialEq, Deserialize)]
pub struct Seed {
    pub id: EndpointId,
    #[serde(default)]
    pub addrs: Vec<std::net::SocketAddr>,
}

/// Peers found on the local network.
pub type Lan = Arc<Mutex<HashMap<EndpointId, EndpointAddr>>>;

struct Running {
    /// Ends the wait for the next look for a new revision.
    wake: Arc<Notify>,
    /// What was asked for; the same request again changes nothing.
    spec: String,
    /// Taken while a new revision is applied, or by `hold` to keep the files still.
    gate: Arc<AsyncMutex<()>>,
    hold: Option<OwnedMutexGuard<()>>,
    channel: PublicKey,
    /// Where a subscription downloads to.
    folder: PathBuf,
    token: String,
    publishing: bool,
    state: Arc<Mutex<State>>,
    progress: Arc<Progress>,
    task: Option<JoinHandle<()>>,
}

#[derive(Serialize)]
pub struct Status {
    pub name: String,
    pub token: String,
    pub publishing: bool,
    pub phase: &'static str,
    pub paused: bool,
    pub held: bool,
    pub error: Option<String>,
    pub revision: u64,
    pub total_bytes: u64,
    pub done_bytes: u64,
    pub downloaded: u64,
    pub uploaded: u64,
    /// Everybody this channel was exchanged with since the start, connected ones first.
    pub peers: Vec<PeerInfo>,
}

#[derive(Serialize)]
pub struct PeerInfo {
    pub id: String,
    pub connected: bool,
    /// Reached directly rather than through a relay; meaningful while connected.
    pub direct: bool,
    pub address: String,
    pub rtt_ms: Option<u64>,
    pub received: u64,
    pub sent: u64,
    pub publisher: bool,
    /// Found on the local network.
    pub local: bool,
}

fn peer_info(shared: &mut Shared, publisher: Option<EndpointId>, lan: &HashMap<EndpointId, EndpointAddr>) -> Vec<PeerInfo> {
    let mut list: Vec<PeerInfo> = shared
        .stats
        .iter_mut()
        .map(|(id, stat)| {
            let mut info = PeerInfo {
                id: id.to_string(),
                connected: false,
                direct: false,
                address: String::new(),
                rtt_ms: None,
                received: stat.received,
                sent: stat.sent,
                publisher: publisher == Some(*id),
                local: lan.contains_key(id),
            };
            if let Some(conn) = stat.conn.as_ref().filter(|c| c.close_reason().is_none()) {
                info.connected = true;
                if let Some(path) = conn.paths().iter().find(|path| path.is_selected()) {
                    info.direct = !path.is_relay();
                    info.rtt_ms = Some(path.rtt().as_millis() as u64);
                    stat.address = match path.remote_addr() {
                        iroh::TransportAddr::Ip(addr) => addr.to_string(),
                        iroh::TransportAddr::Relay(url) => url.to_string(),
                        other => format!("{other:?}"),
                    };
                }
            } else {
                stat.conn = None;
            }
            info.address = stat.address.clone();
            info
        })
        .collect();
    list.sort_by(|a, b| (b.connected, b.received + b.sent, &a.id).cmp(&(a.connected, a.received + a.sent, &b.id)));
    list
}

pub struct Engine {
    pub endpoint: Endpoint,
    pool: Pool,
    pub lan: Lan,
    /// Peers to ask besides the publisher, for all channels, such as a paired LAN server.
    seeds: Arc<Mutex<Vec<EndpointAddr>>>,
    /// One change at a time per name; other names and `status` are not kept waiting.
    locks: Mutex<HashMap<String, Arc<AsyncMutex<()>>>>,
    pub node: Node,
    router: Router,
    state: PathBuf,
    channels: Mutex<HashMap<String, Running>>,
}

impl Engine {
    pub fn new(endpoint: Endpoint, state: PathBuf) -> Self {
        let node = Node::new();
        let router = Router::builder(endpoint.clone()).accept(ALPN, node.clone()).spawn();
        let pool = Pool::new(endpoint.clone());
        Self { endpoint, pool, lan: Default::default(), seeds: Default::default(), locks: Default::default(), node, router, state, channels: Default::default() }
    }

    pub async fn shutdown(&self) -> Result<()> {
        let tasks: Vec<_> = self.channels.lock().unwrap().values_mut().map(|r| r.task.take()).collect();
        for task in tasks {
            stop(task).await;
        }
        self.router.shutdown().await?;
        Ok(())
    }

    /// Where this node keeps what it knows about a channel.
    fn folder(&self, name: &str) -> Result<PathBuf> {
        ensure!(!name.contains('/') && safe_path(name).is_ok(), "invalid_name");
        Ok(self.state.join("channels").join(name))
    }

    async fn lock(&self, name: &str) -> OwnedMutexGuard<()> {
        let lock = self.locks.lock().unwrap().entry(name.into()).or_default().clone();
        lock.lock_owned().await
    }

    /// Whether `name` already runs exactly as asked. Refuses to change a held channel.
    fn unchanged(&self, name: &str, spec: &str) -> Result<Option<(PublicKey, String)>> {
        let channels = self.channels.lock().unwrap();
        let Some(running) = channels.get(name) else { return Ok(None) };
        if running.spec == spec && running.task.as_ref().is_some_and(|t| !t.is_finished()) {
            return Ok(Some((running.channel, running.token.clone())));
        }
        ensure!(running.hold.is_none(), "channel_busy");
        Ok(None)
    }

    /// Offer the files of `folder`; later changes are published by themselves.
    pub async fn publish(
        &self,
        name: &str,
        folder: PathBuf,
        allow: Option<HashSet<EndpointId>>,
        exclude: Vec<String>,
    ) -> Result<String> {
        let own = self.folder(name)?;
        let _lock = self.lock(name).await;
        let spec = format!("publish {} {exclude:?}", folder.display());
        if let Some((channel, token)) = self.unchanged(name, &spec)? {
            if let Some(shared) = self.node.channels.lock().unwrap().get_mut(&channel) {
                shared.allow = allow;
            }
            return Ok(token);
        }
        self.stop_channel(name).await;
        let channel_key = key(&self.state.join("keys").join(format!("{name}.key")))?;
        let channel = channel_key.public();
        let stamp = folder_stamp(&folder, &exclude)?;
        announce(&self.node, &channel_key, &own, &folder, &exclude).await?;
        if let Some(shared) = self.node.channels.lock().unwrap().get_mut(&channel) {
            shared.allow = allow;
            shared.paused = false;
        }
        let state = Arc::new(Mutex::new(State { phase: "publishing", error: None }));
        let task = tokio::spawn(watch(self.node.clone(), channel_key, own, folder, exclude, stamp, state.clone()));
        let token = token(channel, self.endpoint.id());
        let running = Running { wake: Default::default(), spec, gate: Default::default(), hold: None, channel, folder: Default::default(), token: token.clone(), publishing: true, state, progress: Default::default(), task: Some(task) };
        self.channels.lock().unwrap().insert(name.into(), running);
        Ok(token)
    }

    /// Keep `folder` equal to the channel named by `token`.
    pub async fn subscribe(
        &self,
        name: &str,
        text: &str,
        folder: PathBuf,
        addrs: Vec<std::net::SocketAddr>,
    ) -> Result<()> {
        let (channel, publisher) = parse_token(text)?;
        let own = self.folder(name)?;
        let _lock = self.lock(name).await;
        let spec = format!("subscribe {text} {} {addrs:?}", folder.display());
        if self.unchanged(name, &spec)?.is_some() {
            return Ok(());
        }
        self.stop_channel(name).await;
        // What was downloaded is known per channel, so a channel has one folder: the newest.
        // The same channel elsewhere would pass for complete without a single file here.
        let elsewhere: Vec<String> = self
            .channels
            .lock()
            .unwrap()
            .iter()
            .filter(|(_, r)| !r.publishing && r.channel == channel && r.folder != folder)
            .map(|(other, _)| other.clone())
            .collect();
        for other in elsewhere {
            self.stop_channel(&other).await;
        }
        std::fs::create_dir_all(&folder)?;
        let gate: Arc<AsyncMutex<()>> = Default::default();
        let wake: Arc<Notify> = Default::default();
        let state = Arc::new(Mutex::new(State { phase: "checking", error: None }));
        let progress: Arc<Progress> = Default::default();
        let job = Subscription {
            pool: self.pool.clone(),
            node: self.node.clone(),
            channel,
            publisher: peer_addr(publisher, &addrs),
            seeds: self.seeds.clone(),
            wake: wake.clone(),
            lan: self.lan.clone(),
            gate: gate.clone(),
            own,
            folder: folder.clone(),
            state: state.clone(),
            progress: progress.clone(),
            backoff: Default::default(),
        };
        self.node.channels.lock().unwrap().entry(channel).or_default().paused = false;
        let task = tokio::spawn(job.run());
        let running = Running { wake, spec, gate, hold: None, channel, folder, token: text.into(), publishing: false, state, progress, task: Some(task) };
        self.channels.lock().unwrap().insert(name.into(), running);
        Ok(())
    }

    /// Stop syncing and serving a channel; `subscribe` or `publish` starts it again.
    pub async fn pause(&self, name: &str) -> Result<()> {
        let _lock = self.lock(name).await;
        let (channel, task) = {
            let mut channels = self.channels.lock().unwrap();
            let running = channels.get_mut(name).context("unknown_channel")?;
            running.progress.peers.lock().unwrap().clear();
            (running.channel, running.task.take())
        };
        if let Some(shared) = self.node.channels.lock().unwrap().get_mut(&channel) {
            shared.paused = true;
        }
        stop(task).await;
        Ok(())
    }

    /// Forget a channel. Its files stay; the publisher's key stays, so the token survives.
    pub async fn remove(&self, name: &str) -> Result<()> {
        let own = self.folder(name)?;
        let _lock = self.lock(name).await;
        self.stop_channel(name).await;
        if own.exists() {
            std::fs::remove_dir_all(own)?;
        }
        Ok(())
    }

    /// Keep the files of a complete channel as they are until `release`; it is still served.
    /// Returns the revision that is held.
    pub async fn hold(&self, name: &str) -> Result<u64> {
        let _lock = self.lock(name).await;
        let mut channels = self.channels.lock().unwrap();
        let running = channels.get_mut(name).context("unknown_channel")?;
        let served = self.node.channels.lock().unwrap();
        let shared = served.get(&running.channel).context("channel_incomplete")?;
        ensure!(shared.data.as_ref().is_some_and(|d| d.missing().is_empty()), "channel_incomplete");
        if running.hold.is_none() {
            running.hold = Some(running.gate.clone().try_lock_owned().ok().context("channel_busy")?);
        }
        Ok(shared.head.as_ref().map_or(0, |h| h.revision))
    }

    pub fn release(&self, name: &str) -> Result<()> {
        let mut channels = self.channels.lock().unwrap();
        let running = channels.get_mut(name).context("unknown_channel")?;
        running.hold = None;
        running.wake.notify_one();
        Ok(())
    }

    /// Look for a new revision now, for example because the catalog announced one.
    pub fn check(&self, name: &str) -> Result<()> {
        self.channels.lock().unwrap().get(name).context("unknown_channel")?.wake.notify_one();
        Ok(())
    }

    /// Nodes found on the local network, so that others can be told where they are.
    pub fn nearby(&self) -> Vec<(EndpointId, Vec<std::net::SocketAddr>)> {
        let lan = self.lan.lock().unwrap();
        let mut list: Vec<_> = lan.values().map(|peer| (peer.id, usable(peer.ip_addrs().copied()))).collect();
        list.retain(|(_, addrs)| !addrs.is_empty());
        list.sort_by_key(|(id, _)| id.to_string());
        list
    }

    pub fn set_seeds(&self, seeds: Vec<Seed>) {
        *self.seeds.lock().unwrap() = seeds.iter().map(|s| peer_addr(s.id, &s.addrs)).collect();
        for running in self.channels.lock().unwrap().values() {
            running.wake.notify_one();
        }
    }

    async fn stop_channel(&self, name: &str) {
        let Some(running) = self.channels.lock().unwrap().remove(name) else { return };
        // Two names may use the same channel; then it stays served.
        let shared = self.channels.lock().unwrap().values().any(|r| r.channel == running.channel);
        if !shared {
            self.node.channels.lock().unwrap().remove(&running.channel);
        }
        stop(running.task).await;
    }

    pub fn status(&self) -> Vec<Status> {
        let channels = self.channels.lock().unwrap();
        let mut served = self.node.channels.lock().unwrap();
        let lan = self.lan.lock().unwrap().clone();
        let mut list: Vec<Status> = channels
            .iter()
            .map(|(name, running)| {
                let state = running.state.lock().unwrap().clone();
                let publisher = parse_token(&running.token).ok().map(|(_, id)| id);
                let peers = served.get_mut(&running.channel).map(|s| peer_info(s, publisher, &lan)).unwrap_or_default();
                let shared = served.get(&running.channel);
                let (total, done) = shared.and_then(|s| s.data.as_ref()).map_or((0, 0), |d| d.progress());
                Status {
                    name: name.clone(),
                    token: running.token.clone(),
                    publishing: running.publishing,
                    phase: state.phase,
                    paused: running.task.is_none(),
                    held: running.hold.is_some(),
                    error: state.error,
                    revision: shared.and_then(|s| s.head.as_ref()).map_or(0, |h| h.revision),
                    total_bytes: total,
                    done_bytes: done,
                    downloaded: running.progress.downloaded.load(Ordering::Relaxed),
                    uploaded: shared.map_or(0, |s| s.uploaded),
                    peers,
                }
            })
            .collect();
        list.sort_by(|a, b| a.name.cmp(&b.name));
        list
    }
}

fn usable(addrs: impl Iterator<Item = std::net::SocketAddr>) -> Vec<std::net::SocketAddr> {
    let mut addrs: Vec<_> = addrs.filter(|a| a.is_ipv4() && !a.ip().is_loopback()).collect();
    addrs.sort();
    addrs.dedup();
    addrs
}

async fn stop(task: Option<JoinHandle<()>>) {
    if let Some(task) = task {
        task.abort();
        let _ = task.await;
    }
}

fn register(node: &Node, channel: PublicKey, head: Head, manifest: Vec<u8>, data: Arc<Channel>) {
    let mut channels = node.channels.lock().unwrap();
    let shared = channels.entry(channel).or_default();
    shared.head = Some(head);
    shared.manifest = Arc::new(manifest);
    shared.data = Some(data);
}

fn load_head(own: &Path, channel: &PublicKey) -> Option<Head> {
    let head: Head = serde_json::from_slice(&std::fs::read(own.join("head.json")).ok()?).ok()?;
    head.verify(channel).ok().map(|()| head)
}

/// Sign and serve what is in `folder`. The revision only rises when the content changes, so
/// that a restart does not make every subscriber look at its files again.
async fn announce(node: &Node, channel_key: &SecretKey, own: &Path, folder: &Path, exclude: &[String]) -> Result<()> {
    let (folder, cache, exclude) = (folder.to_owned(), own.join("files.json"), exclude.to_vec());
    let (data, bytes) = tokio::task::spawn_blocking(move || Channel::publish(&folder, &cache, &exclude)).await??;
    let hash = Manifest::hash(&bytes);
    let channel = channel_key.public();
    let previous = load_head(own, &channel);
    let head = match previous {
        Some(head) if head.manifest == hash => head,
        // Seconds since 1970, so that a lost state folder does not start below older revisions.
        previous => {
            let now = std::time::UNIX_EPOCH.elapsed()?.as_secs();
            Head::sign(channel_key, now.max(previous.map_or(0, |h| h.revision + 1)), hash)
        }
    };
    write_atomic(&own.join("head.json"), &serde_json::to_vec(&head)?)?;
    register(node, channel, head, bytes, Arc::new(data));
    Ok(())
}

/// Publish changes once the folder has been quiet for one interval, not while files are copied.
async fn watch(
    node: Node,
    key: SecretKey,
    own: PathBuf,
    folder: PathBuf,
    exclude: Vec<String>,
    mut published: String,
    state: Arc<Mutex<State>>,
) {
    let mut seen = published.clone();
    loop {
        tokio::time::sleep(WATCH).await;
        let result = async {
            let stamp = folder_stamp(&folder, &exclude)?;
            if stamp != published && stamp == seen {
                announce(&node, &key, &own, &folder, &exclude).await?;
                published.clone_from(&stamp);
            }
            seen = stamp;
            anyhow::Ok(())
        }
        .await;
        state.lock().unwrap().error = result.err().map(|e| format!("{e:#}"));
    }
}

struct Subscription {
    pool: Pool,
    seeds: Arc<Mutex<Vec<EndpointAddr>>>,
    wake: Arc<Notify>,
    lan: Lan,
    gate: Arc<AsyncMutex<()>>,
    node: Node,
    channel: PublicKey,
    publisher: EndpointAddr,
    own: PathBuf,
    folder: PathBuf,
    state: Arc<Mutex<State>>,
    progress: Arc<Progress>,
    backoff: Arc<Mutex<Backoff>>,
}

impl Subscription {
    fn phase(&self, phase: &'static str) {
        self.state.lock().unwrap().phase = phase;
    }

    async fn run(self) {
        // What was complete last time is served at once, also without any network.
        if let Err(err) = self.restore().await {
            log!("{}: {err:#}", self.channel.fmt_short());
        }
        // Spread the checks of many channels and computers.
        let jitter = Duration::from_millis(u64::from(self.pool.endpoint.id().as_bytes()[0] ^ self.channel.as_bytes()[0]) * 20);
        loop {
            let result = self.sync().await;
            let wait = match &result {
                Ok(()) if self.state.lock().unwrap().phase == "complete" => IDLE + jitter,
                Ok(()) => CHECK,
                Err(_) => WATCH,
            };
            // iroh reads the system's DNS servers only at its start and after a change of
            // the interfaces; without this, a start before the network is up never recovers.
            if result.is_err() {
                if let Ok(resolver) = self.pool.endpoint.dns_resolver() {
                    resolver.reset();
                }
            }
            {
                let mut state = self.state.lock().unwrap();
                state.error = result.err().map(|e| format!("{e:#}"));
                if state.error.is_some() {
                    state.phase = "waiting";
                }
            }
            let _ = timeout(wait, self.wake.notified()).await;
        }
    }

    async fn open(&self, bytes: &[u8]) -> Result<Arc<Channel>> {
        let manifest = Manifest::parse(bytes)?;
        let (folder, cache) = (self.folder.clone(), self.own.join("files.json"));
        Ok(Arc::new(tokio::task::spawn_blocking(move || Channel::receive(&folder, manifest, &cache)).await??))
    }

    async fn restore(&self) -> Result<()> {
        let Some(head) = load_head(&self.own, &self.channel) else { return Ok(()) };
        let bytes = std::fs::read(self.own.join("manifest.json"))?;
        ensure!(Manifest::hash(&bytes) == head.manifest, "stored manifest does not match");
        self.phase("checking");
        let data = self.open(&bytes).await?;
        register(&self.node, self.channel, head, bytes, data);
        Ok(())
    }

    fn known_peers(&self) -> Vec<EndpointAddr> {
        let stored: Vec<(EndpointId, Vec<std::net::SocketAddr>)> = std::fs::read(self.own.join("peers.json"))
            .ok()
            .and_then(|b| serde_json::from_slice(&b).ok())
            .unwrap_or_default();
        let mut peers: HashMap<_, _> = stored.into_iter().collect();
        if let Some(shared) = self.node.channels.lock().unwrap().get(&self.channel) {
            peers.extend(shared.peers.clone());
        }
        let lan: Vec<EndpointAddr> = self.lan.lock().unwrap().values().cloned().collect();
        let all = std::iter::once(self.publisher.clone())
            .chain(self.seeds.lock().unwrap().clone())
            .chain(lan)
            .chain(peers.iter().map(|(id, addrs)| peer_addr(*id, addrs)));
        // The publisher stays first; addresses given for the same peer elsewhere are added.
        let mut known: Vec<EndpointAddr> = Vec::new();
        for peer in all {
            if peer.id == self.pool.endpoint.id() {
                continue;
            }
            match known.iter_mut().find(|k| k.id == peer.id) {
                Some(kept) => kept.addrs.extend(peer.addrs),
                None => known.push(peer),
            }
        }
        known.truncate(KEPT_PEERS);
        known
    }

    fn keep_peers(&self) -> Result<()> {
        let channels = self.node.channels.lock().unwrap();
        let Some(shared) = channels.get(&self.channel) else { return Ok(()) };
        let peers: Vec<_> = shared.peers.iter().take(KEPT_PEERS).collect();
        if peers.is_empty() {
            return Ok(());
        }
        write_atomic(&self.own.join("peers.json"), &serde_json::to_vec(&peers)?)
    }

    /// Ask these peers for their head; newest wins, so an update or a first download also
    /// works while the publisher is away. Once one has answered, the others get a second.
    async fn newest(&self, peers: Vec<EndpointAddr>) -> Result<(Head, Vec<u8>, Vec<EndpointAddr>)> {
        let mut asked = JoinSet::new();
        for peer in peers {
            if !self.backoff.lock().unwrap().allowed(&peer.id) {
                continue;
            }
            let (pool, channel) = (self.pool.clone(), self.channel);
            asked.spawn(async move {
                let answer = timeout(Duration::from_secs(20), async {
                    let conn = pool.connect(&peer).await?;
                    let head = request(&conn, &Request::Head { channel }).await?.0.head.context("no head")?;
                    head.verify(&channel)?;
                    anyhow::Ok((conn, head))
                })
                .await;
                (peer, answer.map_err(anyhow::Error::from).and_then(|r| r))
            });
        }
        let mut answers = Vec::new();
        let mut deadline = tokio::time::Instant::now() + Duration::from_secs(30);
        while let Ok(Some(joined)) = tokio::time::timeout_at(deadline, asked.join_next()).await {
            match joined? {
                (peer, Ok((conn, head))) => {
                    if answers.is_empty() {
                        deadline = tokio::time::Instant::now() + Duration::from_secs(1);
                    }
                    self.backoff.lock().unwrap().succeeded(&peer.id);
                    answers.push((peer, conn, head));
                }
                (peer, Err(_)) => self.backoff.lock().unwrap().failed(peer.id),
            }
        }
        // Also a publisher that only says nothing changed shows up as a peer.
        if let Some(shared) = self.node.channels.lock().unwrap().get_mut(&self.channel) {
            for (peer, conn, _) in &answers {
                shared.stat(peer.id).conn = Some(conn.clone());
            }
        }
        answers.sort_by_key(|(_, _, head)| std::cmp::Reverse(head.revision));
        let Some((_, conn, head)) = answers.first() else { bail!("no_source") };
        let bytes = request(conn, &Request::Manifest { channel: self.channel }).await?.1;
        ensure!(Manifest::hash(&bytes) == head.manifest, "manifest does not match the head");
        let head = head.clone();
        Ok((head, bytes, answers.into_iter().map(|(peer, ..)| peer).collect()))
    }

    async fn sync(&self) -> Result<()> {
        let (current, complete) = {
            let channels = self.node.channels.lock().unwrap();
            let shared = channels.get(&self.channel);
            (
                shared.and_then(|s| s.head.clone()),
                shared.and_then(|s| s.data.as_ref()).is_some_and(|d| d.missing().is_empty()),
            )
        };
        // A complete channel only needs the publisher; others are asked when it is away.
        let mut newest = Err(anyhow::anyhow!("no_source"));
        if complete {
            newest = self.newest(self.known_peers().into_iter().take(1).collect()).await;
        }
        if newest.is_err() {
            newest = self.newest(self.known_peers()).await;
        }
        let (head, bytes, seeds) = match newest {
            // Nobody to ask is no problem for a complete channel.
            Err(_) if complete => {
                self.phase("complete");
                return Ok(());
            }
            other => other?,
        };
        if let Some(current) = &current {
            if head.revision < current.revision || (head.manifest == current.manifest && complete) {
                if complete {
                    self.phase("complete");
                }
                return Ok(());
            }
        }
        // Held files are in use; the update waits.
        let Ok(guard) = self.gate.clone().try_lock_owned() else { return Ok(()) };
        self.phase("checking");
        let data = self.open(&bytes).await?;
        register(&self.node, self.channel, head.clone(), bytes.clone(), data.clone());
        write_atomic(&self.own.join("head.json"), &serde_json::to_vec(&head)?)?;
        write_atomic(&self.own.join("manifest.json"), &bytes)?;
        self.phase("downloading");
        let swarm = Swarm {
            pool: self.pool.clone(),
            node: self.node.clone(),
            channel: self.channel,
            manifest: head.manifest.clone(),
            data: data.clone(),
            progress: self.progress.clone(),
            backoff: self.backoff.clone(),
        };
        let result = swarm.download(seeds).await;
        self.progress.peers.lock().unwrap().clear();
        self.keep_peers()?;
        result?;
        let cache = self.own.join("files.json");
        // The gate goes with the work: it stays taken even if this task is stopped meanwhile.
        tokio::task::spawn_blocking(move || data.finish(&cache).map(|()| drop(guard))).await??;
        self.phase("complete");
        Ok(())
    }
}

/// Used by the command line: wait until a subscription is complete.
pub async fn wait_complete(engine: &Engine, name: &str) -> Result<Status> {
    loop {
        let status = engine.status().into_iter().find(|s| s.name == name).context("unknown_channel")?;
        if status.phase == "complete" {
            return Ok(status);
        }
        tokio::time::sleep(Duration::from_millis(100)).await;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use iroh::endpoint::presets;

    fn folder(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("llng-share-engine-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    async fn engine(name: &str) -> (Engine, std::net::SocketAddr) {
        let endpoint = Endpoint::builder(presets::Minimal)
            .bind_addr((std::net::Ipv4Addr::LOCALHOST, 0))
            .unwrap()
            .bind()
            .await
            .unwrap();
        let port = endpoint.bound_sockets()[0].port();
        (Engine::new(endpoint, folder(name)), (std::net::Ipv4Addr::LOCALHOST, port).into())
    }

    async fn until(what: &str, mut ready: impl FnMut() -> bool) {
        for _ in 0..600 {
            if ready() {
                return;
            }
            tokio::time::sleep(Duration::from_millis(100)).await;
        }
        panic!("{what} did not happen");
    }

    #[test]
    fn nearby_addresses_are_those_others_can_use() {
        let all = ["192.0.2.7:4434", "127.0.0.1:4434", "[::1]:4434", "10.0.0.2:4434", "192.0.2.7:4434"];
        let kept = usable(all.iter().map(|a| a.parse().unwrap()));
        assert_eq!(kept, ["10.0.0.2:4434".parse().unwrap(), "192.0.2.7:4434".parse().unwrap()]);
    }

    #[tokio::test(flavor = "multi_thread")]
    async fn subscribe_update_pause_and_access_list() {
        let (seed, address) = engine("seed-state").await;
        let (leech, _) = engine("leech-state").await;
        let (source, target) = (folder("source"), folder("target"));
        std::fs::write(source.join("game.bin"), vec![7u8; 100_000]).unwrap();
        let stranger = SecretKey::generate().public();
        let token = seed.publish("game", source.clone(), Some([stranger].into()), vec![]).await.unwrap();
        leech.subscribe("game", &token, target.clone(), vec![address]).await.unwrap();
        until("refusal", || leech.status()[0].error.is_some()).await;
        assert!(!target.join("game.bin").exists());

        // The same folder and token after a restart of the publisher keep their revision.
        let revision = seed.status()[0].revision;
        let again = seed.publish("game", source.clone(), Some([leech.endpoint.id()].into()), vec![]).await.unwrap();
        assert_eq!((again, seed.status()[0].revision), (token.clone(), revision));
        leech.subscribe("game", &token, target.clone(), vec![address]).await.unwrap();
        leech.pause("game").await.unwrap();
        leech.subscribe("game", &token, target.clone(), vec![address]).await.unwrap();
        wait_complete(&leech, "game").await.unwrap();
        assert_eq!(std::fs::read(target.join("game.bin")).unwrap(), vec![7u8; 100_000]);
        let from = &leech.status()[0].peers[0];
        assert!(from.publisher && from.connected && from.direct && from.received == 100_000 && from.sent == 0);
        let to = &seed.status()[0].peers[0];
        assert!(!to.publisher && to.sent == 100_000 && to.address.starts_with("127.0.0.1:"));

        // While held, a new revision is not applied.
        assert_eq!(leech.hold("game").await.unwrap(), revision);
        assert!(leech.subscribe("game", &token, target.clone(), vec![]).await.is_err());
        std::fs::write(source.join("new.txt"), b"added").unwrap();
        until("publishing", || seed.status()[0].revision > revision).await;
        tokio::time::sleep(IDLE * 3).await;
        assert!(!target.join("new.txt").exists() && leech.status()[0].held);
        leech.release("game").unwrap();
        until("update", || std::fs::read(target.join("new.txt")).is_ok_and(|d| d == b"added")).await;

        leech.pause("game").await.unwrap();
        assert!(leech.status()[0].paused);
        leech.remove("game").await.unwrap();

        // The same channel into another folder replaces the first, which must not vouch for it.
        let (first, moved) = (folder("first"), folder("moved"));
        leech.subscribe("first", &token, first, vec![address]).await.unwrap();
        wait_complete(&leech, "first").await.unwrap();
        leech.subscribe("moved", &token, moved.clone(), vec![address]).await.unwrap();
        wait_complete(&leech, "moved").await.unwrap();
        assert_eq!(std::fs::read(moved.join("game.bin")).unwrap(), vec![7u8; 100_000]);
        assert!(leech.status().iter().all(|s| s.name != "first"));
        leech.remove("moved").await.unwrap();

        // The publisher's address comes only with the seed of the same id.
        let paired = Seed { id: seed.endpoint.id(), addrs: vec![address] };
        let again = folder("paired");
        leech.set_seeds(vec![paired]);
        leech.subscribe("game", &token, again.clone(), vec![]).await.unwrap();
        wait_complete(&leech, "game").await.unwrap();
        leech.remove("game").await.unwrap();

        // A third computer that only knows a seed: the publisher's address is never given.
        let (other, _) = engine("other-state").await;
        leech.subscribe("game", &token, target.clone(), vec![address]).await.unwrap();
        wait_complete(&leech, "game").await.unwrap();
        seed.shutdown().await.unwrap();
        let port = leech.endpoint.bound_sockets()[0].port();
        let near = Seed { id: leech.endpoint.id(), addrs: vec![(std::net::Ipv4Addr::LOCALHOST, port).into()] };
        let copy = folder("copy");
        other.set_seeds(vec![near]);
        other.subscribe("game", &token, copy.clone(), vec![]).await.unwrap();
        wait_complete(&other, "game").await.unwrap();
        assert_eq!(std::fs::read(copy.join("new.txt")).unwrap(), b"added");
        leech.remove("game").await.unwrap();
        assert!(leech.status().is_empty() && target.join("game.bin").exists());
        leech.shutdown().await.unwrap();
        other.shutdown().await.unwrap();
        for name in ["seed-state", "leech-state", "other-state", "source", "target", "copy", "paired"] {
            let _ = std::fs::remove_dir_all(folder(name));
        }
    }
}
