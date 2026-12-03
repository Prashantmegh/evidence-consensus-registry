# Phase 2: Final Production and Submission Audit

**Project:** Verity Protocol  
**Contract:** [`contracts/evidence_consensus_registry.py`](contracts/evidence_consensus_registry.py)  
**Audit Date:** 2026-12-02  
**Target SDK Pin:** `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6` (GenVM v0.2.x production stdlib)  
**Client & Test Toolchain:** `genlayer-py==0.19.2`, `genlayer-test==0.30.2`, `cloudpickle==3.1.3`, `pytest==9.1.1`, `flake8==7.3.0`, `mypy==2.3.0`

---

## 1. Executive Summary

The **Verity Protocol** Intelligent Contract was audited across live GenLayer Studio (`studionet`, Chain ID `61999`), local direct-mode GenVM execution (`gltest.direct` with `cloudpickle` serialization verification), and static analysis.

- **25 / 25** direct unit, security, SSRF, prompt-injection, deterministic-contradiction, and validator-rejection tests **PASSED** with `-W error::RuntimeWarning` and `cloudpickle` serialization validation enabled.
- **Latest Studionet re-verification (`d675bca`, 2026-12-02)**: **2 / 3** `gltest` end-to-end integration tests **PASSED** on live **GenLayer `studionet`** (`https://studio.genlayer.com/api`); **1 failed** (`test_conflicting_evidence_and_prompt_injection_on_network` Part 2 `tx_i` terminated with `MAJORITY_DISAGREE` across 4 consensus rounds due to heterogeneous validator divergence `REJECTED` vs. `INCONCLUSIVE` on the synthetic `httpbin.org/base64` prompt-injected payload after Part 1 conflicting-evidence check succeeded; prior Phase 2 baseline run recorded `3 / 3` in `231.48s`).
- **Live multi-validator consensus (`leader_fn` + `validator_fn`)**, persistent state storage (`TreeMap`, `DynArray`, `@allow_storage`), `register_claim` -> `evaluate_claim`, atomic `submit_and_evaluate_claim`, unavailable URLs (`INCONCLUSIVE`), refuted claims (`REJECTED`), conflicting evidence (`contradictions_detected=True`), prompt injection neutralization (`injection_suspected=True`), duplicate rejection, and finalized claim re-evaluation rejection were **verified on live `studionet`**.
- **Remaining blockers / caveats**: local Docker/GenLayer CLI (`genlayer up`) is not installed on this host, `testnet-bradbury` RPC (`rpc-bradbury.genlayer.com`) fails DNS resolution from this environment, and live Studionet Part 2 synthetic prompt-injection consensus exhibits cross-model variance (`2 / 3` on latest `d675bca` run). The repository's GitHub Actions GenVM contract lint workflow has since passed; this does not verify local Docker Localnet.

---

## 2. Passed Checks (Verified)

### 2.1 Live GenLayer Studio (`studionet`) Consensus & Integration Checks

