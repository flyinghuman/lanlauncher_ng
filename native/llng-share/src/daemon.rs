//! Control by LLNG: one JSON command per line on stdin, one JSON reply per line on stdout.
//! The program ends when stdin closes, so it never outlives the launcher.

use std::{collections::HashSet, net::SocketAddr, path::PathBuf, sync::Arc};

use anyhow::Result;
use iroh::EndpointId;
use serde::Deserialize;
use serde_json::{Value, json};
use tokio::{
    io::{AsyncBufReadExt, BufReader},
    task::JoinSet,
};

use crate::engine::{Engine, Seed};

#[derive(Deserialize)]
#[serde(tag = "cmd", rename_all = "snake_case")]
enum Command {
    Node,
    Status,
    Publish {
        name: String,
        folder: PathBuf,
        allow: Option<HashSet<EndpointId>>,
        #[serde(default)]
        exclude: Vec<String>,
    },
    Subscribe {
        name: String,
        token: String,
        folder: PathBuf,
        #[serde(default)]
        addrs: Vec<SocketAddr>,
    },
    Seeds { seeds: Vec<Seed> },
    Check { name: String },
    Hold { name: String },
    Release { name: String },
    Pause { name: String },
    Remove { name: String },
}

async fn execute(engine: &Engine, command: Command) -> Result<Value> {
    Ok(match command {
        Command::Node => {
            let port = engine.endpoint.bound_sockets().iter().find(|a| a.is_ipv4()).map_or(0, |a| a.port());
            let nearby: Vec<Value> =
                engine.nearby().into_iter().map(|(id, addrs)| json!({"id": id.to_string(), "addrs": addrs})).collect();
            json!({"node": engine.endpoint.id().to_string(), "port": port, "nearby": nearby})
        }
        Command::Status => json!({"channels": engine.status()}),
        Command::Publish { name, folder, allow, exclude } => {
            json!({"token": engine.publish(&name, folder, allow, exclude).await?})
        }
        Command::Seeds { seeds } => {
            engine.set_seeds(seeds);
            json!({})
        }
        Command::Check { name } => {
            engine.check(&name)?;
            json!({})
        }
        Command::Subscribe { name, token, folder, addrs } => {
            engine.subscribe(&name, &token, folder, addrs).await?;
            json!({})
        }
        Command::Hold { name } => json!({"revision": engine.hold(&name).await?}),
        Command::Release { name } => {
            engine.release(&name)?;
            json!({})
        }
        Command::Pause { name } => {
            engine.pause(&name).await?;
            json!({})
        }
        Command::Remove { name } => {
            engine.remove(&name).await?;
            json!({})
        }
    })
}

/// The reply to one line, carrying the caller's `id`.
async fn reply(engine: &Engine, line: &str) -> Value {
    let request: Value = serde_json::from_str(line).unwrap_or(Value::Null);
    let id = request.get("id").cloned().unwrap_or(Value::Null);
    let result = match serde_json::from_value::<Command>(request) {
        Ok(command) => execute(engine, command).await,
        Err(err) => Err(err.into()),
    };
    match result {
        Ok(mut value) => {
            value["id"] = id;
            value["ok"] = true.into();
            value
        }
        Err(err) => json!({"id": id, "ok": false, "error": format!("{err:#}")}),
    }
}

/// Every command runs on its own, so that a long one (hashing a new game) holds up neither
/// `status` nor work on other channels. Replies come in the order they are ready.
pub async fn run(engine: Arc<Engine>) -> Result<()> {
    let mut lines = BufReader::new(tokio::io::stdin()).lines();
    let mut running = JoinSet::new();
    while let Some(line) = lines.next_line().await? {
        let engine = engine.clone();
        running.spawn(async move { println!("{}", reply(&engine, &line).await) });
        while running.try_join_next().is_some() {}
    }
    while running.join_next().await.is_some() {}
    Ok(())
}
