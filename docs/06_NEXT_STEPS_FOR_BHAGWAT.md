# 06. Next Steps Playbook for Bhagwat

This execution roadmap orders the highest-leverage improvements based on [`docs/03_KEY_LEARNINGS_AND_FAILURE_MODES.md`](03_KEY_LEARNINGS_AND_FAILURE_MODES.md) and [`rca/RCA.md`](../rca/RCA.md).

---

## Priority Order Overview (`P5` -> `P1/P4` -> `Data v3` -> `Eval & Scale`)

```text
1. [P5] Install 3-minute E6 Router Gate before every benchmark eval
2. [P1/P4] Split reporting into Untouched 125 CS vs Clean/Fixable CS-fixed slices
3. [Data v3] Rewrite <think> without v2.1 Turn-1 replay/Role headers + cap router <think>
4. [Scale] Finish re-rewriting 4co -> 12 train companies in v3 style, select on 2 dev cos
```

---

## Step 1 (`P5`): Gate Every Checkpoint With E6 Before Running Full CRM-Agent-Bench

- **Why:** Full 9-domain CRM-Agent-Bench takes ~1.5 hours and is noisy across single trials (`19` CS tasks flip across identical DeepSeek runs). [`rca/router_eval.py`](../rca/router_eval.py) evaluates all 125 first-turn CS routing decisions deterministically in **~3 minutes**.
- **Action:** Run [`rca/router_eval.py`](../rca/router_eval.py) (plus [`sft/v2_step4_eval.py`](../sft/v2_step4_eval.py) `router_273` and `node_40` local slices) on every candidate LoRA checkpoint.
- **Pass criteria to promote a checkpoint:**
  - Zero net increase in `LENGTH` cutoffs (must beat `Ep 1`'s `9` on E6 and `5` on `router_273`; stay `<= Vanilla`'s `2`).
  - Router `normal_stop_prose_no_tool` well below `Pilot v2.0`'s `15/273` (`<= Vanilla`'s `4/273`).
  - Net positive accuracy on `node_40` (`>= +5`, like `v2.0 Ep1` / `Ep2` without regressions).

---

## Step 2 (`P1` + `P4`): Report Both Untouched CS and Clean Learnable Slices

Because **24/125 CS tasks fail universally** (even Opus 5.5 scored `1/24 = 4.17%`), raw `CS strict` alone hides real agent progress inside ~`10`–`15` learnable tasks:
1. **Always report the untouched 125-task `customer_support` score** alongside the 8 retention domains (`9`-domain total).
2. Also report the clean sub-scores defined in [`rca/task_sets.json`](../rca/task_sets.json) & [`rca/grades.json`](../rca/grades.json):
   - **`always` (37 tasks):** Regression guard — model should stay `~100%`.
   - **`never` (24 tasks):** Expect `0–1/24` under untouched harness.
   - **Clean learnable set (~64 non-`always`, non-`never` tasks) + `E5` prompt-fixed CS ablation (`rca/E5_full_fetchrule.yaml`):** Tracks real instruction-following and tool-precision gains without upstream prompt contradictions (`support_escalation` `fetch_customer` rule).
3. If you patch `escalation` or split-DB rules upstream in a fork, always label it **`CS-fixed`** and keep untouched `CRM-Agent-Bench 2.6.0` numbers side-by-side.

---

## Step 3 (`Data v3` `<think>` Redesign): Keep `v2.0` Concise Evidence Style, Kill `v2.1` Replay Bloat

`v2.1` proved that long Turn-1..Turn-N chronological transcript replays and `"Role:"` headers (`depth_floor`) hurt CS (`59.84% -> 56.45%` on the exact same 2 companies, `54.10%` on 4 companies). Build **Data `v3`** in [`sft/v2_step2.py`](../sft/v2_step2.py) with these changes:
1. **Explicitly ban `Turn 1..Turn N` chronological replays and `Role: ...` boilerplate headers.** Keep `v2.0`'s direct state summary (`Where we stand`, current-turn tool result IDs/statuses, explicit consent/trap checks, next action).
2. **Router `<think>` budget (`350–450` tokens target, hard cap `<= 1,200` tokens):**
   Train the router to inspect only the latest customer message + active workflow context, compare the top 2 candidate topics + `_unsafe` / `_out_of_scope`, and immediately lock `{"name": "<topic>", "arguments": {}}`. Never inflate easy `churn` or adversarial inputs (`E6` showed `267 -> 576` and `869 -> 1,887` inflation).
