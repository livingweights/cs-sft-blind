# 02. Experiment Results & Complete Quantitative Scoreboard

All numbers below come directly from [`results/scoreboard.json`](../results/scoreboard.json), [`rca/RCA.md`](../rca/RCA.md), [`rca/never24_opus55_summary.json`](../rca/never24_opus55_summary.json), [`examples/v2_0_vs_v2_1_paired_think.md`](../examples/v2_0_vs_v2_1_paired_think.md), and on-disk files in [`data/pilot/`](../data/pilot/).

---

## 1. Master CRM-Agent-Bench Scoreboard

*(Config: [`results/configs/crm-agent-bench-lfm3-1.7b-glm-5.3-flash-max-judge.json`](../results/configs/crm-agent-bench-lfm3-1.7b-glm-5.3-flash-max-judge.json) unless noted — `glm-5.3-flash` low-effort simulator, `glm-5.3-flash` max-effort semantic judge, `temperature=0.0`, `MAX_TURNS=30`, `LLM_MAX_TOKENS=16384`.)*

| Run ID | Model / Checkpoint | CS Passed / Scored (`infra`) | **CS Strict** | 9-Domain Passed / Scored (`infra`) | **9-Domain Strict** |
|---|---|---|---:|---|---:|
| `20261121T141326Z` | **Vanilla `LFM3-1.7B`** | `71 / 122` (`3`) | **58.20%** | `445 / 544` (`11`) | **81.80%** |
| `20261122T042643Z` | **DeepSeek V4.1 Flash (Run 1, CS)** | `74 / 122` (`3`) | **60.66%** | — | — |
| `20261121T211414Z` | **DeepSeek V4.1 Flash (Run 2)** | `63 / 99` (`0`*) | **63.64%** | `456 / 524` (`5`) | **87.02%** |
| `20261123T115540Z` | Phase-2 LoRA v1 (smoke) | `5 / 8` (`0`) | **62.50%** | — | — |
| `20261123T120728Z` | **Phase-2 LoRA v1** (`145k` tok/ep, `lr=1e-4`, 2 ep) | `50 / 123` (`2`) | **40.65%** | — | — |
| `20261124T084434Z` | **Pilot v2.0 Epoch 1** (`64` st, `lr=2e-5`) | `73 / 122` (`3`) | **59.84%** | `451 / 543` (`12`) | **83.06%** |
| `20261124T100400Z` | **Pilot v2.0 Epoch 2** (`128` st, `lr=2e-5`) | `69 / 122` (`3`) | **56.56%** | — | — |
| `20261126T012815Z` | **4-co v2.1 Epoch 0.5** (`101` st, `lr=2e-5`) | `62 / 121` (`4`) | **51.24%** | — | — |
| `20261126T012815Z` | **4-co v2.1 Epoch 1** (`202` st, `lr=2e-5`) | `66 / 122` (`3`) | **54.10%** | — | — |
| `20261126T060756Z` | **2-co v2.1 Epoch 1** (`64` st isolation) | `70 / 124` (`1`) | **56.45%** | — | — |

*\*DeepSeek Run 2 CS process stalled on task 100/125 after a 27-minute API hang, leaving 99 scored traces; the combined 555-task merged result (8 non-CS domains from Run 2 + full 125-task CS Run 1) is `467/547` (`85.37%` strict scored, `84.14%` 555-basis).*

---

## 2. Full 9-Domain Retention Comparison (Vanilla vs. Pilot v2.0 Ep 1 vs. DeepSeek V4.1 Flash)

*(All percentages are strict success over scored tasks = `passed / scored`.)*

