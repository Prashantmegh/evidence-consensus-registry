# Demo Guide — Verity Protocol

This guide is a short reviewer walkthrough for the deployed GenLayer Intelligent Contract. It covers the problem, the consensus flow, the verified live transaction, and how to reproduce the example.

## 1. Project in one minute

**Verity Protocol** is a reusable evidence-verification primitive for GenLayer Intelligent Contracts.

A caller submits:
1. A factual claim.
2. One or more public evidence URLs.
3. Natural-language evaluation criteria.

The contract validates and fingerprints the request, then runs `gl.vm.run_nondet(leader_fn, validator_fn)`. The leader fetches and evaluates the evidence. Independent validators fetch the URLs themselves, independently assess the content, compare structured findings, and audit the leader's rationale. Persistent registry state is written only after consensus succeeds.

The final outcome is one of:
- `ACCEPTED` — available evidence satisfies the submitted criteria.
- `REJECTED` — available evidence refutes the claim or fails the criteria.
- `INCONCLUSIVE` — evidence is unavailable, insufficient, or contradictory.

## 2. Live deployment

| Field | Verified value |
| --- | --- |
| Network | GenLayer Studio `studionet` |
| Chain ID | `61999` |
| Current persistent contract | `0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb` |
| Deployment transaction | `0xf30aaeb792d9be48ad200c6a6b8df52aaea79237810fe6379d8daa05328255cb` |
| Deployment lifecycle | `finalized / accepted` |
| Initial registry state | Read-back succeeded; zero claims; unpaused |

The older contract address `0x16e066f60bf6db0cbC07B020A4A1CC2110352D54` is historical and is not the current deployment.

## 3. Three-minute demo walkthrough

### Step A — Explain the input

The verified example is `accepted_multi_source_release` from `examples/example_claims.json`.

**Claim**

> IANA maintains example.org specifically for illustrative documentation examples.

**Evidence URLs**
- `https://example.org/`
- `https://www.iana.org/domains/reserved`

**Evaluation criteria**

> Accept if the official pages confirm example.org is reserved for illustrative use in documents; reject if they state otherwise.

This is a deliberately simple public-evidence example so the reviewer can follow the claim and sources.

### Step B — Explain decentralized evaluation

The example calls the contract's atomic write method:

```python
submit_and_evaluate_claim(
    claim_text,
    evidence_urls,
    evaluation_criteria,
)
```

The important distinction is that validators do not merely trust the leader's JSON response. They independently retrieve the evidence and check the decision, contradiction status, confidence/agreement, per-source findings, and rationale. If consensus does not succeed, persistent claim state is not committed.

### Step C — Show the verified result

The fresh persistent deployment was tested with the example above on 2026-12-03.

| Field | Observed result |
| --- | --- |
| Claim ID | `ecr-000001-86f7647dc2` |
| Final status | **`ACCEPTED`** |
| Confidence | `10000 / 10000` bps (100%) |
| Source agreement | `10000 / 10000` bps (100%) |
| Available sources | `2` |
| Unavailable sources | `0` |
| Contradictions | `false` |
| Evaluation attempts | `1` |
| Consensus lifecycle | `decided / accepted` |

Both evidence sources returned HTTP 200 and were assessed as `SUPPORTS`; neither was flagged for prompt injection. The example script then called `get_claim()` and successfully read the persisted claim back from the deployed contract.

**Submission/evaluation transaction**

`0x79c580caf866b7f90b3e146788df88b11b9e9ebf8c3d9ebaa7e5cedc131f143b`

This is a successful live smoke test of one accepted multi-source claim. It should not be described as proof that every possible claim or adversarial input will always reach consensus.

## 4. Web Dashboard Demo (`app.py`)

In addition to the CLI script below, Verity Protocol includes an ordinary-user-friendly Streamlit dashboard (`app.py`) connected to `0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb`:

1. **Read-only live demo (no private key required):**
   ```powershell
   python -m pip install -r requirements-dashboard.txt
   python -m streamlit run app.py
   ```
   Open `http://127.0.0.1:8501`:
   - By default, the app opens in **Simple Mode** with **Verify a Claim**, **Explore Verified Claims**, and **Recent Activity**.
   - In **Explore Verified Claims**, filter by outcome or keyword and click **View Result** to read plain-language verdicts, validator reasoning, confidence/agreement notes, and source groupings (**Supporting**, **Contradicting**, **Unavailable**, **Excluded**) without needing Claim IDs.
   - Toggle **Advanced / Developer Mode** in the top bar whenever you want Claim ID lookup, submitter search, custom evaluation criteria, registry statistics, or raw on-chain JSON.
2. **Guided verification submission demo (local funded wallet):** Set `$env:GENLAYER_PRIVATE_KEY="0xYOUR_FUNDED_STUDIONET_KEY"` in PowerShell before launching `python -m streamlit run app.py`. In **Verify a Claim**, answer **"What do you want to verify?"**, paste a public **Source URL**, choose the source type, and click **Verify Statement**. Verity automatically generates evaluation criteria, enforces SSRF/duplicate/rate-limit checks, estimates fees, and displays the plain-language result.

