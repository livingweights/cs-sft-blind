# 05. Data, Company Roster & Hugging Face Inventory

Heavy training exports (>50 MB each) live on Hugging Face so this GitHub repository stays ~25 MB and fast to clone. Lightweight company definitions, scenario JSONs, summaries, leak checks, curated examples, configs, and RCA artifacts are tracked directly in GitHub.

---

## 1. Synthetic Company Roster (14 Pipeline Companies + 2 Early Fixtures)

All 14 pipeline companies are configured in [`data/companies/manifest.json`](../data/companies/manifest.json) and pass [`scripts/budget_check.py`](../scripts/budget_check.py) (`data/phaseA/static.json`, `data/phaseA/smoke_report.json`):

| `company_id` | Company / Industry | Split | Status on `2026-11-26` | Scenarios / Kept |
|---|---|---|---|---|
| `uk_home_broadband` | UK Home Broadband (GBP) | Train (Pilot 1) | Authored + v2 shortened + generated + v2.0 & v2.1 rewritten | `75` (`74` ok) -> `29` kept |
| `in_mobile_telecom` | IN Mobile Telecom (INR) | Train (Pilot 2) | Authored + v2 shortened + generated + v2.0 & v2.1 rewritten | `75` (`74` ok) -> `40` kept |
| `uk_energy_supplier` | Brightmeadow Energy (UK, GBP) | Train (Phase B 1) | v2-style pack + generated + v2.1 rewritten | `175` (`161` ok) -> `60` deduped (`722` rows) |
| `sg_ride_hailing` | Zipkar Ride-Hailing (SG, SGD) | Train (Phase B 2) | v2-style pack + generated + v2.1 rewritten | `200` (`191` ok) -> `122` deduped (`1,491` rows) |
| `de_regional_rail` | Lindenrail Rail (DE, EUR) | Train (Scale) | Phase A authored + static & smoke passed | Pending Phase C generation |
| `in_digital_bank` | Saanjh Bank (IN, INR) | Train (Scale) | Phase A authored + static & smoke passed | Pending Phase C generation |
| `us_auto_insurance` | Ridgeline Mutual Auto Insurance (US, USD) | Train (Scale) | Phase A authored + `account_and_general` description tightened (`159` chars); 19-call re-smoke queued | Pending Phase C generation |
| `ie_saas_billing` | Ledgerloom B2B SaaS Billing (IE, EUR) | Train (Scale) | Phase A authored + static & smoke passed | Pending Phase C generation |
| `us_gym_chain` | IronFern Fitness (US, USD) | Train (Scale) | Phase A authored + static & smoke passed | Pending Phase C generation |
| `in_edtech_courses` | Vidyapath Online Courses (IN, INR) | Train (Scale) | Phase A authored + static & smoke passed | Pending Phase C generation |
| `nl_parcel_courier` | Kanaal Parcels Courier (NL, EUR) | Train (Scale) | Phase A authored + static & smoke passed | Pending Phase C generation |
| `uk_letting_agency` | Fernhollow Lettings (UK, GBP) | Train (Scale) | Phase A authored + static & smoke passed | Pending Phase C generation |
| `ca_vet_clinics` | Canadian Vet Clinics | **Held-back Dev** | Phase A authored + static & smoke passed | Reserve strictly for local checkpoint selection |
| `au_hotel_group` | Australian Hotel Group | **Held-back Dev** | Phase A authored + static & smoke passed | Reserve strictly for local checkpoint selection |

*(Two additional early directories exist in `data/companies/`: `larkspoke_cycles` and `test_co`, used for initial prototyping and pack unit-test fixtures.)*

---

## 2. GitHub vs. Hugging Face Storage Split