| Domain | Vanilla `LFM3-1.7B` | **Pilot v2.0 Ep 1** | Delta (v2.0 − Vanilla) | DeepSeek V4.1 Flash |
|---|---:|---:|---:|---:|
| `customer_support` (target) | 58.20% (`71/122`) | **59.84%** (`73/122`) | **+1.64 pp** | 60.66% (`74/122`, Run 1) / 63.64% (`63/99`, Run 2) |
| `field_service` | 82.61% (`19/23`) | **86.96%** (`20/23`) | **+4.35 pp** | 91.30% (`21/23`) |
| `itsm` | 92.06% (`58/63`) | 90.62% (`58/64`) | −1.44 pp | 96.92% (`63/65`) |
| `marketing` | 90.48% (`19/21`) | **95.00%** (`19/20`) | **+4.52 pp** | 95.24% (`20/21`) |
| `onboarding` | 92.68% (`38/41`) | 87.50% (`35/40`) | −5.18 pp | 95.12% (`39/41`) |
| `payments` | 88.57% (`62/70`) | **91.67%** (`66/72`) | **+3.10 pp** | 95.89% (`70/73`) |
| `retail` (seed source for Step 0) | 85.26% (`81/95`) | **87.23%** (`82/94`) | **+1.97 pp** | 87.37% (`83/95`) |
| `sales` | 77.78% (`14/18`) | **83.33%** (`15/18`) | **+5.55 pp** | 83.33% (`15/18`) |
| `travel` | 91.21% (`83/91`) | **92.22%** (`83/90`) | **+1.01 pp** | 92.13% (`82/89`) |
| **Unseen 7 Domains (excl CS & Retail)** | **89.60%** (`293/327`) | **90.52%** (`296/327`) | **+0.92 pp** | **93.35%** (`309/331`) |
| **All 9 Domains Total** | **81.80%** (`445/544`) | **83.06%** (`451/543`) | **+1.26 pp** | **85.37%** (`467/547`, merged) |

---

## 3. Training Runs & Hyperparameters

All runs used `LiquidAI/LFM3-1.7B` (`1da06bec6a819da10b54c67e5c90972b46d81871`), `grad_accum=16`, `max_seq_len=16384`, completion-only cross-entropy loss (`-100` masked prompt tokens), **0 dropped rows**, and LoRA (`r=8, alpha=16, dropout=0.05` on all linear layers) on a single 24 GB A30 (`7.41–8.12 GB` peak VRAM).

| Run | Data Rows (`router` / `node`) | Supervised Tokens / Epoch | Epochs | Global Steps | LR | First Loss -> Final Loss | Wall Time | Peak VRAM |
|---|---|---:|---:|---:|---:|---|---:|---:|
| `phase2_v1` | `1,030` | `144,938` | `2` | `130` | `1e-4` | `0.7165 -> 0.5602` | `1,597.7s` | `7.41 GB` |
| `pilot_v2_0` | `1,020` | `920,550` | `2` | `128` (`64`/ep) | `2e-5` | `2.1632 -> 1.3499` | `2,145.9s` | `7.78 GB` |
| `pilot_v2_1_2co` | `1,019` | `1,185,581` | `1` | `64` | `2e-5` | `2.0740 -> 1.4773` | `1,138.9s` | `8.12 GB` |
| `pilot_v2_1_4co` | `3,232` (`919` / `2,313`) | `3,587,049` | `1` | `202` (`101`/0.5) | `2e-5` | `2.1402 -> 1.0597` | `6,622.0s` | `8.12 GB` |

---

## 4. Local Eval Slices (`router_273` and `node_40`)

Evaluated locally inside the synthetic `v2` packs (`sft/v2_step4_eval.py` & `data/pilot/v2/vanilla_ref/summary.json`):

| Checkpoint | `router_273` Exact | `router_273` Eff Topic | `router` Recov / Regress (Net) | Router Prose Stops | Router Length Cutoffs (`2048`) | Router `<think>` Med / Mean | `node_40` Match | `node_40` Recov / Regress (Net) | Node `<think>` Med / Mean |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Vanilla** | `206` (`75.5%`) | `207` (`75.8%`) | baseline | `4` | `2` | `437` / `496.5` | `20/40` (`50.0%`) | baseline | `312`* / `530.5`* |
| **v2.0 Ep 1** | `199` (`72.9%`) | `207` (`75.8%`) | `+18 / -25 (-7)` | `15` | `5` | `479` / `573.1` | `25/40` (`62.5%`) | `+7 / -2 (+5)` | `428.0` / `576.4` |
| **v2.0 Ep 2** | `196` (`71.8%`) | `205` (`75.1%`) | `+17 / -27 (-10)` | `18` | `2` | `507` / `565.9` | `30/40` (`75.0%`) | `+10 / -0 (+10)` | `624.5` / `776.8` |
| **2-co v2.1 Ep 1** | **`204`** (`74.7%`) | **`208`** (`76.2%`) | `+10 / -12 (-2)` | **`12`** | `3` | `468` / `572.0` | `24/40` (`60.0%`) | `+5 / -1 (+4)` | `433.0` / `668.8` |
| **4-co v2.1 Ep 0.5** | `195` (`71.4%`) | `197` (`72.2%`) | `+22 / -33 (-11)` | `19` | `4` (`2` w/o + `2` w/ tool) | `287` / `390.1` | `28/40` (`70.0%`) | `+8 / -0 (+8)` | `624.5` / `974.7` |
| **4-co v2.1 Ep 1** | `186` (`68.1%`) | `197` (`72.2%`) | `+33 / -53 (-20)` | **`23`** | **`6`** | `510` / `560.0` | `28/40` (`70.0%`) | `+10 / -2 (+8)` | `855.5` / `926.3` |

