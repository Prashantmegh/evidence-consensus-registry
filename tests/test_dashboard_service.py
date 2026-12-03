"""Unit, security, mocked-contract, and Streamlit AppTest tests for the Verity dashboard."""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from config import DEFAULT_CONTRACT_ADDRESS, DashboardConfig, load_config
from services.claim_service import (
    ClaimService,
    InsufficientBalanceError,
    RateLimitExceededError,
    RegistryPausedError,
    SubmissionRateLimiter,
    ValidationError,
    build_default_evaluation_criteria,
    compute_content_fingerprint,
    describe_claim_outcome,
    normalize_claim_record,
    parse_evidence_urls_text,
    parse_urls_from_guided_fields,
    summarize_sources_by_stance,
    validate_claim_submission,
)
from services.genlayer_client import (
    GenLayerContractClient,
    RPCConnectionError,
    SigningDisabledError,
    TransactionTimeoutError,
    sanitize_error_message,
)


@dataclass
class _FakeAccount:
    address: str


class _FakeProvider:
    def __init__(self, chain_id_hex: str = "0xf22f", fail: bool = False) -> None:
        self.chain_id_hex = chain_id_hex
        self.fail = fail

    def make_request(self, method: str, params: list[Any]) -> dict[str, Any]:
        del params
        if self.fail:
            raise ConnectionError("RPC unreachable")
        if method == "eth_chainId":
            return {"jsonrpc": "2.0", "result": self.chain_id_hex, "id": 1}
        raise ValueError(f"Unexpected RPC method: {method}")


class _FakeGenLayerSDKClient:
    def __init__(
        self,
        *,
        chain_id_hex: str = "0xf22f",
        balance_wei: int = 10 * 10**18,
        fee_enabled: bool = True,
        fail_rpc: bool = False,
        timeout_receipt: bool = False,
    ) -> None:
        self.provider = _FakeProvider(chain_id_hex=chain_id_hex, fail=fail_rpc)
        self.balance_wei = balance_wei
        self.fee_enabled = fee_enabled
        self.fail_rpc = fail_rpc
        self.timeout_receipt = timeout_receipt
        self.read_calls: list[tuple[str, list[Any]]] = []
        self.write_calls: list[dict[str, Any]] = []
        self.wait_calls: list[dict[str, Any]] = []
        self.read_handlers: dict[str, Any] = {}
        self.receipt_payload: dict[str, Any] = {
            "lifecycle": {"state": "decided", "outcome": "accepted"},
            "txExecutionResultName": "FINISHED_WITH_RETURN",
        }

    def get_balance(self, account: str) -> int:
        del account
        return self.balance_wei

    def get_current_fee_policy(self) -> dict[str, Any]:
        return {"enabled": self.fee_enabled}

    def estimate_transaction_fees(self) -> dict[str, Any]:
        return {"max_fee": 1000}

    def read_contract(
        self,
        address: str,
        function_name: str,
        args: list[Any] | None = None,
    ) -> Any:
        del address
        if self.fail_rpc:
            raise ConnectionError("RPC read error")
        call_args = list(args or [])
        self.read_calls.append((function_name, call_args))
        handler = self.read_handlers.get(function_name)
        if callable(handler):
            return handler(call_args)
        return handler

    def write_contract(
        self,
        address: str,
        function_name: str,
        args: list[Any] | None = None,
        fees: Any = None,
    ) -> str:
        self.write_calls.append(
            {
                "address": address,
                "function_name": function_name,
                "args": list(args or []),
                "fees": fees,
            }
        )
        return "0x" + ("ab" * 32)

    def wait_for_transaction_receipt(
        self,
        transaction_hash: str,
        wait_until: str = "decided",
        interval: int = 3000,
        retries: int = 60,
    ) -> dict[str, Any]:
        self.wait_calls.append(
            {
                "transaction_hash": transaction_hash,
                "wait_until": wait_until,
                "interval": interval,
                "retries": retries,
            }
        )
        if self.timeout_receipt:
            raise TimeoutError("Timed out")
        return self.receipt_payload


