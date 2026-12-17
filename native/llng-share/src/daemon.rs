//! Control by LLNG: one JSON command per line on stdin, one JSON reply per line on stdout.
//! The program ends when stdin closes, so it never outlives the launcher.

use std::{collections::HashSet, net::SocketAddr, path::PathBuf};

use anyhow::Result;
use iroh::EndpointId;
use serde::Deserialize;
use serde_json::{Value, json};
use tokio::io::{AsyncBufReadExt, BufReader};

use crate::engine::Engine;

#[derive(Deserialize)]
#[serde(tag = "cmd", rename_all = "snake_case")]
enum Command {
    Node,
    Status,
    Publish { name: String, folder: PathBuf, allow: Option<HashSet<EndpointId>> },
    Subscribe {
        name: String,
        token: String,
        folder: PathBuf,
        #[serde(default)]
        addrs: Vec<SocketAddr>,
    },
    Pause { name: String },
    Remove { name: String },
}

async fn execute(engine: &Engine, command: Command) -> Result<Value> {
    Ok(match command {
        Command::Node => json!({"node": engine.endpoint.id().to_string()}),
        Command::Status => json!({"channels": engine.status()}),
        Command::Publish { name, folder, allow } => json!({"token": engine.publish(&name, folder, allow).await?}),
        Command::Subscribe { name, token, folder, addrs } => {
            engine.subscribe(&name, &token, folder, addrs).await?;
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

pub async fn run(engine: &Engine) -> Result<()> {
    let mut lines = BufReader::new(tokio::io::stdin()).lines();
    while let Some(line) = lines.next_line().await? {
        println!("{}", reply(engine, &line).await);
    }
    Ok(())
}