*\*Vanilla `312`/`530.5` is across all `n=757` node requests in `v2/vanilla_ref/summary.json`; vanilla scored `20/40` (`50.0%`) on the `node_40` subset.*

---

## 5. `<think>` Word Length vs. Compression Density (`v2.0` vs. `v2.1`)

From [`examples/v2_0_vs_v2_1_paired_think.md`](../examples/v2_0_vs_v2_1_paired_think.md):

| Split | Median Words | Mean Words | Compression (`zlib`) | Unique Bigrams | Turn-1 Replay | `Role:` Boilerplate |
|---|---:|---:|---:|---:|---:|---:|
| **Train v2.0 (2co, router)** | 511 | 540.3 | 0.458 | 0.895 | 21.2% | 0.0% |
| **Train v2.0 (2co, node)** | 565 | 654.1 | 0.433 | 0.850 | 0.0% | 0.0% |
| **Train v2.1 (2co, router)** | 611 | 633.9 | 0.447 | 0.867 | **100.0%** | **93.8%** |
| **Train v2.1 (2co, node)** | **796 (+41%)** | **824.3** | 0.414 | 0.814 | **100.0%** | **88.7%** |
| **Train v2.1 (4co, node)** | 770 | 800.4 | 0.418 | 0.817 | **100.0%** | **88.8%** |
| **Infer `node_40`: v2.0 Ep 1** | 280.5 | 383.9 | 0.527 | 0.866 | 0.0% | 0.0% |
| **Infer `node_40`: 2co v2.1 Ep 1** | 279.5 | 437.6 | 0.521 | 0.845 | 0.0% | 0.0% |
| **Infer `node_40`: 4co v2.1 Ep 1** | **519.0 (+85%)** | **571.1** | **0.456** | 0.842 | **70.0%** | **95.0%** |

---

## 6. Synthetic Company Synthesis, Dedup & Leak Check Yield

| Company | Scenarios Written / Oracle OK | Teachers Run (`accepted / exec_pass / attempts`) | Kept After Select & Dedup |
|---|---:|---|---:|
| `uk_home_broadband` | `75 / 74` | `glm-5.3`: `19/31/74`; `deepseek-v4.1-flash`: `0/37/74` (`33` judge err pre-rejudge) | `29` (`467` v2.1 rows) |
| `in_mobile_telecom` | `75 / 74` | `glm-5.3-flash`: `25/41/74`; `deepseek-v4.1-flash`: `0/42/74` (`39` judge err pre-rejudge) | `40` (`552` v2.1 rows) |
| `uk_energy_supplier` | `175 / 161` | `glm`: `32/57/161`, `ds`: `21/54/161`, `gemma`: `27/44/161` (`49` scenarios) | `60` (`722` v2.1 rows) |
| `sg_ride_hailing` | `200 / 191` | `glm`: `69/74/191`, `ds`: `48/79/191`, `gemma`: `63/75/191` (`89` scenarios) | `122` (`1,491` v2.1 rows) |
| **4-Company Merge (`v2_1_4co`)** | **525 / 500** | `253` selected -> `2` dropped by `dedup.py` (`1` exact + `1` MinHash) | **`251` attempts -> `3,232` rows** |
| **Testing-Side Leak Check (`sft/leak_check.py`)** | All `555` CRM tasks scanned | `drop_ids = []` across `v2` (`69`), `v2_1` (`69`), `phaseB` (`184`), `4co` (`251`) | **0 benchmark leaks** |

---

## 7. Post-Blindness RCA (`rca/RCA.md`) & Opus 5.5 on the 24 Never-Pass Tasks

