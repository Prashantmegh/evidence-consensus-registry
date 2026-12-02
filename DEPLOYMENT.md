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
