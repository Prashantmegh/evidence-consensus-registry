# Deployment & Verification Guide

This guide covers deploying and verifying `EvidenceConsensusRegistry` on **GenLayer Studio (`studionet`)**, **Localnet**, and **GenLayer Testnets (`testnet-bradbury`, `testnet-asimov`)**.

---

## 1. Prerequisites

1. **Python 3.12+** with project dependencies:
   ```bash
   pip install "genlayer-py>=0.19.2" "genlayer-test>=0.30.2" pytest cloudpickle flake8
   ```
2. **GenLayer CLI** (optional, for CLI-based deployment and localnet orchestration):
   ```bash
   npm install -g genlayer
   ```
3. Verify the direct test suite passes locally before deploying:
   ```bash
   python -m pytest -m "not integration" -v -W error::RuntimeWarning
   ```

> **Note on Fee-Enabled Networks (`studionet` / testnets):** Current GenLayer Studio (`studionet`) enforces `IConsensusMainWithFees` (`FeesDistribution`). `scripts/deploy.py` and `examples/submit_examples.py` automatically call `client.estimate_transaction_fees()` when the network's fee policy is enabled, and auto-fund ephemeral accounts on `localnet`/`studionet` via `sim_fundAccount`.

---

## 2. Option A — GenLayer Studio UI (`studio.genlayer.com`)

