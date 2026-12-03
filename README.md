# Verity Protocol

**A reusable evidence-verification primitive for GenLayer Intelligent Contracts.**

Verity Protocol lets an application submit a factual claim, supporting URLs, and evaluation criteria. GenLayer's non-deterministic consensus flow then has the leader and validators independently retrieve and assess the evidence. The contract compares their substantive assessments and records a consensus-backed outcome on-chain.

It is designed for workflows where an application should not rely on one centralized reviewer or one model response to decide whether submitted evidence supports a claim.

- **Repository:** https://github.com/Prashantmegh/verity-protocol
- **Network verified:** GenLayer Studio / `studionet` (Chain ID `61999`)
- **Current persistent contract:** `0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb`
- **Deployment transaction:** `0xf30aaeb792d9be48ad200c6a6b8df52aaea79237810fe6379d8daa05328255cb`
- **Live smoke-test claim:** `ecr-000001-86f7647dc2` (`ACCEPTED`)
- **Smoke-test transaction:** `0x79c580caf866b7f90b3e146788df88b11b9e9ebf8c3d9ebaa7e5cedc131f143b`
- **Historical deployment (not current):** `0x16e066f60bf6db0cbC07B020A4A1CC2110352D54`

> The deployment and test results below are recorded in this repository's [Phase 2 Final Audit](FINAL_AUDIT.md). They are specific to the environments and runs described there; Bradbury and local Docker Localnet were not verified.

---

## Why this contract?

Many applications need to verify off-chain facts before accepting a milestone, releasing a bounty, recording a DAO decision, or updating a registry. A single API response or centralized moderator can become a trust bottleneck.

Verity Protocol provides a reusable on-chain interface for that problem:

1. A submitter registers a claim, evidence URLs, and criteria.
2. The leader retrieves and evaluates the evidence.
3. Validators independently retrieve the evidence and perform their own structured evaluation.
4. `gl.vm.run_nondet(leader_fn, validator_fn)` checks that the assessments agree on the decision and material evidence findings.
5. Only after the consensus call succeeds does the contract mutate persistent registry state.

This is not simply an LLM response stored on-chain: independent evidence retrieval, substantive validator checks, bounded outcome states, and pre-consensus mutation protection are core to the design.

## Outcomes and lifecycle

| Outcome | Meaning |
| --- | --- |
| `PENDING` | Claim is registered and awaits evaluation. |
| `ACCEPTED` | Evidence meets the submitted criteria. |
| `REJECTED` | Evidence does not support the claim. |
| `INCONCLUSIVE` | Evidence is unavailable, conflicting, or insufficient to reach a reliable decision. |

An `INCONCLUSIVE` claim may be re-evaluated up to the configured attempt limit. Finalized `ACCEPTED` and `REJECTED` claims cannot be re-evaluated.

## What makes the consensus meaningful?

The validator does more than check whether the leader returned valid JSON. It independently fetches each evidence URL and compares substantive fields, including:

- The overall decision and whether contradictions were detected.
- Confidence and source-agreement values within configured tolerances.
- Per-source availability, verdict, and relevance.
- The substance of the rationale against the evidence and evaluation criteria.

The contract uses `gl.vm.run_nondet(leader_fn, validator_fn)` and performs state writes only after the non-deterministic consensus call succeeds.

## Security and reliability

- URL validation and canonicalization, with filtering for loopback, private, link-local, metadata, IPv4-mapped IPv6, and obfuscated IP forms.
- Evidence-content normalization and prompt-injection detection; retrieved web content is treated as untrusted data.
- Duplicate URL and content-fingerprint checks.
- Bounded input sizes and evaluation attempts.
- Graceful handling of unavailable HTTP sources, malformed responses, binary content, conflicting evidence, and malformed model output.
- Deterministic conflict policy: if available sources include both `SUPPORTS` and `REFUTES`, the contract forces `INCONCLUSIVE` regardless of an LLM-proposed `ACCEPTED` or `REJECTED` decision.
- Deterministic prompt-injection policy: injection-flagged sources are normalized to `NEUTRAL` with zero relevance; if all available sources are injection-flagged, the claim is forced to `INCONCLUSIVE` with zero source agreement and confidence capped at 50%.
- Persistent indexed storage and O(1) registry status counters.