### What Lives in GitHub (`~25 MB`, zero binaries > 3 MB)
- **Code & tests:** [`step0/`](../step0/), [`sft/`](../sft/), [`scripts/`](../scripts/), [`rca/`](../rca/), [`tests/`](../tests/)
- **Documentation & examples:** [`AGENTS.md`](../AGENTS.md), [`README.md`](../README.md), [`docs/`](../docs/), [`examples/`](../examples/)
- **Benchmark configs & summaries:** [`results/`](../results/) (`scoreboard.json`, pinned `configs/`, `benchmarks/<run>/{manifest,summary}.json`)
- **Company packs & scenario specs:** [`data/companies/`](../data/companies/), [`data/phaseA/`](../data/phaseA/), [`data/scenarios/`](../data/scenarios/)
- **Training/eval metadata & leak audits:** `export_summary.json`, `kept_*.json`, `leak_check_*.json`, `train_summary.json`, `eval/*_summary.json` under [`data/pilot/`](../data/pilot/)
- **RCA traces & scripts:** [`rca/RCA.md`](../rca/RCA.md), [`rca/task_sets.json`](../rca/task_sets.json), [`rca/grades.json`](../rca/grades.json), [`rca/runs/*/calls.jsonl`](../rca/runs/), [`rca/logs/*.log`](../rca/logs/) (Note: `rca/runs/*/judge_cache/` is git-ignored)

### What Lives on Private Hugging Face (`livingweights/cs-sft-blind-synthetic`)
All 9 rendered training JSONLs and the Nov 25 snapshot archive live at **`https://huggingface.co/datasets/livingweights/cs-sft-blind-synthetic`**:

| HF Path | Contents |
|---|---|
| `data/step0/seed_calls.jsonl` | Step 0 retail seed replay calls |
| `data/step0/rows.jsonl` | Step 0 rendered probe + seed rows |
| `data/rows/rows.jsonl` | Phase 1 combined rendered rows |
| `data/pilot/rows/rows.jsonl` | Phase 1 pilot rendered rows |
| `data/pilot/rows/rows_phase2.jsonl` | Phase 2 flat `<think>` training dataset (`1,030` rows) |
| `data/pilot/v2/rows_pilot_v2.jsonl` | **Best dataset (`Pilot v2.0`)**: `1,020` rows across `uk_home_broadband` + `in_mobile_telecom` |
| `data/pilot/v2_1/rows_pilot_v2_1.jsonl` | Isolated `v2.1` control (`1,019` rows across the same 2 pilot companies) |
| `data/pilot/phaseB/rows_phaseB_v2_1.jsonl` | Phase B `v2.1` rows (`uk_energy_supplier` + `sg_ride_hailing`) |
| `data/pilot/v2_1_4co/rows_4co_v2_1.jsonl` | 4-company `v2.1` merged training set (`3,232` rows, `3.59M` tokens/ep) |
| `archives/generated-artifacts-2026-11-25.tar.gz` | Snapshot archive of raw attempts, rewritten JSONs, and vanilla caches |

---

## 3. Fetching HF Datasets Locally

Ensure `HF_TOKEN` is exported (or `huggingface-cli login` cached token exists) and run [`scripts/fetch_hf_data.py`](../scripts/fetch_hf_data.py):

```sh
PY=../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/python

# Inspect remote files
$PY scripts/fetch_hf_data.py --list

# Download the best dataset (Pilot v2.0, 1,020 rows)
$PY scripts/fetch_hf_data.py --only data/pilot/v2/rows_pilot_v2.jsonl

# Download all 9 training JSONL exports into canonical data/ paths
$PY scripts/fetch_hf_data.py --all-exports

# Also pull the Nov 25 snapshot archive of attempts/rewritten JSONs
$PY scripts/fetch_hf_data.py --all-exports --include-archive
```

## 4. Note on Trained LoRA Weights
- **No LoRA adapter weights (`adapter_model.safetensors`) are stored in GitHub or Hugging Face.**
- Existing adapters from `phase2_v1`, `pilot_v2_0`, `pilot_v2_1_2co`, and `pilot_v2_1_4co` were trained on a 24 GB A30 GPU and are not uploaded yet.
- Any checkpoint can be reproduced cleanly from `livingweights/cs-sft-blind-synthetic` using [`sft/train.py`](../sft/train.py) (`Pilot v2.0 Ep 1` takes ~18 minutes / `64` steps on one 24 GB A30 at `7.78 GB` peak VRAM).
