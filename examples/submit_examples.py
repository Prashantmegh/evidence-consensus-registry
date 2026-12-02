"""
Example CLI script to submit and inspect claims on a deployed EvidenceConsensusRegistry.

Compatible with genlayer-py >= 0.19.2.

Usage:
    python examples/submit_examples.py --network studionet --contract 0x... --index 0
    python examples/submit_examples.py --network localnet --contract 0x... --all --skip-duplicates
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


def _maybe_fund_ephemeral_account(client, network: str, address: str) -> None:
    if network not in ("localnet", "studionet"):
        return
    if client.get_balance(address) > 0:
        return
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
    parser = argparse.ArgumentParser(description="Submit example claims to EvidenceConsensusRegistry")
    parser.add_argument("--network", choices=list(NETWORKS.keys()), default="studionet")
    parser.add_argument("--contract", required=True, help="Deployed contract address (0x...)")
    parser.add_argument(
        "--private-key",
        default=os.getenv("GENLAYER_PRIVATE_KEY"),
        help="Hex private key (ephemeral account used if omitted)",
    )
    parser.add_argument("--index", type=int, default=0, help="Example index from example_claims.json")
    parser.add_argument("--all", action="store_true", help="Submit all examples in example_claims.json")
    parser.add_argument(
        "--skip-duplicates",
        action="store_true",
        help="Skip examples whose content fingerprint already exists on-chain",
    )
    args = parser.parse_args()

    account = create_account(args.private_key) if args.private_key else create_account()
    client = create_client(chain=NETWORKS[args.network], account=account)

    if not args.private_key:
        _maybe_fund_ephemeral_account(client, args.network, account.address)

    examples_path = Path(__file__).resolve().parent / "example_claims.json"
    examples = json.loads(examples_path.read_text(encoding="utf-8"))
    selected = examples if args.all else [examples[args.index]]

    for item in selected:
        existing_id = client.read_contract(
            address=args.contract,
            function_name="find_claim_by_fingerprint",
            args=[
                item["claim_text"],
                item["evidence_urls"],
                item["evaluation_criteria"],
            ],
        )
        if existing_id and args.skip_duplicates:
            print(f"\n=== Skipping duplicate: {item['name']} (existing claim_id={existing_id}) ===")
            continue

        print(f"\n=== Submitting: {item['name']} ===")
        fees = _estimate_fees_if_supported(client)
        tx_hash = client.write_contract(
            address=args.contract,
            function_name="submit_and_evaluate_claim",
            args=[
                item["claim_text"],
                item["evidence_urls"],
                item["evaluation_criteria"],
            ],
            fees=fees,
        )
        print(f"Transaction sent: {tx_hash}")

        receipt = client.wait_for_transaction_receipt(transaction_hash=tx_hash)
        print(f"Consensus lifecycle: {receipt.get('lifecycle')}")

        claim_id = client.read_contract(
            address=args.contract,
            function_name="find_claim_by_fingerprint",
            args=[
                item["claim_text"],
                item["evidence_urls"],
                item["evaluation_criteria"],
            ],
        )
        if claim_id:
            claim = client.read_contract(
                address=args.contract,
                function_name="get_claim",
                args=[claim_id],
            )
            print(json.dumps(claim, indent=2))


if __name__ == "__main__":
    main()