---

## 5. Reproduce the example via CLI

From the repository root, with Python 3.12+ and the documented dependencies installed:

```powershell
python examples/submit_examples.py --network studionet --contract 0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb --index 0
```

The script:
1. Connects to `studionet`.
2. Loads the selected example from `examples/example_claims.json`.
3. Checks whether the same fingerprint already exists.
4. Calls `submit_and_evaluate_claim`.
5. Waits for the transaction receipt and prints the consensus lifecycle.
6. Finds the generated claim ID and reads the full record using `get_claim()`.

**Important:** The verified example has already been submitted to this persistent registry. The contract rejects duplicate fingerprints, so running the same example again is not expected to create a second claim. Use a fresh, legitimate claim/evidence/criteria combination for another live submission. Do not put a private key in the command line or commit one to the repository; the script can use an ephemeral account when `--private-key` is omitted.

## 6. What to point out in the code

| File / method | What it demonstrates |
| --- | --- |
| `contracts/evidence_consensus_registry.py` | Intelligent Contract implementation |
| `gl.vm.run_nondet(leader_fn, validator_fn)` | GenLayer leader/validator consensus boundary |
| `validator_fn` | Independent source retrieval and substantive checks |
| `_validate_leader_payload_structure` / evaluation comparison | Decision, contradiction, score, and per-source consistency checks |
| `submit_and_evaluate_claim` | Atomic submit-and-evaluate path; state mutation after consensus |
| `get_claim()` / `get_registry_stats()` | Persistent state read-back and registry observability |
| `app.py` / `services/` / `components/` | Modular Streamlit dashboard, validation, read-only & fee-aware writes |

## 7. Security highlights

- **SSRF and URL hardening:** rejects unsafe schemes, embedded credentials, private/internal/loopback/link-local destinations, IPv4-mapped IPv6 and obfuscated IP forms.
- **Prompt-injection handling:** fetched pages are untrusted data; detected injection-flagged sources are normalized to `NEUTRAL` with zero relevance and excluded from directional evidence decisions.
- **Contradiction handling:** opposing `SUPPORTS` and `REFUTES` source findings deterministically force `INCONCLUSIVE`.
- **Duplicate protection:** normalized request fingerprints prevent repeat submissions of the same claim, URLs, and criteria.
- **Bounded operation:** input sizes, evidence URL count, and evaluation attempts are bounded.
- **State safety:** persistent state is changed only after the non-deterministic consensus call succeeds.
- **Emergency pause:** owner can pause or resume registrations and evaluations; owner cannot override claim verdicts.

These are risk-reduction controls, not a guarantee that external evidence is always truthful or that all validator models will agree.

## 8. Verification scope and honest limitations

- The direct test suite recorded **25/25 passing** with cloudpickle serialization verification enabled.
- Follow-up verification reported for the merged hardening branch recorded **25 direct tests passed**, static checks passed, focused Studionet integration **1/1 passed**, and full Studionet integration **3/3 passed**.
- A separate later Studionet re-verification run recorded **2/3 integration tests passing**. Part 2 of the synthetic prompt-injection scenario ended in `MAJORITY_DISAGREE` across heterogeneous validator models. This limitation is documented in `FINAL_AUDIT.md`.
- The fresh persistent contract deployment and the accepted-claim smoke test described above both succeeded.
- Bradbury deployment and local Docker Localnet remain unverified in the audit environment due to DNS/tooling limitations. The repository's GitHub Actions GenVM contract lint workflow has passed.

For exact commands, test names, and historical run details, see [FINAL_AUDIT.md](FINAL_AUDIT.md). For public methods and data fields, see [API.md](API.md). For the consensus design and threat model, see [ARCHITECTURE.md](ARCHITECTURE.md).

## 9. Suggested closing statement

> Verity Protocol demonstrates how GenLayer can turn public off-chain evidence into a consensus-backed on-chain claim record. The leader and validators independently retrieve and assess sources, deterministic security rules constrain unsafe or injection-flagged evidence, and the registry persists the result only after consensus succeeds. The current Studionet deployment has completed a live accepted-claim smoke test with successful persisted-state read-back.


### Final adversarial verification (Studionet)

The latest persistent contract `0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb` passed the injection-only evidence test.

- Transaction: `0x5360eb7acbaf2bf268424d0ce37507e883b909a7fb5754f4ff1a81f961b173b5`
- Claim ID: `ecr-000002-0ac5731172`
- Persisted result: `INCONCLUSIVE`, confidence 5000 bps, agreement 0 bps.
- The only available source was marked injection-suspected, neutralized (`NEUTRAL`), and assigned zero relevance.

PR #3 has been merged into main. This is targeted end-to-end verification, not a full security certification.