1. Open [GenLayer Studio](https://studio.genlayer.com).
2. Create a new Intelligent Contract file and paste the full contents of [`contracts/evidence_consensus_registry.py`](contracts/evidence_consensus_registry.py).
3. Open the **Deploy** tab and configure constructor arguments:
   - `require_https`: `false` (or `true` to forbid plain `http://` URLs in production)
   - `max_evaluation_attempts`: `5`
4. Click **Deploy Contract** and wait for consensus finalization (`ACCEPTED` / `FINALIZED`).
5. Verify deployment by calling the read-only method `get_registry_stats()` in the Studio UI.

---

## 3. Option B — GenLayer CLI (`localnet` / `studionet` / `testnet-bradbury`)

### Localnet

```bash
# 1. Initialize & start local GenLayer simulator
genlayer init --numValidators 5
genlayer up

# 2. Target localnet
genlayer network set localnet
genlayer network info

# 3. Deploy contract with constructor args (require_https=false, max_evaluation_attempts=5)
genlayer deploy --contract contracts/evidence_consensus_registry.py --args false 5
```

### Hosted Studio (`studionet`, Chain ID `61999`, fee policy enabled)

```bash
genlayer network set studionet
genlayer deploy --contract contracts/evidence_consensus_registry.py --args false 5
```

### Bradbury Testnet (`testnet-bradbury`, Chain ID `4221`, requires `GEN` tokens)

```bash
genlayer network set testnet-bradbury
genlayer network info
genlayer deploy --contract contracts/evidence_consensus_registry.py --args true 5
```

---

## 4. Option C — Python SDK Deployment Script (`scripts/deploy.py`)

Deploy and automatically run a post-deploy `get_registry_stats` verification check:

```bash
# Hosted Studio (studionet)
python scripts/deploy.py --network studionet

# Localnet
python scripts/deploy.py --network localnet

# Bradbury Testnet (requires funded account private key)
set GENLAYER_PRIVATE_KEY=0xYOUR_PRIVATE_KEY
python scripts/deploy.py --network testnet-bradbury --require-https --max-attempts 5
```

---

## 5. Post-Deployment Verification

1. **Submit an example claim** using [`examples/submit_examples.py`](examples/submit_examples.py):
   ```bash
   python examples/submit_examples.py --network studionet --contract 0xDEPLOYED_ADDRESS --index 0
   ```
2. **Run `gltest` network integration tests** against `studionet` or a running localnet node:
   ```bash
   python -m pytest tests/test_evidence_registry_integration.py --network studionet -v
   # Or against localnet:
   python -m pytest tests/test_evidence_registry_integration.py --network localnet -v
   ```
3. **Inspect verified state** by querying `get_claim(claim_id)`, `get_claim_assessments(claim_id)`, and `get_registry_stats()`.

---

## 6. Web Dashboard — Public Hosting & Production Readiness

The Streamlit dashboard (`app.py`, `config.py`, `services/`, `components/`) is configured for **local-first execution** (`.streamlit/config.toml` binds strictly to `127.0.0.1:8501`). Review and satisfy **all** requirements below before hosting publicly:

### 6.1 Environment Variables

| Variable | Required | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `VERITY_NETWORK` | No | `studionet` | Target GenLayer network (`studionet`, `localnet`, `studio-devnet`, testnets) |
| `VERITY_CONTRACT_ADDRESS` | No | `0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb` | Persistent `EvidenceConsensusRegistry` address |
| `GENLAYER_PRIVATE_KEY` | For writes only | Unset (Read-Only) | Server-side signing key (`0x` + 64 hex chars). Omit for public read-only Explorer hosting. |
| `VERITY_DASHBOARD_ACCESS_TOKEN` | Required if remote writes | Unset | Server-checked operator passcode (`hmac.compare_digest`) gating access before UI rendering |
| `VERITY_RPC_URL` | No | SDK chain default | Custom HTTPS RPC endpoint (`http://localhost`/`127.0.0.1` allowed only for localnet) |
| `VERITY_SERVER_HOST` | No | `127.0.0.1` | Bind host; non-loopback writes require `VERITY_DASHBOARD_ACCESS_TOKEN` |
| `VERITY_TX_WAIT_INTERVAL_MS` | No | `3000` | Consensus receipt poll interval in milliseconds |
| `VERITY_TX_WAIT_RETRIES` | No | `60` | Receipt polling retries (`60 * 3s = 180s` timeout) |

### 6.2 Authentication, Secret Isolation, and Signing Controls

- **Read-Only Public Hosting vs. Authenticated Submission Hosting:** If you want a public explorer without transaction risk, deploy **without** `GENLAYER_PRIVATE_KEY`. Users can browse registry metrics, recent activity, claim details, and source assessments without exposing signing keys.
- **Fail-Closed Remote Signing:** When `VERITY_SERVER_HOST` is non-loopback (e.g., `0.0.0.0` inside a container) and `VERITY_DASHBOARD_ACCESS_TOKEN` is unset, `DashboardConfig.remote_signing_blocked` automatically blocks `write_contract_and_wait` unless explicitly overridden.
- **No Browser Key Collection:** Never prompt for private keys in Streamlit inputs, query parameters, or `.streamlit/secrets.toml` committed to Git. Load secrets exclusively from platform Secret Managers (e.g., Google Secret Manager, AWS Secrets Manager, Fly Secrets).
- **Dedicated Hot Wallet & Admin Separation:** If hosting an authenticated submission portal, fund a dedicated operational wallet with bounded GEN limits only. Never deploy the dashboard with the registry `owner` key (`set_paused` is intentionally omitted from the UI).

### 6.3 Suitable Hosting Options & TLS Requirements

| Hosting Option | Suitability | Required Hardening |
| :--- | :--- | :--- |
| **Google Cloud Run / Fly.io / Render** | **Recommended** for production | Enforce HTTPS/TLS termination at ingress, inject `VERITY_DASHBOARD_ACCESS_TOKEN` and `GENLAYER_PRIVATE_KEY` via secret store, add proxy rate limiting / Identity-Aware Proxy (IAP / OIDC) |
| **VPS (Caddy / Nginx + systemd)** | **Recommended** for self-hosting | Keep Streamlit bound to `127.0.0.1:8501`, terminate TLS 1.2+ in Nginx/Caddy with HTTP->HTTPS redirect and WebSocket support (`/\_stcore/stream`) |
| **Public unauthenticated PaaS** | **Read-only only** | Do **not** attach `GENLAYER_PRIVATE_KEY` to an unauthenticated public deployment |

**Do not deploy publicly with write signing enabled until TLS termination, operator authentication (`VERITY_DASHBOARD_ACCESS_TOKEN` or proxy OIDC), secret manager injection, and request rate limits are verified.**