def _sample_claim(
    claim_id: str = "ecr-000001-86f7647dc2",
    status: str = "ACCEPTED",
    confidence_bps: int = 9800,
    agreement_bps: int = 10000,
    injection_suspected: bool = False,
) -> dict[str, Any]:
    return {
        "claim_id": claim_id,
        "content_fingerprint": "f" * 64,
        "submitter": "0x1111111111111111111111111111111111111111",
        "evaluator": "0x2222222222222222222222222222222222222222",
        "claim_text": "IANA maintains example.org specifically for illustrative documentation.",
        "evaluation_criteria": "Accept if official sources confirm documentation purpose.",
        "evidence_urls": ["https://example.org/", "https://www.iana.org/domains/reserved"],
        "status": status,
        "confidence_bps": confidence_bps,
        "source_agreement_bps": agreement_bps,
        "available_sources": 1 if injection_suspected else 2,
        "unavailable_sources": 0,
        "contradictions_detected": False,
        "contradiction_summary": "",
        "rationale": "Verified from authoritative documentation sources.",
        "source_assessments": [
            {
                "url": "https://example.org/",
                "available": True,
                "http_status": 200,
                "verdict": "NEUTRAL" if injection_suspected else "SUPPORTS",
                "relevance_bps": 0 if injection_suspected else 9500,
                "injection_suspected": injection_suspected,
                "finding": "Excluded injection attempt." if injection_suspected else "Supports claim.",
            }
        ],
        "submitted_at": "2026-12-03T04:12:11Z",
        "evaluated_at": "2026-12-03T04:12:11Z",
        "evaluation_attempts": 1,
    }


def _make_config(
    *,
    private_key: str = "",
    server_host: str = "127.0.0.1",
    dashboard_access_token: str = "",
) -> DashboardConfig:
    return DashboardConfig(
        network_name="studionet",
        chain_id=61999,
        contract_address=DEFAULT_CONTRACT_ADDRESS,
        rpc_url=None,
        private_key=private_key,
        dashboard_access_token=dashboard_access_token,
        server_host=server_host,
        server_port=8501,
        tx_wait_interval_ms=3000,
        tx_wait_retries=60,
        page_size=10,
        recent_activity_limit=10,
        allow_unauthenticated_remote_writes=False,
    )


def test_load_config_defaults_and_secret_redaction(monkeypatch):
    monkeypatch.delenv("GENLAYER_PRIVATE_KEY", raising=False)
    monkeypatch.delenv("VERITY_CONTRACT_ADDRESS", raising=False)
    monkeypatch.delenv("VERITY_NETWORK", raising=False)
    monkeypatch.delenv("VERITY_DASHBOARD_ACCESS_TOKEN", raising=False)

    cfg = load_config()
    assert cfg.network_name == "studionet"
    assert cfg.chain_id == 61999
    assert cfg.contract_address == DEFAULT_CONTRACT_ADDRESS
    assert cfg.is_local_host is True
    assert cfg.has_signing_key is False

    secret = "0x" + ("12ab" * 16)
    monkeypatch.setenv("GENLAYER_PRIVATE_KEY", secret)
    monkeypatch.setenv("VERITY_DASHBOARD_ACCESS_TOKEN", "super-secret-passcode")
    cfg_with_secret = load_config()
    assert cfg_with_secret.has_signing_key is True
    assert secret not in repr(cfg_with_secret)
    assert "super-secret-passcode" not in repr(cfg_with_secret)
    assert secret not in sanitize_error_message(RuntimeError(f"Leak check {secret}"))


def test_load_config_validation_and_remote_signing_guard(monkeypatch):
    monkeypatch.setenv("VERITY_CONTRACT_ADDRESS", "not-an-address")
    with pytest.raises(ValueError, match="20-byte 0x hex"):
        load_config()

    monkeypatch.setenv("VERITY_CONTRACT_ADDRESS", DEFAULT_CONTRACT_ADDRESS)
    monkeypatch.setenv("VERITY_NETWORK", "unknown-chain")
    with pytest.raises(ValueError, match="Unsupported VERITY_NETWORK"):
        load_config()

    monkeypatch.setenv("VERITY_NETWORK", "studionet")
    monkeypatch.setenv("VERITY_RPC_URL", "http://public.example.com/rpc")
    with pytest.raises(ValueError, match="https://"):
        load_config()

    remote_unauth = _make_config(private_key="0x" + ("aa" * 32), server_host="0.0.0.0")
    assert remote_unauth.remote_signing_blocked is True

    remote_authed = _make_config(
        private_key="0x" + ("aa" * 32),
        server_host="0.0.0.0",
        dashboard_access_token="gate-token",
    )
    assert remote_authed.remote_signing_blocked is False