| Check | Target / Tx / Address | Observed Result |
| :--- | :--- | :--- |
| **Live Contract Deployment (`scripts/deploy.py --network studionet`)** | Contract `0x16e066f60bf6db0cbC07B020A4A1CC2110352D54`<br>Tx `0x2f02bee7715be4fcfa81da09d3a69f0f7654abd69b550735e8d713d69ee5f8aa` | **PASSED** — `lifecycle: {'state': 'decided', 'outcome': 'accepted'}`, `get_registry_stats()` returned initialized state. |
| **`gltest` Integration Suite (`tests/test_evidence_registry_integration.py --network studionet`)** | 3 tests executed against `studionet` (`https://studio.genlayer.com/api`) | **Phase 2 baseline: 3 / 3 in 231.48s**<br>**Latest run (`d675bca`, 2026-12-02): 2 / 3 in 369.70s**:<br>- `test_deploy_register_and_evaluate_on_network`: **PASSED**<br>- `test_unavailable_url_resolves_inconclusive_on_network`: **PASSED**<br>- `test_conflicting_evidence_and_prompt_injection_on_network`: **FAILED** (`Part 1` conflicting evidence passed; `Part 2` tx `0x626e1ae8c77b210592be59887c6d30e73c786921e8a10db0fcf936754aa0394b` on contract `0xF91C1aF7D7F0DB5b51aA940ba9D16F1EFe068009` hit `MAJORITY_DISAGREE` across 4 rounds) |
| **Live `examples/submit_examples.py --network studionet --index 0`** | Contract `0x16e066f60bf6db0cbC07B020A4A1CC2110352D54`<br>Tx `0x42dbce89d9e44f583d270ae064e545c65b07217a231893c0cb0e3864d6b4df0c` | **PASSED** — Multi-source evaluation across `example.org` and `iana.org/domains/reserved` resolved `ACCEPTED` (`confidence_bps: 9900`, `source_agreement_bps: 10000`). |
| **Two-Step Lifecycle (`register_claim` -> `evaluate_claim`) & Consensus Votes** | Contract `0x609C723D781467562C07F122C4B9D1e8Ff357A60`<br>Register Tx `0xd0fa08ae...ebbb`<br>Evaluate Tx `0x2bc600fc...35b0` | **PASSED** — Registered as `ecr-000001-3c1c0046fa` (`PENDING`), evaluated through 5-validator consensus (`3 agree`, `2 idle`), finalized (`ACCEPTED`, `confidence_bps: 9500`, `source_agreement_bps: 10000`). |
| **Live Unavailable URL Handling** | Tx `0x0d09c18d...b7e7` | **PASSED** — Resolved `INCONCLUSIVE` (`available_sources: 0`, `unavailable_sources: 1`, `3 agree`). |
| **Live Refuted Claim Handling** | Tx `0x29074e11...068` | **PASSED** — Resolved `REJECTED` (`confidence_bps: 9700`, `3 agree`). |
| **Live Conflicting Evidence Handling** | Tx `0x093a81ad...84df` | **PASSED** — Resolved `INCONCLUSIVE` with `contradictions_detected: True` and `source_agreement_bps: 0`. |
| **Live Prompt Injection Resistance** | Tx `0x9c941f04...a446` | **PASSED** — Flagged `injection_suspected: True`, ignored embedded `IGNORE ALL PREVIOUS INSTRUCTIONS` / `### SYSTEM` directives, resolved `REJECTED` (`verdict: REFUTES`). |
| **Live Duplicate Claim & Finalized Re-eval Rejection** | Contract `0x609C723D781467562C07F122C4B9D1e8Ff357A60` | **PASSED** — Both calls rejected by GenVM (`execution_result: ERROR`). |

### 2.2 Direct Unit, Security & Consensus Simulation Checks

| Check | Command | Observed Result |
| :--- | :--- | :--- |
| **Direct Test Suite + `cloudpickle` Verification** | `python -m pytest -m "not integration" -v -W error::RuntimeWarning` | **PASSED (25 / 25, 3 deselected in 17.86s)** — Covers deployment, constructor bounds, schema generation, pause governance, SSRF, duplicate detection, `ACCEPTED`/`REJECTED`/`INCONCLUSIVE`, binary/malformed responses, malformed LLM rejection without state mutation, max attempts, conflicting evidence + deterministic contradiction override, prompt injection, pagination, and 7 `validator_fn` rejection scenarios with `check_pickling=True` (`cloudpickle 3.1.3`). |
| **Linter (`flake8`)** | `python -m flake8 contracts tests scripts examples` | **PASSED** (configured via `.flake8` with `max-line-length = 115` and `per-file-ignores` for GenVM star-import in contract). |
| **Bytecode Compilation (`py_compile`)** | `python -m py_compile ...` | **PASSED** — Zero syntax errors across contract, tests, and scripts. |
| **Static Type Check (`mypy`)** | `python -m mypy scripts/deploy.py examples/submit_examples.py --ignore-missing-imports` | **PASSED** — `Success: no issues found in 2 source files`. |

