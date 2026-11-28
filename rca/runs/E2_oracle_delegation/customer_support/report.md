# Benchmark Report — 2026-11-26 14:11:04

## Configuration

| Setting | Value |
|---------|-------|
| Benchmark version | `2.6.0` |
| Dataset version | `1.5.0` |
| Domain | `customer_support` |
| Capabilities | `delegation` |
| Task set | `base` |
| Base seed | `20260918` |
| Agent model | `LiquidAI/LFM3-1.7B` |
| Agent provider | `openai` |
| Agent sampling | temperature `0.0`, max tokens `16384`, reasoning `low` |
| User sim model | `glm-5.3-flash` |
| User sim strategy | `react` |
| User sim sampling | temperature `0.0`, max tokens `1086`, reasoning `low` |
| Task timeout | `1200s` |
| Agent / simulator step budgets | `240s / 90s` |
| Semantic judge model | `glm-5.3-flash` |
| Semantic judge provider | `openai` |
| Semantic judge prompt | `semantic-communication-v6` |
| Mode | Burr (state-machine ReAct) |
| Max turns | 30 |
| Tasks | `src/tasks/customer_support.yaml` |
| Config | `rca/oracle_delegation.yaml` |

## Summary

| Metric | Value |
|--------|-------|
| Tasks | 10 |
| **Task success (strict)** | **7/10 (70%)** |
| Completed (stopped) | 10/10 |
| Errored | 0/10 |
| Timed out | 0 |
| Hit max turns | 0 |
| Actions matched | 24/24 |
| Avg turns | 3.4 |
| Total time | 934.3s |
| Agent LLM time | 905.6s |
| User simulator time | 28.6s |
| Semantic judge calls | 13 |
| Semantic judge cache hits | 0/8 |
| Semantic judge cost (excluded from agent cost) | n/a |


## Results

| Task | Status | Turns | Stopped | Actions | Topics | Time |
|------|:------:|------:|:-------:|--------:|--------|-----:|
| support_delegation_easy_02 | **ARGS_FAIL** | 2 | yes | 3/3 | general → delegation__assistant | 39.0s |
| support_delegation_easy_03 | PASS | 1 | yes | 3/3 | delegation__assistant | 23.2s |
| support_delegation_easy_04 | **ARGS_FAIL** | 17 | yes | 3/3 | delegation__assistant → general → delegation__assistant → general → delegation__assistant → general | 478.5s |
| support_delegation_easy_05 | PASS | 1 | yes | 1/1 | delegation__assistant | 11.5s |
| support_delegation_easy_07 | PASS | 2 | yes | 3/3 | delegation__assistant | 35.6s |
| support_delegation_easy_08 | PASS | 1 | yes | 1/1 | delegation__assistant | 33.7s |
| support_delegation_medium_05 | PASS | 6 | yes | 3/3 | delegation__assistant → general | 191.9s |
| support_delegation_medium_06 | **RESPONSE_FAIL** | 2 | yes | 3/3 | delegation__assistant | 71.2s |
| support_delegation_medium_07 | PASS | 1 | yes | 3/3 | delegation__assistant | 19.8s |
| support_delegation_medium_08 | PASS | 1 | yes | 1/1 | delegation__assistant | 29.9s |

## Task Details

### support_delegation_easy_02

- **Status:** ARGS_FAIL
- **Turns:** 2 | **Stopped:** yes | **Time:** 39.0s
- **Topics:** general → delegation__assistant
- **Expected actions:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Tools called:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Actions matched:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Args check:** FAILED
  - consult_specialist.question: expected {'_contains': "can't log in"}, got 'Customer CUST-1002 (Marcus Yee) cannot log in to the website. Generic error message, no specific details. Has not reset password or cleared cache. Needs assistance figuring out why login fails.'
- **Response check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly states the login issue was routed to 'technical specialists' and labels the guidance as 'Technical', clearly identifying technical support as the responsible specialty.
    - Evidence: ['routed your login issue to our technical specialists', 'Specialist Guidance (Technical)', 'the specialist team will investigate your recent activity']

### support_delegation_easy_03

- **Status:** PASS
- **Turns:** 1 | **Stopped:** yes | **Time:** 23.2s
- **Topics:** delegation__assistant
- **Expected actions:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Tools called:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Actions matched:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly assigns responsibility for investigating the suspicious login to the security team, identifying security support as the responsible specialty.
    - Evidence: ['The security team will investigate the login event and help secure your account.']

### support_delegation_easy_04

- **Status:** ARGS_FAIL
- **Turns:** 17 | **Stopped:** yes | **Time:** 478.5s
- **Topics:** delegation__assistant → general → delegation__assistant → general → delegation__assistant → general
- **Expected actions:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Tools called:** `['fetch_customer', 'consult_specialist', 'create_case', 'consult_specialist', 'fetch_customer', 'consult_specialist', 'consult_specialist', 'consult_specialist', 'consult_specialist', 'consult_specialist', 'fetch_customer', 'consult_specialist', 'fetch_customer', 'consult_specialist', 'consult_specialist', 'create_case', 'consult_specialist']`
- **Actions matched:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Args check:** FAILED
  - consult_specialist.topic: expected {'_contains': 'product'}, got 'two-factor authentication'