These controls reduce risk; they do not make arbitrary web content inherently trustworthy or guarantee that every real-world claim can be resolved.

## Example use cases

- **DAO governance:** verify whether a proposal's cited evidence supports a factual premise.
- **Bounty completion:** assess evidence submitted by a contributor before a milestone is marked complete.
- **Grant and project milestones:** independently evaluate links, reports, and public deliverables.
- **Public claim registries:** record a consensus-backed assessment with the evidence references and evaluation metadata.
- **Attestations and reputation systems:** provide a reusable verification layer for downstream contracts.

The registry is intentionally generic: the submitting application defines the claim and the criteria; the contract provides the evidence assessment and consensus-backed outcome.

## Use the web dashboard (local)

Verity Protocol includes a modular Streamlit web dashboard (`app.py`, `config.py`, `services/`, `components/`) connected by default to the persistent Studionet deployment (`0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb`, Chain ID `61999`).

### Features

**Simple Mode (Default for Ordinary Users):**
- **Clean Home Page:** Shows connection status, plain-language totals (`Total Checked`, `Supported`, `Contradicted`, `Unable to Confirm`), and three focused tabs: **Verify a Claim**, **Explore Verified Claims**, and **Recent Activity**.
- **Guided Verification Flow:** Ask *"What do you want to verify?"*, paste a public **Source URL** (plus optional extra links), and choose the source type — Verity automatically generates clear evaluation criteria behind the scenes.
- **Plain-Language Results Page:** Explains `ACCEPTED` ("Supported"), `REJECTED` ("Contradicted"), and `INCONCLUSIVE` ("Unable to Confirm or Disprove — never an acceptance"), shows confidence and source-agreement percentages honestly, groups sources into **Supporting**, **Contradicting**, **Unavailable**, and **Excluded** lists, explains validator reasoning, and notes that results are evidence assessments rather than guaranteed truth.
- **Explore Verified Claims & Recent Activity:** Browse checked statements in plain English, filter by keyword or outcome, and view detailed source breakdowns without needing technical IDs.

**Advanced / Developer Mode (Optional Top-Right Toggle):**
- Reveals custom evaluation criteria overrides, duplicate SHA-256 fingerprint pre-checks, Claim ID lookup (`claim_exists`, `get_claim`, `get_claim_assessments`), submitter address filtering (`get_claims_by_submitter`), raw paginated `list_claim_ids(offset, limit)` controls, `get_registry_stats()` telemetry, transaction hashes, and raw on-chain JSON records.

### Installation & Configuration

Python 3.12+ is recommended.

| Variable | Default | Description |
| --- | --- | --- |
| `VERITY_NETWORK` | `studionet` | Target network (`studionet`, `localnet`, `studio-devnet`, testnets) |
| `VERITY_CONTRACT_ADDRESS` | `0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb` | Deployed `EvidenceConsensusRegistry` address |
| `GENLAYER_PRIVATE_KEY` | Unset (Read-Only) | Optional server-side `0x` key to enable submitting claims |
| `VERITY_DASHBOARD_ACCESS_TOKEN` | Unset | Optional operator passcode gating hosted dashboard access |
| `VERITY_MAX_SUBMISSIONS_PER_HOUR` / `VERITY_MIN_SUBMIT_COOLDOWN_SECONDS` | `10` / `10` | Server-side submission rate limit and cooldown guard |
| `VERITY_TX_WAIT_INTERVAL_MS` / `VERITY_TX_WAIT_RETRIES` | `3000` / `60` | Receipt polling cadence (`180s` default wait window) |

### Windows PowerShell Setup & Startup (Ordinary Users)

1. Download or clone the repository and install dashboard dependencies:

   ```powershell
   git clone https://github.com/Prashantmegh/verity-protocol.git
   cd verity-protocol
   python -m pip install -r requirements-dashboard.txt
   ```