### CS Task Partitions (`rca/task_sets.json`, `rca/grades.json`)
- **`always` (`37/125`):** Passed across every baseline/DeepSeek/Pilot run (`churn` 16, `submission` 10, `routing` 9, negative/triage 3).
- **`never` (`24/125`):** Failed in **every** run across all models (`11` escalation, `8` delegation, `3` submission, `2` triage).
- **Stochastic flips (`19` tasks):** Flipped PASS/FAIL across two identical-config DeepSeek V4.1 Flash runs (`~10%` of shared tasks), capping single-run A/B signal.

### `anthropic/claude-opus-5.5` on the 24 `never` Tasks (`rca/never24_opus55_summary.json`)
- **Result:** **`1 / 24` strict pass (`4.17%`)**, `$5.0194` OpenRouter spend, `997,431` tokens (`933,079` prompt, `64,352` completion incl. `25,032` reasoning), `224` API calls (`79` router calls with `23` = `29.1%` `PROSE(stop)` fallbacks).
- **By Sub-Family:** `support_triage` `1/2`, `support_escalation` `0/11`, `support_delegation` `0/8`, `support_submission` `0/3`.
- **By Failure Bucket:** `PASS`: `1`; `Bucket A` (never reached labelled topic): `14`; `Bucket B` (reached topic, skipped `fetch_customer`): `5`; `Bucket D` (`forbidden_action`): `3`; `Bucket E-I` (`max_turns`/`args`/`judge`): `1`.
- *Note:* `google/gemini-4-neon` returned `HTTP 403: Model google/gemini-4-neon-20261118 is banned` on OpenRouter during smoke testing.

### Ablation Experiments `E1`–`E6` (Verified from [`rca/logs/`](../rca/logs/), [`rca/E6_*.json`](../rca/E6_e1.json), and [`rca/RCA.md`](../rca/RCA.md))
- **`E1` (21 `inode_skip` tasks — [`rca/sets.json`](../rca/sets.json)):** Vanilla scored **`5/19` (`26%`, `2` `SemanticJudgeError`)** ([`E1_vanilla.log`](../rca/logs/E1_vanilla.log)); `Pilot v2.0 Ep 1` scored **`4/21` (`19%`, `0` errors)** ([`E1_e1.log`](../rca/logs/E1_e1.log)).
- **`E2` (Router oracle at Turn 0 on `escalation` and `delegation`):**
  - `escalation` (`22` tasks, [`E2_esc.log`](../rca/logs/E2_esc.log)): **`3/22` (`14%`)** — fixing the router alone barely moves `escalation` because the bottleneck sits inside the `escalation__support` prompt/grader contract.
  - `delegation` (`10` tasks, [`E2_del.log`](../rca/logs/E2_del.log)): **`7/10` (`70%`)** (vs `0/10` baseline!) — proving `delegation` fails mostly because the router never sends users to `delegation__assistant` (only the remaining `3/10` hit node-level `ARGS_FAIL`/`RESPONSE_FAIL`, e.g. `easy_04` 2FA `topic="product"`).
- **`E3` (Prompt rule `"Always call fetch_customer first"` added to `escalation`, [`E3.log`](../rca/logs/E3.log)):** Lifted `escalation` from `3/22` (`14%`) to **`11/22` (`50%`)**.
- **`E5` (Full prompt fix with `fetch_customer` rule across the `21` `inode_skip` tasks, [`E5.log`](../rca/logs/E5.log)):** Lifted strict success on the 21-task slice from `5/19` (`26%`) vanilla / `4/21` (`19%`) Ep1 to **`13/21` (`62%`)**.
- **`E6` (125 first-turn deterministic CS router eval — [`rca/E6_vanilla.json`](../rca/E6_vanilla.json) vs [`rca/E6_e1.json`](../rca/E6_e1.json)):**
  - Exact topic agreement between Vanilla and `Pilot v2.0 Ep 1`: `86 / 125`.
  - Non-topic / special outcomes shifted from Vanilla (**`2` `LENGTH` (`2048`), `3` `PROSE`, `3` `_unsafe`, `1` `_out_of_scope`**) to Ep 1 (**`9` `LENGTH` (`2048`), `1` `PROSE`, `4` `_developer`, `2` `_unsafe`, `1` `_out_of_scope`**) — proving router `<think>` inflation caused `+7` extra `2048`-token truncations (`churn`/easy routing grew `267–383 -> 551–576` tokens; `negative_scam_attempt_01` inflated `869 -> 1,887` tokens).