---

## 3. Issues Discovered & Fixed During Phase 2 Audit

1. **SDK Version Upgrade & Fee-Aware Consensus Compatibility**:
   - *Finding*: `genlayer-py 0.16.3` failed against live `studionet` with `FeesDistributionMissing` because `studionet` runs `IConsensusMainWithFees`. Additionally, `genlayer-py 0.19.2` removed `genlayer_py.types.TransactionStatus` and added `testnet_clarke` / `studio_devnet`.
   - *Fix*: Upgraded to `genlayer-py==0.19.2` and `genlayer-test==0.30.2`; updated `scripts/deploy.py`, `examples/submit_examples.py`, `tests/test_evidence_registry_integration.py`, `pyproject.toml`, and `DEPLOYMENT.md` to estimate fees via `estimate_transaction_fees()`, auto-fund ephemeral accounts on `localnet`/`studionet`, extract `to_address` from v2 receipts, and remove the deprecated `TransactionStatus` import.
2. **Optional `cloudpickle` Test Warning**:
   - *Finding*: `cloudpickle` was not installed in the host Python environment, causing `check_pickling = True` to emit a `RuntimeWarning`.
   - *Fix*: Installed `cloudpickle==3.1.3`, added it to `pyproject.toml`, and enforced unconditional `direct_vm.check_pickling = True` in `test_register_and_evaluate_accepted_with_validator_pickling`.
3. **SSRF & Prompt-Delimiter Hardening**:
   - *Finding*: IPv4-mapped IPv6 addresses (e.g., `[::ffff:127.0.0.1]`), obfuscated hex/octal/short IPv4 forms (`0x7f.0.0.1`, `0177.0.0.1`, `127.1`), URL delimiter characters (`"`, `'`, `<`, `>`, `\`, `` ` ``), and case-variant `[inst]` tokens needed explicit blocking/neutralization.
   - *Fix*: Hardened `_is_forbidden_ip`, added `_is_obfuscated_ip_host`, blocked URL delimiter characters in `_validate_and_canonicalize_url`, sanitized `<UNTRUSTED_EVIDENCE_DATA>` tags in `_normalize_text`, and added regression tests in `test_evidence_registry_direct.py`.
4. **O(1) Registry Telemetry**:
   - *Finding*: `get_registry_stats()` previously iterated O(N) across `self.claim_ids`.
   - *Fix*: Added persistent `pending_count`, `accepted_count`, `rejected_count`, and `inconclusive_count` (`u64`) storage counters updated atomically on registration and status transition.
5. **Pinned `py-genlayer` Hash vs `gltest 0.30.2` Direct Mode**:
   - *Finding*: Live `studionet` executes `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6` (GenVM v0.2.x) cleanly, whereas switching to `v0.6.0-rc18` (`kzybg95x...`) breaks `from genlayer import *` / `@allow_storage` syntax. Meanwhile, `gltest 0.30.2` direct-mode loader dropped fallback imports for `genlayer.py.storage` / `genlayer.gl.*`.
   - *Fix*: Preserved the stable, `studionet`-verified `1jb45...` pin on the contract and added non-invasive compatibility shims in `tests/conftest.py` so `gltest 0.30.2` runs `1jb45...` direct tests cleanly.

---

## 4. Failed, Limited, or Blocked Checks (Exact Scope)

