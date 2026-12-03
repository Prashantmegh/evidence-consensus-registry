"""Verified GenLayer Python SDK wrapper for Verity Protocol."""

from __future__ import annotations

import re
from typing import Any, Literal

from genlayer_py import (
    create_account,
    create_client,
    localnet,
    studio_devnet,
    studionet,
    testnet_asimov,
    testnet_bradbury,
    testnet_clarke,
)

from config import DashboardConfig

NETWORKS: dict[str, Any] = {
    "localnet": localnet,
    "studio-devnet": studio_devnet,
    "studionet": studionet,
    "testnet-asimov": testnet_asimov,
    "testnet-bradbury": testnet_bradbury,
    "testnet-clarke": testnet_clarke,
}

_SENSITIVE_HEX_RE = re.compile(r"\b(?:0x)?[0-9a-fA-F]{64}\b")


class GenLayerServiceError(RuntimeError):
    """Base error raised by the GenLayer dashboard client."""


class SigningDisabledError(GenLayerServiceError):
    """Raised when a write action is attempted without an authorized server key."""


class RPCConnectionError(GenLayerServiceError):
    """Raised when an RPC request to GenLayer fails or returns invalid data."""


class TransactionTimeoutError(GenLayerServiceError):
    """Raised when transaction consensus polling exceeds configured retries."""


def sanitize_error_message(exc: Exception) -> str:
    """Strip potential 32-byte hex key material before surfacing error details."""
    raw = str(exc) or type(exc).__name__
    return _SENSITIVE_HEX_RE.sub("[redacted-hex]", raw)


class GenLayerContractClient:
    """Thin wrapper over genlayer_py supporting read-only and server-signed writes."""

    def __init__(
        self,
        config: DashboardConfig,
        *,
        client_factory: Any = None,
        account_factory: Any = None,
    ) -> None:
        self.config = config
        if config.network_name not in NETWORKS:
            raise ValueError(f"Unsupported network: {config.network_name}")

        make_client = client_factory or create_client
        make_account = account_factory or create_account
        self._chain = NETWORKS[config.network_name]

        if config.has_signing_key:
            try:
                signing_account = make_account(config.private_key)
            except Exception as exc:
                raise GenLayerServiceError(
                    f"Invalid server signing key configuration: {type(exc).__name__}"
                ) from exc
            self._signer_address: str | None = str(signing_account.address)
            caller_account = signing_account
        else:
            # genlayer_py.read_contract requires a connected account object for `from`
            # even on read-only eth/gen calls; keep signing disabled on the wrapper.
            self._signer_address = None
            caller_account = make_account()

        client_kwargs: dict[str, Any] = {"chain": self._chain, "account": caller_account}
        if config.rpc_url:
            client_kwargs["endpoint"] = config.rpc_url
        self._client = make_client(**client_kwargs)

    @property
    def contract_address(self) -> str:
        return self.config.contract_address

    @property
    def wallet_address(self) -> str | None:
        """Return server signer address, or None in read-only mode."""
        return self._signer_address

    @property
    def can_sign(self) -> bool:
        return self._signer_address is not None and not self.config.remote_signing_blocked

    def get_chain_id(self) -> int:
        try:
            raw = self._client.provider.make_request("eth_chainId", [])
        except Exception as exc:
            raise RPCConnectionError(f"RPC chain ID probe failed: {sanitize_error_message(exc)}") from exc

        result = raw.get("result") if isinstance(raw, dict) else raw
        if isinstance(result, str) and result.startswith("0x"):
            return int(result, 16)
        if isinstance(result, int):
            return result
        raise RPCConnectionError(f"Unexpected eth_chainId response: {result!r}")

    def get_wallet_balance_wei(self) -> int | None:
        if not self._signer_address:
            return None
        try:
            return int(self._client.get_balance(self._signer_address))
        except Exception as exc:
            raise RPCConnectionError(f"Failed to query wallet balance: {sanitize_error_message(exc)}") from exc

    def is_fee_policy_enabled(self) -> bool:
        try:
            policy = self._client.get_current_fee_policy()
            return bool(isinstance(policy, dict) and policy.get("enabled"))
        except Exception:
            return False

    def estimate_fees(self) -> Any:
        try:
            if self.is_fee_policy_enabled():
                return self._client.estimate_transaction_fees()
        except Exception as exc:
            raise RPCConnectionError(f"Fee estimation failed: {sanitize_error_message(exc)}") from exc
        return None

    def read_contract(self, function_name: str, args: list[Any] | None = None) -> Any:
        try:
            return self._client.read_contract(
                address=self.contract_address,
                function_name=function_name,
                args=args if args is not None else [],
            )
        except Exception as exc:
            raise RPCConnectionError(
                f"Contract read '{function_name}' failed: {sanitize_error_message(exc)}"
            ) from exc

    def write_contract_and_wait(
        self,
        function_name: str,
        args: list[Any],
        *,
        wait_until: Literal["decided", "finalized"] = "decided",
    ) -> tuple[str, dict[str, Any]]:
        if not self._signer_address:
            raise SigningDisabledError(
                "No server signing key configured. Set GENLAYER_PRIVATE_KEY in the server environment."
            )
        if self.config.remote_signing_blocked:
            raise SigningDisabledError(
                "Unauthenticated remote signing is disabled. Configure VERITY_DASHBOARD_ACCESS_TOKEN "
                "or bind the dashboard to localhost."
            )

        fees = self.estimate_fees()
        try:
            tx_hash = self._client.write_contract(
                address=self.contract_address,
                function_name=function_name,
                args=args,
                fees=fees,
            )
        except Exception as exc:
            raise RPCConnectionError(
                f"Contract write '{function_name}' submission failed: {sanitize_error_message(exc)}"
            ) from exc

        tx_hash_str = tx_hash.hex() if hasattr(tx_hash, "hex") else str(tx_hash)
        try:
            receipt = self._client.wait_for_transaction_receipt(
                transaction_hash=tx_hash_str,
                wait_until=wait_until,
                interval=self.config.tx_wait_interval_ms,
                retries=self.config.tx_wait_retries,
            )
        except TimeoutError as exc:
            raise TransactionTimeoutError(
                f"Timed out waiting for consensus on transaction {tx_hash_str}."
            ) from exc
        except Exception as exc:
            msg = sanitize_error_message(exc)
            if "timeout" in msg.lower() or "retries" in msg.lower():
                raise TransactionTimeoutError(
                    f"Timed out waiting for consensus on transaction {tx_hash_str}: {msg}"
                ) from exc
            raise RPCConnectionError(
                f"Failed waiting for receipt of {tx_hash_str}: {msg}"
            ) from exc

        receipt_dict = dict(receipt) if isinstance(receipt, dict) else {"raw": receipt}
        return tx_hash_str, receipt_dict