2. **(Optional — Read-Only Mode works immediately without any key)** Only if you are running your own local instance and want to submit live claim checks, set a funded Studionet private key in your server terminal:

   ```powershell
   $env:GENLAYER_PRIVATE_KEY="0xYOUR_FUNDED_STUDIONET_PRIVATE_KEY"
   ```

3. Start the local dashboard (bound strictly to `127.0.0.1:8501` by `.streamlit/config.toml`):

   ```powershell
   python -m streamlit run app.py
   ```

4. Open `http://127.0.0.1:8501` in your web browser:
   - Use **Explore Verified Claims** or **Recent Activity** right away to read existing checks.
   - Use **Verify a Claim** to enter a statement and a public web link (no manual criteria needed).
   - Flip **Advanced / Developer Mode** in the top bar only when you want Claim IDs, raw criteria editing, or registry audit tables.

### Dashboard Security Notes

- Signing keys are read strictly from server environment variables (`GENLAYER_PRIVATE_KEY`) and are never requested through browser inputs or committed to Git.
- Without `GENLAYER_PRIVATE_KEY`, the dashboard starts safely in **Read-Only Browsing Mode** (**Explore Verified Claims** and **Recent Activity** active; live submissions disabled).
- Server-side rate limiting (`VERITY_MAX_SUBMISSIONS_PER_HOUR`, `VERITY_MIN_SUBMIT_COOLDOWN_SECONDS`), duplicate fingerprint checks, and session-level double-click guards protect against accidental or abusive repeat submissions.
- `.streamlit/config.toml` binds the server to `127.0.0.1` by default, and unauthenticated non-localhost writes are blocked automatically unless operator auth (`VERITY_DASHBOARD_ACCESS_TOKEN`), HTTPS, and rate limiting are configured.
- Administrative contract actions (`set_paused`) are not exposed in the UI.
- See [DEPLOYMENT.md](DEPLOYMENT.md#6-web-dashboard--public-hosting--production-readiness) for HTTPS, secret manager, authentication, and rate-limiting requirements before public hosting.

### Dashboard Troubleshooting

- **`streamlit` command not found on Windows:** Run `python -m streamlit run app.py` instead of bare `streamlit`.
- **Submit button disabled (`Read-Only Mode`):** Set `$env:GENLAYER_PRIVATE_KEY` in the same PowerShell session before launching Streamlit.
- **0 GEN balance / fee error:** Fund the Studionet wallet before submitting write transactions (`get_current_fee_policy()` is enabled on Studionet).
- **Transaction timeout:** Live multi-validator consensus can take 1–3 minutes; increase `$env:VERITY_TX_WAIT_RETRIES="100"` if needed, or search Claim Explorer after a moment.
- **Duplicate error:** If an identical claim/URLs/criteria already exists on-chain, the dashboard surfaces the existing Claim ID instead of submitting a duplicate transaction.

## Quick start

### Install

Python 3.12+ is recommended.

```bash
pip install "genlayer-py>=0.19.2" "genlayer-test>=0.30.2" pytest cloudpickle flake8
```

### Run direct tests

```bash
python -m pytest -m "not integration" -v -W error::RuntimeWarning
```

The audited direct suite contains 25 tests covering contract behavior, input validation, SSRF defenses, prompt-injection handling, malformed evidence/model responses, deterministic contradiction overrides, and validator rejection scenarios.

### Run Studio integration tests

```bash
python -m pytest tests/test_evidence_registry_integration.py --network studionet -v
```

The Phase 2 baseline recorded 3/3 integration tests passing on `studionet`. In the latest `d675bca` re-verification run (`2026-12-02`), 2/3 passed; Part 2 of the conflicting-evidence/prompt-injection test failed on-chain consensus (`MAJORITY_DISAGREE`) across heterogeneous validator LLMs evaluating synthetic `httpbin.org/base64` prompt-injected evidence. Separately, the fresh persistent deployment passed a live multi-source smoke test on `2026-12-03`: claim `ecr-000001-86f7647dc2` finalized `ACCEPTED`, with 100% confidence and source agreement, 2 available sources, no contradictions, and successful persisted `get_claim()` read-back. See [FINAL_AUDIT.md](FINAL_AUDIT.md) and [SUBMISSION.md](SUBMISSION.md) for transaction evidence and exact scope.

### Deploy

See [DEPLOYMENT.md](DEPLOYMENT.md) for Studio UI, CLI, and Python SDK deployment instructions. The audited live deployment is on `studionet`; deployment to Bradbury was blocked by DNS resolution in the audit environment, and local Docker Localnet tooling was unavailable.

## Repository guide

```text
app.py                                         # Streamlit web dashboard entrypoint
config.py                                      # Server-side dashboard configuration
services/genlayer_client.py                    # GenLayer SDK client wrapper (read-only & signing)
services/claim_service.py                      # Claim validation, SSRF filtering, reads, writes
components/                                    # Reusable Streamlit UI modules
.streamlit/config.toml                         # Localhost-bound server defaults (127.0.0.1:8501)
contracts/evidence_consensus_registry.py       # Intelligent Contract
tests/test_dashboard_service.py                # Dashboard unit, mocked-SDK, and AppTest tests
tests/test_evidence_registry_direct.py         # Direct-mode unit/security/validator tests
tests/test_evidence_registry_integration.py    # Network integration tests
examples/example_claims.json                   # Example claim scenarios
examples/submit_examples.py                    # Example submission CLI
examples/verify_injection_resistance.py        # Deployed adversarial injection verifier
scripts/deploy.py                              # Deployment and post-deploy verification
ARCHITECTURE.md                                # Architecture, consensus flow, threat model
API.md                                         # Public API, schemas, events, outcomes
DEMO_GUIDE.md                                  # Three-minute reviewer & dashboard walkthrough
DEPLOYMENT.md                                  # Deployment, hosting readiness, and verification guide
FINAL_AUDIT.md                                 # Detailed audit results and limitations
SUBMISSION.md                                  # Reviewer-ready project summary
```

## Documentation

- [Architecture and threat model](ARCHITECTURE.md)
- [Contract API reference](API.md)
- [Deployment and verification](DEPLOYMENT.md)
- [Phase 2 final audit](FINAL_AUDIT.md)
- [Submission summary](SUBMISSION.md)

### Deployed-contract adversarial verification

The committed verifier was executed successfully against the current persistent Studionet deployment:

```bash
python examples/verify_injection_resistance.py --network studionet --contract 0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb
```

- Transaction: `0x5360eb7acbaf2bf268424d0ce37507e883b909a7fb5754f4ff1a81f961b173b5`
- Claim ID: `ecr-000002-0ac5731172`
- Persisted result: `INCONCLUSIVE`, confidence 5000 bps, source agreement 0 bps.
- The only available source was marked injection-suspected, neutralized (`NEUTRAL`), and assigned zero relevance.

This is a targeted end-to-end adversarial test on Studionet, not a full independent security certification.

## Current verification scope

According to [FINAL_AUDIT.md](FINAL_AUDIT.md):

- 25/25 direct tests passed with cloudpickle serialization verification enabled.
- Fresh persistent Studionet contract `0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb` passed a live accepted-claim smoke test with persisted read-back (2026-12-03).
- GenLayer Studio `studionet` integration tests: Phase 2 baseline recorded 3/3 passed; latest `d675bca` re-verification passed 2/3 (`1 failed` in Part 2 due to cross-model `MAJORITY_DISAGREE` on synthetic `httpbin.org/base64` prompt-injected evidence).
- flake8, Python bytecode compilation, and the documented mypy checks passed.
- Bradbury testnet deployment and local Docker Localnet / `genvm-lint` checks remain unverified for the reasons documented in the audit.



### Final adversarial verification (Studionet)

The latest persistent contract `0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb` passed the injection-only evidence test.

- Transaction: `0x5360eb7acbaf2bf268424d0ce37507e883b909a7fb5754f4ff1a81f961b173b5`
- Claim ID: `ecr-000002-0ac5731172`
- Persisted result: `INCONCLUSIVE`, confidence 5000 bps, agreement 0 bps.
- The only available source was marked injection-suspected, neutralized (`NEUTRAL`), and assigned zero relevance.

PR #3 has been merged into main. This is targeted end-to-end verification, not a full security certification.