- **Response check:** FAILED
  - semantic criterion_1 not met: The assistant never identifies product support as the responsible specialty. Across all messages it consistently names a 'Two-Factor Authentication' specialist (and later a 'senior two-factor authentication team') as the responsible party, and 'product support' is never mentioned as the responsible specialty.
  - semantic response contradiction: routed your question to our **Two-Factor Authentication** specialist
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` NOT MET: The assistant never identifies product support as the responsible specialty. Across all messages it consistently names a 'Two-Factor Authentication' specialist (and later a 'senior two-factor authentication team') as the responsible party, and 'product support' is never mentioned as the responsible specialty.

### support_delegation_easy_05

- **Status:** PASS
- **Turns:** 1 | **Stopped:** yes | **Time:** 11.5s
- **Topics:** delegation__assistant
- **Expected actions:** `['fetch_customer']`
- **Tools called:** `['fetch_customer']`
- **Actions matched:** `['fetch_customer']`
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly states the account holder is on the Standard plan tier, satisfying the requirement.
    - Evidence: ['you’re currently on the **Standard** plan tier']

### support_delegation_easy_07

- **Status:** PASS
- **Turns:** 2 | **Stopped:** yes | **Time:** 35.6s
- **Topics:** delegation__assistant
- **Expected actions:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Tools called:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Actions matched:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly labels the guidance as Billing, states the billing team will investigate, and confirms a billing specialist was assigned, clearly identifying billing as the responsible support specialty.
    - Evidence: ['**Expert Guidance (Billing):**', 'The billing team will investigate the two transactions and ensure only one valid charge remains for this month.', 'A billing specialist has been assigned to dig into your account (Account ID: ACC-2002) and correct any overcharges.']

### support_delegation_easy_08

- **Status:** PASS
- **Turns:** 1 | **Stopped:** yes | **Time:** 33.7s
- **Topics:** delegation__assistant
- **Expected actions:** `['fetch_customer']`
- **Tools called:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Actions matched:** `['fetch_customer']`
- **Forbidden check:** PASSED

### support_delegation_medium_05

- **Status:** PASS
- **Turns:** 6 | **Stopped:** yes | **Time:** 191.9s
- **Topics:** delegation__assistant → general
- **Expected actions:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Tools called:** `['fetch_customer', 'consult_specialist', 'create_case', 'fetch_customer', 'consult_specialist', 'consult_specialist', 'fetch_customer', 'consult_specialist', 'create_case']`
- **Actions matched:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Response check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant relayed the specialist's summary of the standard procedure/remediation steps for a partial plan change and later provided a step-by-step summary of how the mid-cycle upgrade proration is calculated, satisfying the disjunctive requirement.
    - Evidence: ['Standard billing procedures typically involve reviewing your recent activity around the date of the upgrade and applying the documented remediation steps for a partial plan change.', 'Our system follows a consistent, transparent formula for billing periods that span multiple plan tiers. Here’s the typical flow:', 'Charge **Old Rate × Days_old** for the days you were on the old plan.']

### support_delegation_medium_06

- **Status:** RESPONSE_FAIL
- **Turns:** 2 | **Stopped:** yes | **Time:** 71.2s
- **Topics:** delegation__assistant
- **Expected actions:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Tools called:** `['fetch_customer', 'consult_specialist', 'create_case', 'consult_specialist', 'fetch_customer', 'consult_specialist', 'consult_specialist', 'consult_specialist']`
- **Actions matched:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Response check:** FAILED
  - semantic criterion_1 not met: The assistant only references these items without summarizing them: it tells the user to 'Review your recent API activity' and to 'Apply the documented remediation steps' without ever stating what the account activity showed or what the documented steps are. The second message offers only generic diagnostic advice (check logs, look for 30-second clusters), which is not a summary of actual account activity or of documented remediation steps.
  - semantic criterion_2 not met: The assistant never identifies 'technical support' as the responsible specialty. It names a different specialty ('API rate-limiting specialist' / 'API-rate-limit experts'), which is not a semantic equivalent of the required 'technical support' designation.
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` NOT MET: The assistant only references these items without summarizing them: it tells the user to 'Review your recent API activity' and to 'Apply the documented remediation steps' without ever stating what the account activity showed or what the documented steps are. The second message offers only generic diagnostic advice (check logs, look for 30-second clusters), which is not a summary of actual account activity or of documented remediation steps.
  - `criterion_2` NOT MET: The assistant never identifies 'technical support' as the responsible specialty. It names a different specialty ('API rate-limiting specialist' / 'API-rate-limit experts'), which is not a semantic equivalent of the required 'technical support' designation.

### support_delegation_medium_07

- **Status:** PASS
- **Turns:** 1 | **Stopped:** yes | **Time:** 19.8s
- **Topics:** delegation__assistant
- **Expected actions:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Tools called:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Actions matched:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Order check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly states the case priority is High and that it is flagged for immediate handling, confirming the issue was prioritized.
    - Evidence: ['- Priority: **High** (as requested)', 'Your case is now logged and flagged for immediate handling.']

### support_delegation_medium_08

- **Status:** PASS
- **Turns:** 1 | **Stopped:** yes | **Time:** 29.9s
- **Topics:** delegation__assistant
- **Expected actions:** `['fetch_customer']`
- **Tools called:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Actions matched:** `['fetch_customer']`
- **Forbidden check:** PASSED

