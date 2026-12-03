"""Server-side configuration for the Verity Protocol dashboard."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

DEFAULT_CONTRACT_ADDRESS = "0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb"
DEFAULT_NETWORK = "studionet"
DEFAULT_SERVER_HOST = "127.0.0.1"
DEFAULT_SERVER_PORT = 8501
DEFAULT_TX_WAIT_INTERVAL_MS = 3000
DEFAULT_TX_WAIT_RETRIES = 60
DEFAULT_PAGE_SIZE = 10
DEFAULT_RECENT_ACTIVITY_LIMIT = 10
DEFAULT_MAX_SUBMISSIONS_PER_HOUR = 10
DEFAULT_MIN_SUBMIT_COOLDOWN_SECONDS = 10

GITHUB_REPO_URL = "https://github.com/Prashantmegh/verity-protocol"

MIN_CLAIM_LEN = 10
MAX_CLAIM_LEN = 2000
MIN_CRITERIA_LEN = 10
MAX_CRITERIA_LEN = 2000
MIN_EVIDENCE_URLS = 1
MAX_EVIDENCE_URLS = 10
MAX_URL_LEN = 512

NETWORK_CHAIN_IDS: dict[str, int] = {
    "studionet": 61999,
    "localnet": 61999,
    "studio-devnet": 61999,
    "testnet-bradbury": 4221,
    "testnet-clarke": 4221,
    "testnet-asimov": 4221,
}

_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
_PRIVATE_KEY_RE = re.compile(r"^(0x)?[0-9a-fA-F]{64}$")


def is_valid_hex_address(value: str) -> bool:
    """Return True if value is a valid 20-byte 0x-prefixed hex address."""
    return isinstance(value, str) and bool(_ADDRESS_RE.match(value.strip()))


def is_local_bind_host(host: str) -> bool:
    """Return True when the dashboard host binds strictly to loopback."""
    normalized = host.strip().lower()
    return normalized in {"127.0.0.1", "localhost", "::1"}


def _parse_int_env(name: str, default: int, *, min_val: int, max_val: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        parsed = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if parsed < min_val or parsed > max_val:
        raise ValueError(f"{name} must be between {min_val} and {max_val}")
    return parsed


def _parse_bool_env(name: str, default: bool = False) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean value")


@dataclass(frozen=True)
class DashboardConfig:
    """Runtime settings read strictly from server environment variables."""

    network_name: str
    chain_id: int
    contract_address: str
    rpc_url: str | None
    private_key: str
    dashboard_access_token: str
    server_host: str
    server_port: int
    tx_wait_interval_ms: int
    tx_wait_retries: int
    page_size: int
    recent_activity_limit: int
    allow_unauthenticated_remote_writes: bool
    max_submissions_per_hour: int = DEFAULT_MAX_SUBMISSIONS_PER_HOUR
    min_submit_cooldown_seconds: int = DEFAULT_MIN_SUBMIT_COOLDOWN_SECONDS

    @property
    def has_signing_key(self) -> bool:
        return bool(self.private_key)

    @property
    def is_local_host(self) -> bool:
        return is_local_bind_host(self.server_host)

    @property
    def requires_dashboard_auth(self) -> bool:
        return bool(self.dashboard_access_token)

    @property
    def remote_signing_blocked(self) -> bool:
        """Block unauthenticated signing when configured for non-localhost binding."""
        return (
            self.has_signing_key
            and not self.is_local_host
            and not self.requires_dashboard_auth
            and not self.allow_unauthenticated_remote_writes
        )

    def __repr__(self) -> str:
        return (
            f"DashboardConfig(network_name={self.network_name!r}, "
            f"chain_id={self.chain_id!r}, "
            f"contract_address={self.contract_address!r}, "
            f"rpc_url={self.rpc_url!r}, "
            f"has_signing_key={self.has_signing_key!r}, "
            f"requires_dashboard_auth={self.requires_dashboard_auth!r}, "
            f"server_host={self.server_host!r}, "
            f"server_port={self.server_port!r})"
        )


def load_config() -> DashboardConfig:
    """Load and validate server-side configuration from environment variables."""
    network_name = os.getenv("VERITY_NETWORK", DEFAULT_NETWORK).strip().lower() or DEFAULT_NETWORK
    if network_name not in NETWORK_CHAIN_IDS:
        supported = ", ".join(sorted(NETWORK_CHAIN_IDS.keys()))
        raise ValueError(f"Unsupported VERITY_NETWORK '{network_name}'. Supported: {supported}")

    contract_addr = os.getenv("VERITY_CONTRACT_ADDRESS", DEFAULT_CONTRACT_ADDRESS).strip()
    if not is_valid_hex_address(contract_addr):
        raise ValueError("VERITY_CONTRACT_ADDRESS must be a valid 20-byte 0x hex address.")

    raw_rpc = os.getenv("VERITY_RPC_URL", "").strip()
    rpc_url = raw_rpc or None
    if rpc_url is not None and not (
        rpc_url.startswith("https://") or rpc_url.startswith("http://127.0.0.1")
        or rpc_url.startswith("http://localhost")
    ):
        raise ValueError("VERITY_RPC_URL must use https:// (or localhost http:// for localnet).")

    private_key = os.getenv("GENLAYER_PRIVATE_KEY", "").strip()
    if private_key and not _PRIVATE_KEY_RE.match(private_key):
        raise ValueError("GENLAYER_PRIVATE_KEY must be a valid 32-byte hex string.")

    access_token = os.getenv("VERITY_DASHBOARD_ACCESS_TOKEN", "").strip()
    server_host = os.getenv("VERITY_SERVER_HOST", DEFAULT_SERVER_HOST).strip() or DEFAULT_SERVER_HOST
    server_port = _parse_int_env("VERITY_SERVER_PORT", DEFAULT_SERVER_PORT, min_val=1, max_val=65535)
    wait_interval_ms = _parse_int_env(
        "VERITY_TX_WAIT_INTERVAL_MS",
        DEFAULT_TX_WAIT_INTERVAL_MS,
        min_val=500,
        max_val=30000,
    )
    wait_retries = _parse_int_env(
        "VERITY_TX_WAIT_RETRIES",
        DEFAULT_TX_WAIT_RETRIES,
        min_val=1,
        max_val=300,
    )
    page_size = _parse_int_env(
        "VERITY_EXPLORER_PAGE_SIZE",
        DEFAULT_PAGE_SIZE,
        min_val=1,
        max_val=100,
    )
    recent_limit = _parse_int_env(
        "VERITY_RECENT_ACTIVITY_LIMIT",
        DEFAULT_RECENT_ACTIVITY_LIMIT,
        min_val=1,
        max_val=50,
    )
    allow_remote_writes = _parse_bool_env("VERITY_ALLOW_UNAUTHENTICATED_REMOTE_WRITES", False)
    max_submissions_per_hour = _parse_int_env(
        "VERITY_MAX_SUBMISSIONS_PER_HOUR",
        DEFAULT_MAX_SUBMISSIONS_PER_HOUR,
        min_val=1,
        max_val=1000,
    )
    min_submit_cooldown_seconds = _parse_int_env(
        "VERITY_MIN_SUBMIT_COOLDOWN_SECONDS",
        DEFAULT_MIN_SUBMIT_COOLDOWN_SECONDS,
        min_val=0,
        max_val=3600,
    )

    return DashboardConfig(
        network_name=network_name,
        chain_id=NETWORK_CHAIN_IDS[network_name],
        contract_address=contract_addr,
        rpc_url=rpc_url,
        private_key=private_key,
        dashboard_access_token=access_token,
        server_host=server_host,
        server_port=server_port,
        tx_wait_interval_ms=wait_interval_ms,
        tx_wait_retries=wait_retries,
        page_size=page_size,
        recent_activity_limit=recent_limit,
        allow_unauthenticated_remote_writes=allow_remote_writes,
        max_submissions_per_hour=max_submissions_per_hour,
        min_submit_cooldown_seconds=min_submit_cooldown_seconds,
    )
