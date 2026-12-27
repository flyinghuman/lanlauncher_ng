//! llng-share: distributes channel folders over iroh (LLNG-467).
//!
//!   llng-share daemon <state>                          commands as JSON lines on stdin
//!   llng-share publish <state> <name>=<folder>...      for a publisher without LLNG
//!   llng-share get <state> <token>[@ip:port] <folder>  one download, for tests
//!
//! NET=lan (no lookup, no relay) | mdns | n0 (default: mDNS, n0 lookup and relays). PORT (4433).

/// One line on stderr, led by the seconds since 1970 so that LLNG can merge it with other logs.
macro_rules! log {
    ($($arg:tt)*) => {
        eprintln!(
            "{} {}",
            std::time::UNIX_EPOCH.elapsed().map_or(0, |d| d.as_secs()),
            format!($($arg)*)
        )
    };
}

mod channel;
mod daemon;
mod engine;
mod manifest;
mod net;
mod swarm;

use std::{
    net::{Ipv4Addr, SocketAddr},
    path::PathBuf,
    time::Instant,
};

use anyhow::{Context, Result, bail};
use iroh::{Endpoint, SecretKey, endpoint::presets};
use iroh_mdns_address_lookup::{DiscoveryEvent, MdnsAddressLookup};
use n0_future::StreamExt;

use crate::engine::Engine;

async fn endpoint(key: SecretKey) -> Result<Endpoint> {
    let net = std::env::var("NET").unwrap_or_else(|_| "n0".into());
    let port: u16 = std::env::var("PORT").ok().and_then(|p| p.parse().ok()).unwrap_or(4433);
    let builder = || {
        match net.as_str() {
            "lan" | "mdns" => Endpoint::builder(presets::Minimal),
            _ => Endpoint::builder(presets::N0),
        }
        .secret_key(key.clone())
    };
    // Another instance may hold the usual port; any free one will do then.
    let fixed = builder().bind_addr(SocketAddr::from((Ipv4Addr::UNSPECIFIED, port)))?;
    Ok(match fixed.bind().await {
        Ok(endpoint) => endpoint,
        Err(err) => {
            log!("port {port} is not available: {err}");
            builder().bind().await?
        }
    })
}

/// What matters of a network card for finding others.
struct Card {
    addrs: Vec<Ipv4Addr>,
    down: bool,
    loopback: bool,
}

/// The addresses to search and announce on. The system would pick one card only, and with two
/// default routes that may be the one without the LAN (LLNG-641).
fn multicast_addresses(cards: &[Card]) -> Vec<Ipv4Addr> {
    let mut addrs: Vec<Ipv4Addr> =
        cards.iter().filter(|c| !c.down && !c.loopback).flat_map(|c| c.addrs.iter().copied()).collect();
    addrs.sort();
    addrs.dedup();
    addrs
}

fn lan_cards() -> Vec<Ipv4Addr> {
    let cards: Vec<Card> = netdev::get_interfaces()
        .into_iter()
        .map(|i| Card {
            down: i.oper_state() == netdev::interface::state::OperState::Down,
            loopback: i.is_loopback(),
            addrs: i.ipv4.iter().map(|net| net.addr()).collect(),
        })
        .collect();
    multicast_addresses(&cards)
}

/// Announce this node on the local network and collect the others (not with NET=lan).
async fn discover_lan(endpoint: &Endpoint, lan: engine::Lan) -> Result<()> {
    if std::env::var("NET").is_ok_and(|net| net == "lan") {
        return Ok(());
    }
    // An own service name, so that only llng-share nodes show up.
    let mdns = MdnsAddressLookup::builder()
        .service_name("llng-share")
        .multicast_interfaces_v4(lan_cards)
        .build(endpoint.id())?;
    endpoint.address_lookup()?.add(mdns.clone());
    let mut events = mdns.subscribe().await;
    tokio::spawn(async move {
        while let Some(event) = events.next().await {
            match event {
                DiscoveryEvent::Discovered { endpoint_info, .. } => {
                    let peer = endpoint_info.into_endpoint_addr();
                    lan.lock().unwrap().insert(peer.id, peer);
                }
                DiscoveryEvent::Expired { endpoint_id } => {
                    lan.lock().unwrap().remove(&endpoint_id);
                }
                _ => {}
            }
        }
    });
    Ok(())
}

/// Ctrl-C, or the request to end that a container or service manager sends.
async fn stopped() -> Result<()> {
    #[cfg(unix)]
    {
        use tokio::signal::unix::{SignalKind, signal};
        let mut terminate = signal(SignalKind::terminate())?;
        tokio::select! {
            result = tokio::signal::ctrl_c() => result?,
            _ = terminate.recv() => {}
        }
    }
    #[cfg(not(unix))]
    tokio::signal::ctrl_c().await?;
    Ok(())
}

#[tokio::main]
async fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let usage = "usage: llng-share daemon <state> | publish <state> <name>=<folder>... | get <state> <token>[@ip:port] <folder>";
    let state = PathBuf::from(args.get(1).context(usage)?);
    let endpoint = endpoint(engine::key(&state.join("node.key"))?).await?;
    let engine = std::sync::Arc::new(Engine::new(endpoint, state));
    discover_lan(&engine.endpoint, engine.lan.clone()).await?;
    let started = Instant::now();

    match args.first().context(usage)?.as_str() {
        "daemon" => daemon::run(engine.clone()).await?,
        "publish" => {
            for pair in &args[2..] {
                let (name, folder) = pair.split_once('=').context(usage)?;
                let token = engine.publish(name, PathBuf::from(folder), None, Vec::new()).await?;
                println!("TICKET {token} {name}");
            }
            stopped().await?;
        }
        "get" => {
            let text = args.get(2).context(usage)?;
            let (token, addrs) = match text.split_once('@') {
                Some((token, addr)) => (token, vec![addr.parse()?]),
                None => (text.as_str(), Vec::new()),
            };
            engine.subscribe("get", token, PathBuf::from(args.get(3).context(usage)?), addrs).await?;
            let status = engine::wait_complete(&engine, "get").await?;
            println!(
                "DONE {{\"seconds\": {:.1}, \"downloaded\": {}, \"uploaded\": {}}}",
                started.elapsed().as_secs_f64(),
                status.downloaded,
                status.uploaded
            );
            // Keeps serving the others until stopped.
            stopped().await?;
        }
        _ => bail!(usage),
    }
    engine.shutdown().await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mdns_runs_on_every_connected_card() {
        // LLNG-641: with two default routes the system picked the card without the LAN.
        let card = |addr: &str, down: bool, loopback: bool| Card { addrs: vec![addr.parse().unwrap()], down, loopback };
        let cards = [
            card("10.0.0.2", false, false),
            card("192.0.2.24", false, false),
            card("192.0.2.24", false, false),
            card("169.254.1.1", true, false),
            card("127.0.0.1", false, true),
        ];
        let expected: Vec<Ipv4Addr> = vec!["10.0.0.2".parse().unwrap(), "192.0.2.24".parse().unwrap()];
        assert_eq!(multicast_addresses(&cards), expected);
    }

    #[test]
    fn token_names_channel_and_publisher() {
        let (channel, node) = (SecretKey::generate().public(), SecretKey::generate().public());
        assert_eq!(engine::parse_token(&engine::token(channel, node)).unwrap(), (channel, node));
        assert!(engine::parse_token("llng1:abc").is_err());
    }
}