def test_validation_ssrf_and_fingerprint_parity():
    with pytest.raises(ValidationError, match="10–2000"):
        validate_claim_submission("Too short", ["https://example.org/"], "Accept if valid source confirms.")

    with pytest.raises(ValidationError, match="between 1 and 10"):
        validate_claim_submission(
            "Valid factual claim string here.",
            [f"https://example.org/{i}" for i in range(11)],
            "Accept if valid source confirms.",
        )

    for bad_url in [
        "http://localhost/secret",
        "https://127.0.0.1/status",
        "https://[::ffff:127.0.0.1]/admin",
        "https://0x7f.0.0.1/internal",
        "https://metadata.google.internal/computeMetadata",
        "https://service.local/api",
        "https://user:pass@example.org/page",
        "https://example.org/<script>",
        "ftp://example.org/file",
    ]:
        with pytest.raises(ValidationError):
            validate_claim_submission(
                "Valid factual claim string here.",
                [bad_url],
                "Accept if valid source confirms.",
            )

    with pytest.raises(ValidationError, match="https://"):
        validate_claim_submission(
            "Valid factual claim string here.",
            ["http://example.org/"],
            "Accept if valid source confirms.",
            require_https=True,
        )

    urls = parse_evidence_urls_text("https://www.iana.org/domains/reserved\n\nhttps://example.org\n")
    v1 = validate_claim_submission(
        "  IANA   maintains example.org for documentation.  ",
        urls,
        "Confirm official docs.",
    )
    v2 = validate_claim_submission(
        "IANA maintains example.org for documentation.",
        ["https://example.org/", "https://www.iana.org/domains/reserved"],
        "Confirm   official docs.",
    )
    assert v1.content_fingerprint == v2.content_fingerprint
    assert v1.content_fingerprint == compute_content_fingerprint(
        v1.claim_text, v1.evidence_urls, v1.evaluation_criteria
    )


def test_normalize_claim_never_promotes_inconclusive_to_accepted():
    raw = _sample_claim(status="INCONCLUSIVE", confidence_bps=5000, agreement_bps=0, injection_suspected=True)
    normalized = normalize_claim_record(raw)
    assert normalized["status"] == "INCONCLUSIVE"
    assert normalized["confidence_pct"] == 50.0
    assert normalized["source_agreement_pct"] == 0.0
    assert normalized["injection_flagged_count"] == 1
    assert normalized["source_assessments"][0]["injection_suspected"] is True


def test_genlayer_client_read_only_and_signing_paths():
    sdk = _FakeGenLayerSDKClient()
    ro_client = GenLayerContractClient(
        _make_config(),
        client_factory=lambda **kw: sdk,
        account_factory=lambda *a: _FakeAccount("0x" + ("99" * 20)),
    )
    assert ro_client.can_sign is False
    assert ro_client.wallet_address is None
    assert ro_client.get_chain_id() == 61999

    with pytest.raises(SigningDisabledError):
        ro_client.write_contract_and_wait("submit_and_evaluate_claim", ["c", ["https://example.org/"], "r"])

    signer_key = "0x" + ("aa" * 32)
    rw_client = GenLayerContractClient(
        _make_config(private_key=signer_key),
        client_factory=lambda **kw: sdk,
        account_factory=lambda *a: _FakeAccount("0x" + ("77" * 20)),
    )
    assert rw_client.can_sign is True
    tx_hash, receipt = rw_client.write_contract_and_wait(
        "submit_and_evaluate_claim", ["claim", ["https://example.org/"], "criteria"]
    )
    assert tx_hash.startswith("0x")
    assert receipt["lifecycle"]["outcome"] == "accepted"
    assert sdk.write_calls[0]["fees"] == {"max_fee": 1000}
    assert sdk.wait_calls[0]["retries"] == 60

    blocked_remote = GenLayerContractClient(
        _make_config(private_key=signer_key, server_host="0.0.0.0"),
        client_factory=lambda **kw: sdk,
        account_factory=lambda *a: _FakeAccount("0x" + ("77" * 20)),
    )
    with pytest.raises(SigningDisabledError, match="Unauthenticated remote signing"):
        blocked_remote.write_contract_and_wait("submit_and_evaluate_claim", [])


