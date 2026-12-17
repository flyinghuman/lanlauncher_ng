"""Sync provider construction based on runtime configuration."""

from __future__ import annotations

from src.core.config.loader import AppConfig
from src.core.sync.provider import NoopSyncProvider, SyncProvider
from src.core.sync.resilio_provider import ResilioSyncProvider
from src.core.sync.share_provider import ShareSyncProvider


def create_share_provider(config: AppConfig) -> ShareSyncProvider:
    return ShareSyncProvider(
        binary_path=config.share_binary_path,
        state_dir=config.share_state_dir,
        log_path=config.share_log_path,
        repo_root=config.repo_root,
        listen_port=config.share_listen_port,
        network=config.share_network,
    )


def create_sync_provider(config: AppConfig) -> SyncProvider:
    provider = config.sync_provider.lower()
    if provider in {"iroh", "ouisync", "syncthing"}:
        return create_share_provider(config)
    if provider == "resilio":
        return ResilioSyncProvider(
            binary_path=config.sync_binary_path,
            config_path=config.sync_config_path,
            pid_path=config.sync_pid_path,
            log_path=config.sync_log_path,
            license_key_path=config.sync_license_key_path,
            api_url=config.sync_api_url,
            api_key=config.sync_api_key,
            request_timeout_seconds=config.sync_request_timeout_seconds,
            retry_count=config.sync_retry_count,
            startup_retry_seconds=config.sync_startup_retry_seconds,
        )
    return NoopSyncProvider()