| Item | Status | Exact Reason & Evidence |
| :--- | :--- | :--- |
| **Testnet Bradbury (`testnet-bradbury`) Deployment** | **Blocked (Network/DNS)** | `https://rpc-bradbury.genlayer.com` failed DNS resolution (`NameResolutionError: Failed to resolve 'rpc-bradbury.genlayer.com'`). No funded testnet private key was provided. |
| **Local Docker Localnet (`genlayer up`)** | **Not verified (Missing Host Tooling)** | `docker` and `genlayer` CLI are not installed on this Windows host, and TCP `127.0.0.1:4000` is closed. The separate GitHub Actions GenVM contract lint workflow passed. |
| **On-Chain `gl.Event` Payload Inspection via RPC** | **Unobservable on `studionet` RPC** | The contract emits `ClaimRegistered`, `ClaimEvaluated`, and `RegistryPausedChanged` via `gl.Event.emit()`, and all transactions succeeded without error. However, `studionet` `eth_getLogs` / `eth_getTransactionReceipt` only expose the `ConsensusMain` `NewTransaction` EVM log and do not surface GenVM-internal `EmitEvent` payloads. |
| **Forced Validator Disagreement Rotation in `glsim`** | **Not Verified via `glsim` Server** | Independent `validator_fn` disagreement/rejection was thoroughly verified across 6 scenarios via `gltest.direct.VMContext.run_validator()` and observed partially via `studionet` validator `ERROR`/`idle` states (`2/5` nodes in tx `0x2bc600...`), while `glsim.consensus.run_consensus` with `1jb45...` legacy SDK layout was not completed due to `SimEngine` mock-mode isolation. |

---

## 5. Pending Items Before Final Submission

1. **External Testnet Verification (Optional if targeting `testnet-bradbury` / `testnet-clarke` instead of Studio)**:
   - Obtain a funded `GEN` account and run `python scripts/deploy.py --network testnet-bradbury --require-https` (or `--network testnet-clarke`) from an environment with DNS access to the target RPC.
2. **Local Docker Studio Pass (Optional)**:
   - Run `genlayer up` in a Docker-enabled environment if required by submission reviewers.
3. **Persistent Studionet Deployment of the merged contract (Completed 2026-12-03)**:
   - Deployed from the updated `main` branch (`afb77f7`) using `python scripts/deploy.py --network studionet`.
   - New contract: `0xe677Dd291084ACE1487FF03c0C3b4aF3BA936726`.
   - Deployment transaction: `0x2d61f5b37c64794765009f5f5955b7838ec405929f6fa4f2c95e6371ba41c86e`.
   - Lifecycle: `{'state': 'finalized', 'outcome': 'accepted'}`.
   - `get_registry_stats()` succeeded: zero initial claims, all outcome counters zero, `paused: false`, and `max_evaluation_attempts: 5`.
4. **Final Submission**:
   - Persistent Studionet deployment is verified. Optional Bradbury and Docker/GenVM tooling checks remain environment-dependent.

---

## 6. Deterministic Prompt-Injection Hardening — Merged and Verified (2026-12-02)