def test_genlayer_client_timeout_and_rpc_failures():
    timeout_sdk = _FakeGenLayerSDKClient(timeout_receipt=True)
    rw_client = GenLayerContractClient(
        _make_config(private_key="0x" + ("aa" * 32)),
        client_factory=lambda **kw: timeout_sdk,
        account_factory=lambda *a: _FakeAccount("0x" + ("77" * 20)),
    )
    with pytest.raises(TransactionTimeoutError, match="Timed out waiting"):
        rw_client.write_contract_and_wait("submit_and_evaluate_claim", [])

    broken_sdk = _FakeGenLayerSDKClient(fail_rpc=True)
    broken_client = GenLayerContractClient(
        _make_config(),
        client_factory=lambda **kw: broken_sdk,
        account_factory=lambda *a: _FakeAccount("0x" + ("77" * 20)),
    )
    with pytest.raises(RPCConnectionError):
        broken_client.read_contract("get_registry_stats")


def test_claim_service_reads_duplicates_and_submission_lifecycle():
    sdk = _FakeGenLayerSDKClient()
    sample_1 = _sample_claim("ecr-000001-1111111111", status="ACCEPTED")
    sample_2 = _sample_claim("ecr-000002-2222222222", status="INCONCLUSIVE", confidence_bps=5000, agreement_bps=0)
    sdk.read_handlers = {
        "get_registry_stats": {
            "total_claims": 2,
            "pending_claims": 0,
            "accepted_claims": 1,
            "rejected_claims": 0,
            "inconclusive_claims": 1,
            "paused": False,
            "require_https": False,
            "max_evaluation_attempts": 5,
            "owner": "0x" + ("11" * 20),
        },
        "list_claim_ids": lambda args: ["ecr-000001-1111111111", "ecr-000002-2222222222"][
            slice(args[0], args[0] + args[1])
        ],
        "get_claim": lambda args: sample_1 if args[0] == "ecr-000001-1111111111" else sample_2,
        "get_claim_assessments": lambda args: sample_2["source_assessments"],
        "claim_exists": lambda args: args[0] in {"ecr-000001-1111111111", "ecr-000002-2222222222"},
        "get_claims_by_submitter": ["ecr-000001-1111111111"],
        "find_claim_by_fingerprint": "",
    }
    client = GenLayerContractClient(
        _make_config(private_key="0x" + ("aa" * 32)),
        client_factory=lambda **kw: sdk,
        account_factory=lambda *a: _FakeAccount("0x" + ("77" * 20)),
    )
    service = ClaimService(client)

    conn = service.get_connection_status()
    assert conn.connected is True
    assert conn.signing_enabled is True
    assert conn.rpc_chain_id == 61999

    recent = service.get_recent_activity(limit=5)
    assert [c["claim_id"] for c in recent] == ["ecr-000002-2222222222", "ecr-000001-1111111111"]

    with pytest.raises(ValidationError):
        service.list_claim_ids(offset=-1, limit=10)
    with pytest.raises(ValidationError):
        service.get_claims_by_submitter("bad-address")

    # Duplicate check prevents write transaction
    sdk.read_handlers["find_claim_by_fingerprint"] = "ecr-000001-1111111111"
    dup = service.submit_and_evaluate_claim(
        "IANA maintains example.org specifically for illustrative documentation.",
        ["https://example.org/"],
        "Confirm official docs.",
    )
    assert dup.outcome == "DUPLICATE"
    assert dup.tx_hash == ""
    assert sdk.write_calls == []

    # Fresh submission resolves INCONCLUSIVE even though consensus tx lifecycle is 'accepted'
    lookup_calls = {"n": 0}

    def _find_after_write(_args):
        lookup_calls["n"] += 1
        return "" if lookup_calls["n"] == 1 else "ecr-000002-2222222222"

    sdk.read_handlers["find_claim_by_fingerprint"] = _find_after_write
    submitted = service.submit_and_evaluate_claim(
        "Claim resolved inconclusive by contract.",
        ["https://example.org/"],
        "Accept only if source confirms.",
    )
    assert submitted.outcome == "SUBMITTED"
    assert submitted.claim_id == "ecr-000002-2222222222"
    assert submitted.claim_record is not None
    assert submitted.claim_record["status"] == "INCONCLUSIVE"
    assert len(sdk.write_calls) == 1

    # Paused & zero-balance protections
    sdk.read_handlers["get_registry_stats"]["paused"] = True
    with pytest.raises(RegistryPausedError):
        service.submit_and_evaluate_claim("Valid claim text here.", ["https://example.org/"], "Valid criteria.")

    sdk.read_handlers["get_registry_stats"]["paused"] = False
    sdk.read_handlers["find_claim_by_fingerprint"] = ""
    sdk.balance_wei = 0
    with pytest.raises(InsufficientBalanceError):
        service.submit_and_evaluate_claim("Valid claim text here.", ["https://example.org/"], "Valid criteria.")