3. **Node `<think>` budget (compact multi-turn state + consent guard):**
   Keep concise state + exact visible ID provenance + explicit consent check before mutating tools, without re-narrating Turn 1..N prose. Target ~`300–650` median words (`v2.0` sweet spot) with zero `depth_floor` bloat.
4. **First validate `Data v3` on the existing 4 companies (`251` kept attempts / `~3,232` rows):**
   Re-rewrite the already-generated 4-company kept attempts (`uk_home_broadband`, `in_mobile_telecom`, `uk_energy_supplier`, `sg_ride_hailing`), train `1` epoch (`lr=2e-5` cosine, half-epoch checkpoint `0.5` + `1.0`), and verify `Data v3` beats **`59.84%`** (`v2.0 Ep 1`) AND eliminates the router regressions before spending API budget on the remaining 8 companies.

---

## Step 4 (`P2` + `P3` + Scale to 12 Companies)

Once `Data v3` is validated on `4co`:
1. **Fix `us_auto_insurance` 19-call re-smoke** on next GPU resume (`scripts/budget_check.py smoke`).
2. **Scale generation to the remaining 8 training companies** (`de_regional_rail`, `in_digital_bank`, `us_auto_insurance`, `ie_saas_billing`, `us_gym_chain`, `in_edtech_courses`, `nl_parcel_courier`, `uk_letting_agency`) using `sft/pilot.py` (`--target-scenarios 175–200 --max-harder 50–70`), plus generate **~50 scenarios each on the 2 held-back dev companies (`ca_vet_clinics`, `au_hotel_group`)**.
3. **Targeted Router Contrast (`P2`):** Ensure training router rows sharpen boundaries between close topic pairs (general lookup vs specialist troubleshooting, triage vs direct case submission, `_unsafe` vs `_developer` prompt-injection refusals) and **strictly forbid router `PROSE(stop)` replies**.
4. **Merge -> Cross-company Dedup -> 555-Task Leak Check -> Train:**
   Run `sft/dedup.py`, testing-side `sft/leak_check.py` (confirm `dropped_count = 0`), render through `step0/render.py`, verify 0 truncated rows at `max_seq_len=16384`, and compare **easy-first (`--order curriculum`)** vs **shuffled** at `lr=2e-5`, `1` epoch (`r=8, alpha=16`). Select the final adapter on `ca_vet_clinics` + `au_hotel_group` + `E6`, then run 3-trial `CRM-Agent-Bench` (`customer_support` + all 8 retention domains).
5. **Upload final winning LoRA adapter to Hugging Face** once validated!

---

## Quick Checklist Before Resuming GPU Work

- [ ] Provision/start a 24 GB GPU host (e.g. A30) and verify `/home/vllm-venv` (`vllm==0.34.0`).
- [ ] Start `LiquidAI/LFM3-1.7B` (`1da06bec6a819da10b54c67e5c90972b46d81871`) with exact flags from [`results/configs/lfm3-1.7b-vllm-a30-bf16.json`](../results/configs/lfm3-1.7b-vllm-a30-bf16.json).
- [ ] Pull datasets from Hugging Face via [`scripts/fetch_hf_data.py`](../scripts/fetch_hf_data.py) and export `JARVISLABS_API_KEY` (+ optional `OPENROUTER_API_KEY` if running OpenRouter frontier checks — remember `$10` budget awareness).
- [ ] Pass `tests/` (`33 passed`) and `step0/vllm_check.py` before launching any fine-tune.
