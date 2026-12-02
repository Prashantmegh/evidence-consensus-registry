"""
Deployment and post-deploy verification script for EvidenceConsensusRegistry.

Compatible with genlayer-py >= 0.19.2 (fee-aware ConsensusMain & legacy localnet).

Usage:
    python scripts/deploy.py --network localnet
    python scripts/deploy.py --network studionet
    python scripts/deploy.py --network testnet-bradbury --private-key 0x...
"""

import argparse
import json
import os
import time
from pathlib import Path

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


NETWORKS = {
    "localnet": localnet,
    "studio-devnet": studio_devnet,
    "studionet": studionet,
    "testnet-asimov": testnet_asimov,
    "testnet-bradbury": testnet_bradbury,
    "testnet-clarke": testnet_clarke,
}


def extract_address(receipt: dict) -> str:
    if receipt.get("to_address"):
        return str(receipt["to_address"])
    if "tx_data_decoded" in receipt and "contract_address" in receipt["tx_data_decoded"]:
        return str(receipt["tx_data_decoded"]["contract_address"])
    if "data" in receipt and "contract_address" in receipt["data"]:
        return str(receipt["data"]["contract_address"])
    raise RuntimeError(f"Could not extract contract_address from receipt: {receipt}")


def _maybe_fund_ephemeral_account(client, network: str, address: str) -> None:
    if network not in ("localnet", "studionet"):
        return
    if client.get_balance(address) > 0:
        return
    print(f"Funding ephemeral account {address} on {network} via sim_fundAccount...")
    client.provider.make_request("sim_fundAccount", [address, 100 * 10**18])
    time.sleep(2)


def _estimate_fees_if_supported(client):
    try:
        policy = client.get_current_fee_policy()
        if policy.get("enabled"):
            return client.estimate_transaction_fees()
    except Exception:
        pass
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy EvidenceConsensusRegistry")
    parser.add_argument("--network", choices=list(NETWORKS.keys()), default="studionet")
    parser.add_argument("--rpc", default=None, help="Optional custom RPC endpoint")
    parser.add_argument(
        "--private-key",
        default=os.getenv("GENLAYER_PRIVATE_KEY"),
        help="Account private key (or set GENLAYER_PRIVATE_KEY env var)",
    )
    parser.add_argument(
        "--require-https",
        action="store_true",
        help="Enforce HTTPS-only evidence URLs",
    )
    parser.add_argument(
        "--max-attempts",
        type=int,
        default=5,
        help="Max evaluation attempts per claim (1..25)",
    )
    args = parser.parse_args()

    contract_path = (
        Path(__file__).resolve().parent.parent / "contracts" / "evidence_consensus_registry.py"
    )
    contract_code = contract_path.read_text(encoding="utf-8")

    account = create_account(args.private_key) if args.private_key else create_account()
    client = create_client(chain=NETWORKS[args.network], endpoint=args.rpc, account=account)

    if not args.private_key:
        _maybe_fund_ephemeral_account(client, args.network, account.address)

    fees = _estimate_fees_if_supported(client)
    print(f"Deploying EvidenceConsensusRegistry to {args.network} from {account.address}...")
    tx_hash = client.deploy_contract(
        code=contract_code,
        args=[args.require_https, args.max_attempts],
        fees=fees,
    )
    print(f"Deploy tx hash: {tx_hash}")

    receipt = client.wait_for_transaction_receipt(transaction_hash=tx_hash)
    contract_address = extract_address(receipt)
    print(f"Deployed at: {contract_address}")
    print(f"Lifecycle: {receipt.get('lifecycle')}")

    stats = client.read_contract(
        address=contract_address,
        function_name="get_registry_stats",
    )
    print("Initial registry stats:")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