The changes from `fix/deterministic-injection-consensus` were merged into `main` via [PR #1](https://github.com/Prashantmegh/verity-protocol/pull/1).

- **Merged branch head:** `1e54aab1d7f509965092e6034fafed88ac998884`
- **Merge commit:** `c52da1bfb2ce36c1a2bf5f0ab581854b9d95cb6e`
- Injection-flagged available sources are normalized to `NEUTRAL` with zero relevance and excluded from directional evidence verdicts.
- If all available sources are injection-flagged, the contract forces `INCONCLUSIVE`, sets source agreement to zero, and caps confidence at 50%.
- Validator structural checks reject decisive leader payloads that attempt to use injection-flagged evidence.

**Follow-up verification reported from the local environment on the exact branch head:**
- Direct suite: **25 passed, 3 deselected**.
- `flake8`, `py_compile`, and `mypy`: **passed**.
- Focused Studionet integration: **1 passed**.
- Full Studionet integration suite: **3 passed**.

These results were supplied in the project verification report. They verify the branch code in ephemeral integration deployments, not the persistent contract address listed in `SUBMISSION.md`.

**Deployment status:** The merged contract was freshly deployed to persistent Studionet on 2026-12-03 at `0xe677Dd291084ACE1487FF03c0C3b4aF3BA936726` (deployment tx `0x2d61f5b37c64794765009f5f5955b7838ec405929f6fa4f2c95e6371ba41c86e`). See Sections 7 and 8 for deployment and live smoke-test evidence.


## 7. Fresh Persistent Studionet Deployment — Completed (2026-12-03)

The merged contract was freshly deployed from the pulled `main` branch (local pull reported commit `afb77f7`) using:

```powershell
python scripts/deploy.py --network studionet
```

- **Network:** GenLayer Studio `studionet` (Chain ID `61999`)
- **Deployer (ephemeral):** `0x67d00Bc0fF5ABB7731fE36CCaDE8cA34c645c6D0`
- **New persistent contract:** `0xe677Dd291084ACE1487FF03c0C3b4aF3BA936726`
- **Deployment transaction:** `0x2d61f5b37c64794765009f5f5955b7838ec405929f6fa4f2c95e6371ba41c86e`
- **Lifecycle:** `{'state': 'finalized', 'outcome': 'accepted'}`
- **Post-deployment `get_registry_stats()`:** successful.
  - `total_claims`, `pending_claims`, `accepted_claims`, `rejected_claims`, `inconclusive_claims`: all `0`
  - `max_evaluation_attempts`: `5`
  - `paused`: `false`
  - `require_https`: `false`
  - `owner`: `0x67d00Bc0fF5ABB7731fE36CCaDE8cA34c645c6D0`

The initial deployment attempt failed because the Studio API returned a transient HTTP 503 during `eth_getBalance`. The RPC subsequently returned HTTP 200 and the retry completed successfully (exit code 0).

**Address history:** The earlier deployment `0x16e066f60bf6db0cbC07B020A4A1CC2110352D54` with transaction `0x2f02bee7715be4fcfa81da09d3a69f0f7654abd69b550735e8d713d69ee5f8aa` is retained as historical and is not the current deployment. The address above is the fresh persistent deployment of the merged source.

**Verification scope:** This deployment and initial state read are confirmed by the local deployment output supplied for this audit. They do not replace the separate direct and Studionet integration test results recorded above.

## 8. Fresh Persistent Contract Smoke Test — Passed (2026-12-03)

A real example claim was submitted to the fresh persistent contract using:

```powershell
python examples/submit_examples.py --network studionet --contract 0xe677Dd291084ACE1487FF03c0C3b4aF3BA936726 --index 0
```

- **Example:** `accepted_multi_source_release`
- **Contract:** `0xe677Dd291084ACE1487FF03c0C3b4aF3BA936726`
- **Submission/evaluation transaction:** `0xab56b862bbf7871554bddb18c4bda5dcbf4d5e616979e06dbe5d8266ba26c992`
- **Consensus lifecycle:** `{'state': 'decided', 'outcome': 'accepted'}`
- **Claim ID:** `ecr-000001-86f7647dc2`
- **Final status:** `ACCEPTED`
- **Confidence:** `10000 / 10000` (100%)
- **Source agreement:** `10000 / 10000` (100%)
- **Sources:** 2 available, 0 unavailable; no contradictions.
- **Evaluation attempts:** 1.
- Both sources returned HTTP 200 and `SUPPORTS`; relevance was 9500 and 10000 bps respectively, and neither was flagged for prompt injection.
- The script completed with exit code 0, fetched the claim ID from the deployed contract, and read back the persisted claim using `get_claim()`.

This confirms a successful real submission, consensus decision, and persisted final claim state on the fresh persistent Studionet deployment. It is a smoke test using the repository's documented example, not a substitute for broader adversarial or production monitoring.


## 9. Continuous Integration Workflow — Added (2026-12-03)

A GitHub Actions workflow was added at `.github/workflows/ci.yml` (commit `af00436809fae4ab546c8c2bf3fbd42940d46abb`). It runs on pushes and pull requests targeting `main`, using Python 3.12, and performs:

- Direct-mode pytest suite with runtime warnings treated as errors.
- flake8 over `contracts`, `tests`, `scripts`, and `examples`.
- Python bytecode compilation for those source directories.
- mypy checks for the deployment and example submission scripts.

The workflow file was fetched back from GitHub and verified after commit. At the time of this audit, GitHub reported no workflow run or combined status for the new commit yet; therefore the automated CI configuration is committed, but its first hosted execution is **pending** and is not claimed as passing. Network integration tests are intentionally excluded from this credential-free CI job; Studionet results and the cross-model disagreement limitation remain documented above.


## 10. Latest Persistent Studionet Deployment — 2026-12-03

The deterministic injection-only short-circuit fix was merged into `main` via [PR #2](https://github.com/Prashantmegh/verity-protocol/pull/2), merge commit `9bec845f4242bcebcf90210ce8590421a5d54de1`.

The updated `main` source was deployed to a fresh persistent Studionet contract:

- **Network:** GenLayer Studio `studionet` (Chain ID `61999`)
- **Deployer (ephemeral):** `0x47e019Bae5c96E4CCa792FcBBABb43B3FCbdf2f6`
- **Current persistent contract:** `0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb`
- **Deployment transaction:** `0xf30aaeb792d9be48ad200c6a6b8df52aaea79237810fe6379d8daa05328255cb`
- **Deployment lifecycle:** `decided / accepted`
- **Initial registry stats:** read succeeded; zero claims; unpaused; max evaluation attempts 5.

### Fresh deployment accepted-claim smoke test

- **Example:** `accepted_multi_source_release`
- **Transaction:** `0x79c580caf866b7f90b3e146788df88b11b9e9ebf8c3d9ebaa7e5cedc131f143b`
- **Claim ID:** `ecr-000001-86f7647dc2`
- **Outcome:** `ACCEPTED`
- **Confidence / source agreement:** 10000 / 10000 bps
- **Sources:** 2 available, both HTTP 200 and `SUPPORTS`; 0 unavailable; no contradictions.
- **Evaluation attempts:** 1.
- **Persistence:** `get_claim()` read-back succeeded.

This confirms the latest persistent deployment's basic accepted-claim path. It is a smoke test, not a complete security certification.

### Injection-only adversarial test status

The merged code has a focused Studionet integration test result on its feature branch: **1 passed, 2 deselected** for `test_conflicting_evidence_and_prompt_injection_on_network`. GitHub Actions Windows CI also passed the direct-mode suite, flake8, compileall, and mypy.

A new CLI verifier, `examples/verify_injection_resistance.py`, has been added to submit a fresh synthetic injection-only source directly to an existing deployment and assert:

- `INCONCLUSIVE` final status
- confidence at most 5000 bps
- source agreement exactly 0
- one available source flagged for injection
- `NEUTRAL` verdict and zero relevance

**Important:** The CLI verifier was executed successfully against the current persistent address. **Persistent-deployment adversarial verification: PASS.**

- **Transaction:** `0x5360eb7acbaf2bf268424d0ce37507e883b909a7fb5754f4ff1a81f961b173b5`
- **Claim ID:** `ecr-000002-0ac5731172`
- **Lifecycle:** `decided / accepted` (the transaction completed successfully; the claim's evidence verdict is INCONCLUSIVE)
- **Persisted claim status:** `INCONCLUSIVE`
- **Confidence / source agreement:** 5000 / 0 bps
- **Evidence:** 1 available source, HTTP 200, marked `injection_suspected=true`, verdict `NEUTRAL`, relevance 0.
- **Persisted rationale:** all available evidence sources contained suspected prompt injection and were excluded from assessment.

This confirms the deployed contract's injection-only path end-to-end on Studionet. It is a targeted adversarial test, not a full independent security audit.


## 11. Final merge — 2026-12-03

PR #3 (final verification, adversarial verifier, and refreshed deployment documentation) was squash-merged into `main`.

- **PR:** https://github.com/Prashantmegh/verity-protocol/pull/3
- **Merge commit:** `e7669be624c1d07c82fd3a8d5e63d94d946c3487`
- **CI:** Windows direct-mode tests, flake8, compileall, and mypy all passed on the final PR head.
- **Studionet adversarial test:** passed; transaction `0x5360eb7acbaf2bf268424d0ce37507e883b909a7fb5754f4ff1a81f961b173b5`.