def test_streamlit_app_renders_read_only_and_auth_gate(monkeypatch):
    sdk = _FakeGenLayerSDKClient()
    sample = _sample_claim(
        "ecr-000002-0ac5731172",
        status="INCONCLUSIVE",
        confidence_bps=5000,
        agreement_bps=0,
        injection_suspected=True,
    )
    sdk.read_handlers = {
        "get_registry_stats": {
            "total_claims": 1,
            "pending_claims": 0,
            "accepted_claims": 0,
            "rejected_claims": 0,
            "inconclusive_claims": 1,
            "paused": False,
            "require_https": False,
            "max_evaluation_attempts": 5,
            "owner": "0x" + ("11" * 20),
        },
        "list_claim_ids": ["ecr-000002-0ac5731172"],
        "get_claim": sample,
        "get_claim_assessments": sample["source_assessments"],
        "claim_exists": True,
        "get_claims_by_submitter": ["ecr-000002-0ac5731172"],
        "find_claim_by_fingerprint": "",
    }

    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    monkeypatch.delenv("GENLAYER_PRIVATE_KEY", raising=False)
    monkeypatch.delenv("VERITY_DASHBOARD_ACCESS_TOKEN", raising=False)
    st.cache_resource.clear()
    st.cache_data.clear()

    with (
        patch("services.genlayer_client.create_client", return_value=sdk),
        patch(
            "services.genlayer_client.create_account",
            return_value=_FakeAccount("0x" + ("88" * 20)),
        ),
    ):
        # 1. Default Ordinary-User (Simple) Mode
        at = AppTest.from_file(app_path, default_timeout=15)
        at.run()
        assert not at.exception
        assert "Verity Protocol" in [t.value for t in at.title]
        metric_labels = {m.label: m.value for m in at.metric}
        assert metric_labels["Total Checked"] == "1"
        assert metric_labels["Unable to Confirm"] == "1"

        # Guided verification fields are plain-language and require no manual criteria
        area_labels = [a.label for a in at.text_area]
        input_labels = [i.label for i in at.text_input]
        assert any("What do you want to verify?" in lbl for lbl in area_labels)
        assert any("Source URL" in lbl for lbl in input_labels)
        assert not any("evaluation criteria" in lbl.lower() for lbl in area_labels)
        assert not any("Claim ID" in lbl for lbl in input_labels)

        # Open claim in Simple Explore Verified Claims view and Recent Activity
        at.button(key="simple_explorer_open_btn").click().run()
        assert not at.exception
        at.button(key="open_recent_detail_btn").click().run()
        assert not at.exception
        info_text = "\n".join(i.value for i in at.info)
        assert "Read-Only Browsing Mode" in info_text
        warnings_text = "\n".join(w.value for w in at.warning)
        assert "INCONCLUSIVE is never an acceptance" in warnings_text
        assert "Untrusted Instructions Excluded" in warnings_text
        captions_text = "\n".join(c.value for c in at.caption)
        assert "not guaranteed truth" in captions_text

        # 2. Switch to Advanced / Developer Mode
        at.toggle(key="verity_advanced_mode").set_value(True).run()
        assert not at.exception
        adv_area_labels = [a.label for a in at.text_area]
        adv_input_labels = [i.label for i in at.text_input]
        assert any("Custom evaluation criteria" in lbl for lbl in adv_area_labels)
        assert any("Search by Claim ID" in lbl for lbl in adv_input_labels)

        at.button(key="explorer_inspect_btn").click().run()
        assert not at.exception
        assert "Developer & Audit Details" in [s.value for s in at.subheader]

        # 3. Auth gate enabled when VERITY_DASHBOARD_ACCESS_TOKEN is configured
        monkeypatch.setenv("VERITY_DASHBOARD_ACCESS_TOKEN", "op-passcode-123")
        at_auth = AppTest.from_file(app_path, default_timeout=15)
        at_auth.run()
        assert not at_auth.exception
        assert len(at_auth.text_input) == 1
        assert "private key" in at_auth.text_input[0].label.lower()
        assert "never" in at_auth.text_input[0].label.lower()


def test_guided_criteria_stance_grouping_and_rate_limiter():
    short_crit = build_default_evaluation_criteria(
        "IANA maintains example.org for documentation.",
        preset_key="announcement",
    )
    assert 10 <= len(short_crit) <= 2000
    assert "official release notes" in short_crit.lower()

    long_claim = "A" * 2000
    long_crit = build_default_evaluation_criteria(long_claim, preset_key="general")
    assert 10 <= len(long_crit) <= 2000

    combined_urls = parse_urls_from_guided_fields(
        "https://example.org/",
        "https://www.iana.org/domains/reserved\n",
    )
    assert combined_urls == ["https://example.org/", "https://www.iana.org/domains/reserved"]

    mixed_claim = _sample_claim("ecr-000003-3333333333", status="INCONCLUSIVE", confidence_bps=5000)
    mixed_claim["source_assessments"] = [
        {
            "url": "https://a.example.org/",
            "available": True,
            "http_status": 200,
            "verdict": "SUPPORTS",
            "relevance_bps": 9000,
            "injection_suspected": False,
            "finding": "Supports.",
        },
        {
            "url": "https://b.example.org/",
            "available": True,
            "http_status": 200,
            "verdict": "REFUTES",
            "relevance_bps": 9000,
            "injection_suspected": False,
            "finding": "Contradicts.",
        },
        {
            "url": "https://c.example.org/",
            "available": False,
            "http_status": 404,
            "verdict": "UNAVAILABLE",
            "relevance_bps": 0,
            "injection_suspected": False,
            "finding": "Not found.",
        },
        {
            "url": "https://d.example.org/",
            "available": True,
            "http_status": 200,
            "verdict": "NEUTRAL",
            "relevance_bps": 0,
            "injection_suspected": True,
            "finding": "Excluded injection.",
        },
    ]
    grouped = summarize_sources_by_stance(mixed_claim)
    assert len(grouped["supporting"]) == 1
    assert len(grouped["contradicting"]) == 1
    assert len(grouped["unavailable"]) == 1
    assert len(grouped["neutral_or_excluded"]) == 1

    headline, desc = describe_claim_outcome("INCONCLUSIVE")
    assert "Unable to Confirm" in headline
    assert "never an acceptance" in desc

    limiter = SubmissionRateLimiter(max_per_hour=2, min_cooldown_seconds=5)
    limiter.check_and_record(now=100.0)
    with pytest.raises(RateLimitExceededError, match="wait"):
        limiter.check_and_record(now=102.0)
    limiter.check_and_record(now=106.0)
    with pytest.raises(RateLimitExceededError, match="Hourly submission limit"):
        limiter.check_and_record(now=120.0)


def test_guided_simple_submission_auto_generates_criteria(monkeypatch):
    sdk = _FakeGenLayerSDKClient()
    stored = _sample_claim("ecr-000004-4444444444", status="ACCEPTED")
    lookup = {"count": 0}

    def _find_fp(_args):
        lookup["count"] += 1
        return "" if lookup["count"] == 1 else "ecr-000004-4444444444"

    sdk.read_handlers = {
        "get_registry_stats": {
            "total_claims": 1,
            "pending_claims": 0,
            "accepted_claims": 1,
            "rejected_claims": 0,
            "inconclusive_claims": 0,
            "paused": False,
            "require_https": False,
            "max_evaluation_attempts": 5,
            "owner": "0x" + ("11" * 20),
        },
        "list_claim_ids": ["ecr-000004-4444444444"],
        "get_claim": stored,
        "get_claim_assessments": stored["source_assessments"],
        "claim_exists": True,
        "get_claims_by_submitter": [],
        "find_claim_by_fingerprint": _find_fp,
    }

    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    secret_key = "0x" + ("aa" * 32)
    monkeypatch.setenv("GENLAYER_PRIVATE_KEY", secret_key)
    monkeypatch.delenv("VERITY_DASHBOARD_ACCESS_TOKEN", raising=False)
    st.cache_resource.clear()
    st.cache_data.clear()

    with (
        patch("services.genlayer_client.create_client", return_value=sdk),
        patch(
            "services.genlayer_client.create_account",
            return_value=_FakeAccount("0x" + ("77" * 20)),
        ),
    ):
        at = AppTest.from_file(app_path, default_timeout=15)
        at.run()
        assert not at.exception
        at.text_area(key="submit_claim_text").set_value(
            "IANA maintains example.org specifically for illustrative documentation."
        )
        at.text_input(key="submit_primary_url").set_value("https://www.iana.org/domains/reserved")
        at.button[1].click().run()  # Verify Statement form submit button (after Refresh button)
        assert not at.exception
        assert len(sdk.write_calls) == 1
        sent_args = sdk.write_calls[0]["args"]
        assert sent_args[1] == ["https://www.iana.org/domains/reserved"]
        assert "Evaluate whether accessible evidence confirms" in sent_args[2]
        assert any("Supported by Checked Sources (ACCEPTED)" in s.value for s in at.success)

        groups = (
            at.title,
            at.subheader,
            at.markdown,
            at.info,
            at.success,
            at.warning,
            at.error,
            at.caption,
        )
        all_rendered = "\n".join(str(elem.value) for group in groups for elem in group)
        assert secret_key not in all_rendered
        assert ("aa" * 32) not in all_rendered


def test_app_imports_and_component_signatures():
    import app
    import components

    for fn_name in (
        "render_submit_tab",
        "render_explorer_tab",
        "render_recent_activity",
        "render_verification_result",
    ):
        comp_fn = getattr(components, fn_name)
        assert "advanced_mode" in inspect.signature(comp_fn).parameters

    assert app.render_header_and_metrics is components.render_header_and_metrics
    assert app.render_submit_tab is components.render_submit_tab
    assert app.render_explorer_tab is components.render_explorer_tab
    assert app.render_recent_activity is components.render_recent_activity


def test_streamlit_app_unmocked_graceful_render_when_rpc_offline(monkeypatch):
    """Verify unmocked app.py imports, runs all tabs cleanly, and never leaks secrets."""
    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    monkeypatch.delenv("GENLAYER_PRIVATE_KEY", raising=False)
    monkeypatch.delenv("VERITY_DASHBOARD_ACCESS_TOKEN", raising=False)
    monkeypatch.setenv("VERITY_NETWORK", "localnet")
    monkeypatch.setenv("VERITY_RPC_URL", "http://127.0.0.1:19999")
    st.cache_resource.clear()
    st.cache_data.clear()

    at = AppTest.from_file(app_path, default_timeout=15)
    at.run()
    assert not at.exception
    assert "Verity Protocol" in [t.value for t in at.title]
    subheaders = [s.value for s in at.subheader]
    assert "Verify a Claim" in subheaders
    assert "Explore Verified Claims" in subheaders
    assert "Recent Activity" in subheaders
    assert any("Read-Only Browsing Mode" in i.value for i in at.info)
