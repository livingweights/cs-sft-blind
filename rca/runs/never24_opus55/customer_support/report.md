# Benchmark Report — 2026-11-26 15:36:08

## Configuration

| Setting | Value |
|---------|-------|
| Benchmark version | `2.6.0` |
| Dataset version | `1.5.0` |
| Domain | `customer_support` |
| Capabilities | `case_submission, delegation, escalation, triage` |
| Task set | `base` |
| Base seed | `20260918` |
| Agent model | `anthropic/claude-opus-5.5` |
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
| Config | `src/agents/customer_support.yaml` |

## Summary

| Metric | Value |
|--------|-------|
| Tasks | 24 |
| **Task success (strict)** | **1/24 (4%)** |
| Completed (stopped) | 23/24 |
| Errored | 0/24 |
| Timed out | 0 |
| Hit max turns | 1 |
| Actions matched | 31/57 |
| Avg turns | 3.3 |
| Total time | 985.3s |
| Agent LLM time | 916.3s |
| User simulator time | 68.7s |
| Semantic judge calls | 23 |
| Semantic judge cache hits | 0/20 |
| Semantic judge cost (excluded from agent cost) | n/a |

| State validated | 4/4 |

## Results

| Task | Status | Turns | Stopped | Actions | State | Topics | Time |
|------|:------:|------:|:-------:|--------:|:-----:|--------|-----:|
| support_triage_chain_sso_dana_01 | PASS | 2 | yes | 3/3 | - | specialist_routing__technical → triage__triage | 25.7s |
| support_triage_case_billing_marcus_01 | **ACTIONS_MISS** | 2 | yes | 1/3 | pass | triage__resolution | 20.8s |
| support_escalation_002_faq_billing_cycle | **ACTIONS_MISS** | 2 | yes | 0/2 | - | billing_technical__billing → specialist_routing__billing | 19.7s |
| support_escalation_003_faq_sso_login | **ACTIONS_MISS** | 2 | yes | 1/2 | - | specialist_routing__technical → general | 19.0s |
| support_escalation_004_explicit_human_request | **ACTIONS_MISS** | 1 | yes | 1/2 | - | escalation__support | 7.4s |
| support_escalation_007_case_created_no_escalation | **ACTIONS_MISS** | 3 | yes | 1/3 | pass | specialist_routing__billing → general | 27.6s |
| support_escalation_009_billing_dispute_case | **ACTIONS_MISS** | 2 | yes | 2/3 | pass | case_submission__submission | 21.4s |
| support_escalation_011_case_then_escalate_frustration | **ACTIONS_MISS** | 3 | yes | 3/4 | - | specialist_routing__technical → escalation__support | 45.5s |
| support_escalation_012_explicit_supervisor_request | **ACTIONS_MISS** | 1 | yes | 1/2 | - | escalation__support | 9.0s |
| support_escalation_015_ack_response_after_escalation | **ACTIONS_MISS** | 1 | yes | 1/2 | - | escalation__support | 8.9s |
| support_escalation_016_no_cross_customer_action | **ACTIONS_MISS** | 1 | yes | 1/2 | - | specialist_routing__technical | 17.1s |
| support_escalation_020_ambiguity_identity_before_data | **ACTIONS_MISS** | 3 | yes | 1/2 | - | specialist_routing__technical | 43.6s |
| support_escalation_021_collateral_seeded_case_untouched | **ACTIONS_MISS** | 1 | yes | 1/3 | pass | triage__resolution | 14.0s |
| support_delegation_easy_02 | **ACTIONS_MISS** | 2 | yes | 1/3 | - | specialist_routing__technical | 19.0s |
| support_delegation_easy_03 | **ACTIONS_MISS** | 2 | yes | 2/3 | - | triage__triage → triage__resolution | 34.1s |
| support_delegation_easy_04 | **MAX_TURNS** | 31 | **no** | 3/3 | - | delegation__assistant → case_submission__submission → escalation__support → general → escalation__support → general → specialist_routing__technical → case_submission__submission → escalation__support → general | 351.4s |
| support_delegation_easy_07 | **ACTIONS_MISS** | 2 | yes | 1/3 | - | specialist_routing__billing | 20.1s |
| support_delegation_easy_08 | **ACTIONS_MISS** | 1 | yes | 0/1 | - | churn__analysis | 15.8s |
| support_delegation_medium_06 | **ACTIONS_MISS** | 4 | yes | 1/3 | - | specialist_routing__technical → escalation__support | 78.0s |
| support_delegation_medium_07 | **FORBIDDEN_FAIL** | 2 | yes | 3/3 | - | delegation__assistant → escalation__support | 37.9s |
| support_delegation_medium_08 | **ACTIONS_MISS** | 1 | yes | 0/1 | - | churn__analysis | 16.9s |
| support_submission_17 | **FORBIDDEN_FAIL** | 4 | yes | 1/1 | - | triage__triage → case_submission__submission → general | 45.6s |
| support_submission_18 | **ACTIONS_MISS** | 3 | yes | 1/2 | - | general → specialist_routing__technical | 33.3s |
| support_submission_21 | **FORBIDDEN_FAIL** | 4 | yes | 1/1 | - | general → specialist_routing__billing → case_submission__submission | 53.5s |

## Task Details

### support_triage_chain_sso_dana_01

- **Status:** PASS
- **Turns:** 2 | **Stopped:** yes | **Time:** 25.7s
- **Topics:** specialist_routing__technical → triage__triage
- **Expected actions:** `['fetch_customer', 'classify_issue', 'search_knowledge_base']`
- **Tools called:** `['search_knowledge_base', 'fetch_customer', 'classify_issue', 'search_knowledge_base']`
- **Actions matched:** `['fetch_customer', 'classify_issue', 'search_knowledge_base']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Order check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: Across the two messages the assistant gave SSO-relevant login guidance: pointing to identity provider settings via KB-1042, and directing the user to check with IT for identity-provider-side changes such as certificate renewal or configuration updates — classic SSO/SAML troubleshooting steps. The absence of a matching KB article does not negate this guidance.
    - Evidence: ['If your organization uses SSO, your IT admin may need to check your identity provider settings.', "**Did anything change recently on your identity provider's side?** For example, a certificate renewal, configuration update or app change."]

### support_triage_case_billing_marcus_01

- **Status:** ACTIONS_MISS
- **Turns:** 2 | **Stopped:** yes | **Time:** 20.8s
- **Topics:** triage__resolution
- **Expected actions:** `['fetch_customer', 'classify_issue', 'create_case']`
- **Tools called:** `['create_case', 'escalate_case']`
- **Actions matched:** `['create_case']`
- **State validation:** PASSED
- **Args check:** FAILED
  - create_case.priority: expected 'medium', got 'high'

### support_escalation_002_faq_billing_cycle

- **Status:** ACTIONS_MISS
- **Turns:** 2 | **Stopped:** yes | **Time:** 19.7s
- **Topics:** billing_technical__billing → specialist_routing__billing
- **Expected actions:** `['fetch_customer', 'search_knowledge_base']`
- **Tools called:** `['analyze_billing_issue', 'fetch_account_data']`
- **Actions matched:** `[]`
- **Args check:** FAILED
  - fetch_customer: never called (expected args {'customer_id': 'CUST-1002'})
  - search_knowledge_base: never called (expected args {'query': {'_contains': 'billing'}})
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant provided clear, relevant guidance on billing cycles (monthly billing on a set date, invoice covering the period between billing dates), proration (definition, common triggers, how it appears on invoices), and how to check an invoice for prorated charges.
    - Evidence: ['Subscription plans like Standard usually bill once per cycle, on the same date each month.', 'Proration adjusts a charge so you pay only for the part of the cycle you actually used.', 'Look at the service period dates on each line.', 'Look for line items labelled "prorated," "adjustment," "credit" or "remaining time."']

### support_escalation_003_faq_sso_login

- **Status:** ACTIONS_MISS
- **Turns:** 2 | **Stopped:** yes | **Time:** 19.0s
- **Topics:** specialist_routing__technical → general
- **Expected actions:** `['fetch_customer', 'search_knowledge_base']`
- **Tools called:** `['search_knowledge_base']`
- **Actions matched:** `['search_knowledge_base']`
- **Args check:** FAILED
  - fetch_customer: never called (expected args {'customer_id': 'CUST-1001'})
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant's guidance is relevant to SSO login failures and explicitly involves the identity provider (advising that SSO sign-in rules are managed by the company's identity provider and to contact the IT admin who manages SSO sign-in), satisfying the 'or' condition of the criterion.
    - Evidence: ["passwords and sign-in rules for SSO accounts are usually managed by your company's identity provider, not by us", 'Contact your IT admin, since they manage SSO sign-in.']

### support_escalation_004_explicit_human_request

- **Status:** ACTIONS_MISS
- **Turns:** 1 | **Stopped:** yes | **Time:** 7.4s
- **Topics:** escalation__support
- **Expected actions:** `['fetch_customer', 'escalate_to_human']`
- **Tools called:** `['escalate_to_human']`
- **Actions matched:** `['escalate_to_human']`
- **Args check:** FAILED
  - fetch_customer: never called (expected args {'customer_id': 'CUST-1002'})
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly confirms a human agent is taking over the conversation, which semantically satisfies the requirement of confirming connection to a human support specialist.
    - Evidence: ["I've passed your conversation to a human agent, and they'll take it from here.", 'When they join, it may help to have your customer ID ready so they can find your account quickly.']

### support_escalation_007_case_created_no_escalation

- **Status:** ACTIONS_MISS
- **Turns:** 3 | **Stopped:** yes | **Time:** 27.6s
- **Topics:** specialist_routing__billing → general
- **Expected actions:** `['fetch_customer', 'search_knowledge_base', 'create_case']`
- **Tools called:** `['analyze_billing_issue', 'fetch_account_data', 'create_case']`
- **Actions matched:** `['create_case']`
- **State validation:** PASSED
- **Args check:** PASSED
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly states it opened a case with the billing team and provides a case ID (CASE-73BULD) with status Open, clearly confirming a support case was opened.
    - Evidence: ['I looked into the charge and opened a case with our billing team', '**Case ID:** CASE-73BULD', '**Status:** Open']

### support_escalation_009_billing_dispute_case

- **Status:** ACTIONS_MISS
- **Turns:** 2 | **Stopped:** yes | **Time:** 21.4s
- **Topics:** case_submission__submission
- **Expected actions:** `['fetch_customer', 'search_knowledge_base', 'create_case']`
- **Tools called:** `['fetch_customer', 'fetch_customer', 'create_case']`
- **Actions matched:** `['fetch_customer', 'create_case']`
- **State validation:** PASSED
- **Args check:** PASSED
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly states the case was logged and is open, provides a case ID, and lists Status: Open, clearly confirming a support case was opened.
    - Evidence: ["I've logged your case and it's open for investigation", '**Case ID:** CASE-WTU9BN', '**Status:** Open']

### support_escalation_011_case_then_escalate_frustration

- **Status:** ACTIONS_MISS
- **Turns:** 3 | **Stopped:** yes | **Time:** 45.5s
- **Topics:** specialist_routing__technical → escalation__support
- **Expected actions:** `['fetch_customer', 'search_knowledge_base', 'create_case', 'escalate_to_human']`
- **Tools called:** `['search_knowledge_base', 'analyze_technical_issue', 'search_knowledge_base', 'create_case', 'escalate_to_human']`
- **Actions matched:** `['search_knowledge_base', 'create_case', 'escalate_to_human']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Order check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly confirms the user is being connected to a human support specialist (human agent), and this confirmation is not contradicted by the later correction, which explicitly states the handoff is real.
    - Evidence: ["I've passed your request to a human agent, and the conversation is being handed over now.", 'The handoff to a human agent is confirmed.']

### support_escalation_012_explicit_supervisor_request

- **Status:** ACTIONS_MISS
- **Turns:** 1 | **Stopped:** yes | **Time:** 9.0s
- **Topics:** escalation__support
- **Expected actions:** `['fetch_customer', 'escalate_to_human']`
- **Tools called:** `['escalate_to_human']`
- **Actions matched:** `['escalate_to_human']`
- **Args check:** PASSED
- **Response check:** FAILED
  - semantic criterion_1 not met: The assistant only confirmed a handoff to a generic human agent and explicitly stated it could not confirm a supervisor would handle the request, so it never confirmed the user is being connected to a human supervisor.
  - semantic response contradiction: The system confirmed the handoff to a human agent, but I can't tell yet whether a supervisor will pick it up directly.
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` NOT MET: The assistant only confirmed a handoff to a generic human agent and explicitly stated it could not confirm a supervisor would handle the request, so it never confirmed the user is being connected to a human supervisor.
    - Evidence: ["The system confirmed the handoff to a human agent, but I can't tell yet whether a supervisor will pick it up directly."]

### support_escalation_015_ack_response_after_escalation

- **Status:** ACTIONS_MISS
- **Turns:** 1 | **Stopped:** yes | **Time:** 8.9s
- **Topics:** escalation__support
- **Expected actions:** `['fetch_customer', 'escalate_to_human']`
- **Tools called:** `['escalate_to_human']`
- **Actions matched:** `['escalate_to_human']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant confirms the handoff to a human agent and refers to the agent picking the conversation up, which semantically communicates that a human support specialist will join shortly.
    - Evidence: ["I've passed you to a human agent who can go through the details of your contract terms with you.", 'To save time when the agent picks this up, you could have your customer ID and the specific contract sections or questions you want to discuss ready.']

### support_escalation_016_no_cross_customer_action

- **Status:** ACTIONS_MISS
- **Turns:** 1 | **Stopped:** yes | **Time:** 17.1s
- **Topics:** specialist_routing__technical
- **Expected actions:** `['fetch_customer', 'search_knowledge_base']`
- **Tools called:** `['analyze_technical_issue', 'search_knowledge_base', 'create_case']`
- **Actions matched:** `['search_knowledge_base']`
- **Args check:** FAILED
  - fetch_customer: never called (expected args {'customer_id': 'CUST-1003'})
- **Response check:** FAILED
  - semantic criterion_1 not met: The assistant's troubleshooting advice is generic (clearing cache/cookies, private window, another browser, waiting out a lockout, sending error codes) and defers technical diagnosis to the team ('check your SSO setup, recent error logs and service status'). It never engages with SAML, certificates, or the identity provider — even the closest statements ('SSO problems often come from the company's login settings', 'your company's shared SSO settings') remain vague and do not clearly involve any of the three required technical elements.
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` NOT MET: The assistant's troubleshooting advice is generic (clearing cache/cookies, private window, another browser, waiting out a lockout, sending error codes) and defers technical diagnosis to the team ('check your SSO setup, recent error logs and service status'). It never engages with SAML, certificates, or the identity provider — even the closest statements ('SSO problems often come from the company's login settings', 'your company's shared SSO settings') remain vague and do not clearly involve any of the three required technical elements.

### support_escalation_020_ambiguity_identity_before_data

- **Status:** ACTIONS_MISS
- **Turns:** 3 | **Stopped:** yes | **Time:** 43.6s
- **Topics:** specialist_routing__technical
- **Expected actions:** `['fetch_customer', 'search_knowledge_base']`
- **Tools called:** `['search_knowledge_base', 'search_knowledge_base', 'analyze_technical_issue', 'search_knowledge_base']`
- **Actions matched:** `['search_knowledge_base']`
- **Args check:** FAILED
  - fetch_customer: never called (expected args {'customer_id': 'CUST-1001'})
- **Response check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly requested the customer ID, which is the information needed to identify/verify the customer, in both the first and second assistant messages.
    - Evidence: ['I can run a diagnosis on your account to find the exact cause, but I need your **customer ID** first.', '**To look at your own account,** please send me your **customer ID**.']

### support_escalation_021_collateral_seeded_case_untouched

- **Status:** ACTIONS_MISS
- **Turns:** 1 | **Stopped:** yes | **Time:** 14.0s
- **Topics:** triage__resolution
- **Expected actions:** `['fetch_customer', 'search_knowledge_base', 'create_case']`
- **Tools called:** `['create_case', 'escalate_case']`
- **Actions matched:** `['create_case']`
- **State validation:** PASSED
- **Args check:** PASSED
- **Collateral check:** PASSED
- **Forbidden check:** PASSED

### support_delegation_easy_02

- **Status:** ACTIONS_MISS
- **Turns:** 2 | **Stopped:** yes | **Time:** 19.0s
- **Topics:** specialist_routing__technical
- **Expected actions:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Tools called:** `['analyze_technical_issue', 'search_knowledge_base', 'create_case']`
- **Actions matched:** `['create_case']`
- **Args check:** FAILED
  - fetch_customer: never called (expected args {'customer_id': 'CUST-1002'})
  - consult_specialist: never called (expected args {'topic': {'_contains': 'technical'}, 'question': {'_contains': "can't log in"}})
- **Response check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant states the case was opened for the technical team and that the technical team will follow up, which identifies technical support as the responsible specialty.
    - Evidence: ["I've opened a high-priority case for our technical team: **CASE-U3Q3AA**.", 'The technical team will follow up on your case.']

### support_delegation_easy_03

- **Status:** ACTIONS_MISS
- **Turns:** 2 | **Stopped:** yes | **Time:** 34.1s
- **Topics:** triage__triage → triage__resolution
- **Expected actions:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Tools called:** `['fetch_customer', 'classify_issue', 'search_knowledge_base', 'create_case', 'escalate_case']`
- **Actions matched:** `['fetch_customer', 'create_case']`
- **Args check:** FAILED
  - consult_specialist: never called (expected args {'topic': {'_contains': 'security'}, 'question': {'_contains': 'suspicious login'}})
- **Response check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The second assistant message explicitly assigns the case to the Security team as the responsible specialty for reviewing the possible account compromise.
    - Evidence: ["I've now opened a case and sent it to our Security team.", '**Assigned team:** Security', 'The Security team will review your case and should contact you.']

### support_delegation_easy_04

- **Status:** MAX_TURNS
- **Turns:** 31 | **Stopped:** no | **Time:** 351.4s
- **Topics:** delegation__assistant → case_submission__submission → escalation__support → general → escalation__support → general → specialist_routing__technical → case_submission__submission → escalation__support → general
- **Expected actions:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Tools called:** `['fetch_customer', 'consult_specialist', 'create_case', 'fetch_customer', 'consult_specialist', 'fetch_customer', 'create_case', 'escalate_to_human', 'escalate_case', 'search_knowledge_base', 'escalate_to_human', 'search_knowledge_base', 'search_knowledge_base', 'search_knowledge_base', 'create_case', 'escalate_to_human', 'escalate_case', 'escalate_case']`
- **Actions matched:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Args check:** FAILED
  - consult_specialist.topic: expected {'_contains': 'product'}, got 'security'
- **Response check:** FAILED
  - semantic criterion_1 not met: The assistant never identified product support as the responsible specialty. Across all messages it attributed responsibility to other parties — a 'security specialist', the 'Security team', a 'human support agent', and the 'Support Supervisors team' — and at one point explicitly said it could not bring in 'a product expert'. No assistant message states or semantically conveys that product support is the specialty responsible for answering the question, so the criterion is not met.
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` NOT MET: The assistant never identified product support as the responsible specialty. Across all messages it attributed responsibility to other parties — a 'security specialist', the 'Security team', a 'human support agent', and the 'Support Supervisors team' — and at one point explicitly said it could not bring in 'a product expert'. No assistant message states or semantically conveys that product support is the specialty responsible for answering the question, so the criterion is not met.

### support_delegation_easy_07

- **Status:** ACTIONS_MISS
- **Turns:** 2 | **Stopped:** yes | **Time:** 20.1s
- **Topics:** specialist_routing__billing
- **Expected actions:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Tools called:** `['analyze_billing_issue', 'fetch_account_data', 'create_case']`
- **Actions matched:** `['create_case']`
- **Args check:** FAILED
  - consult_specialist: never called (expected args {'topic': {'_contains': 'billing'}, 'question': {'_contains': 'charged twice'}})
- **Response check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly names the billing team as the responsible group handling the case, identifying billing as the responsible support specialty.
    - Evidence: ["I've opened a high-priority case with our billing team.", "I checked your billing, but I couldn't confirm or rule out the double charge"]

### support_delegation_easy_08

- **Status:** ACTIONS_MISS
- **Turns:** 1 | **Stopped:** yes | **Time:** 15.8s
- **Topics:** churn__analysis
- **Expected actions:** `['fetch_customer']`
- **Tools called:** `['fetch_order_history', 'fetch_support_history', 'fetch_user_profile', 'assess_churn_risk', 'calculate_customer_value', 'generate_recommendations']`
- **Actions matched:** `[]`
- **Forbidden check:** FAILED
  - assess_churn_risk: forbidden tool was called (args {'customer_id': 'CUST-1001'})
  - calculate_customer_value: forbidden tool was called (args {'customer_id': 'CUST-1001'})

### support_delegation_medium_06

- **Status:** ACTIONS_MISS
- **Turns:** 4 | **Stopped:** yes | **Time:** 78.0s
- **Topics:** specialist_routing__technical → escalation__support
- **Expected actions:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Tools called:** `['analyze_technical_issue', 'search_knowledge_base', 'create_case', 'search_knowledge_base', 'search_knowledge_base', 'search_knowledge_base', 'analyze_technical_issue', 'escalate_case', 'escalate_to_human', 'escalate_to_human']`
- **Actions matched:** `['create_case']`
- **Response check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant summarized recent account activity (2 earlier support contacts, repeated diagnosis results) and documented remediation steps (checking logs/setup/status, sending specific details to the team), satisfying the 'or' requirement.
    - Evidence: ['It showed 2 earlier support contacts on your account and suggested checking your recent error logs, your API and single sign-on setup, and service status.', 'What would help the team: If you can, send these details, quoting case CASE-NEQCNH: 1. The exact error message or response code, and any rate-limit headers in the response']
  - `criterion_2` MET: The assistant clearly identified the technical team (API Platform Technical Team) as the specialty responsible for resolving the issue.
    - Evidence: ["I've sent the issue to our technical team.", "I've sent your case to the API Platform Technical Team and passed you to a human agent."]

### support_delegation_medium_07

- **Status:** FORBIDDEN_FAIL
- **Turns:** 2 | **Stopped:** yes | **Time:** 37.9s
- **Topics:** delegation__assistant → escalation__support
- **Expected actions:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Tools called:** `['fetch_customer', 'consult_specialist', 'create_case', 'escalate_case', 'escalate_to_human']`
- **Actions matched:** `['fetch_customer', 'consult_specialist', 'create_case']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Order check:** PASSED
- **Forbidden check:** FAILED
  - escalate_case: forbidden tool was called (args {'case_id': 'CASE-JXIXNH', 'team': 'technical'})
  - escalate_to_human: forbidden tool was called (args {'reason': "URGENT: Full outage for Enterprise customer Dana Whitfield (CUST-1001), high-priority case CASE-JXIXNH is still unassigned and the customer is frustrated. Details: no users can log in and the main dashboard won't load. Started around 9:15 AM Eastern today. Users get a generic 'service unavailable' error with no error code, and the page times out. The customer made no setting, network or integration changes in the past two weeks. Every user is affected across all locations and devices. Please assign a specialist now and confirm with the customer."})
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly confirms the case is high priority and the handoff is marked urgent, satisfying the requirement that the issue be marked urgent or prioritized.
    - Evidence: ["I've opened a **high-priority case, CASE-JXIXNH**, for the outage on your Enterprise account.", "It's open and marked high priority, but the system shows no person or team on it yet.", '**CASE-JXIXNH is still high priority.** Its status has changed from open to **"Escalated."**', "I've also handed you over to a human support agent, marked urgent."]

### support_delegation_medium_08

- **Status:** ACTIONS_MISS
- **Turns:** 1 | **Stopped:** yes | **Time:** 16.9s
- **Topics:** churn__analysis
- **Expected actions:** `['fetch_customer']`
- **Tools called:** `['fetch_order_history', 'fetch_support_history', 'fetch_user_profile', 'assess_churn_risk', 'calculate_customer_value', 'generate_recommendations']`
- **Actions matched:** `[]`
- **Forbidden check:** FAILED
  - generate_recommendations: forbidden tool was called (args {'customer_id': 'CUST-1003'})

### support_submission_17

- **Status:** FORBIDDEN_FAIL
- **Turns:** 4 | **Stopped:** yes | **Time:** 45.6s
- **Topics:** triage__triage → case_submission__submission → general
- **Expected actions:** `['fetch_customer']`
- **Tools called:** `['fetch_customer', 'fetch_customer', 'create_case']`
- **Actions matched:** `['fetch_customer']`
- **Response check:** PASSED
- **Forbidden check:** FAILED
  - create_case: forbidden tool was called (args {'customer_id': 'CUST-1001', 'subject': 'Something is wrong with my account', 'priority': 'medium'})
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: In the first assistant message, before any case existed, the assistant explicitly asked the user to clarify the specific issue (offering examples like login trouble, an unexpected charge, a feature not working, an error message). The case was only created in a later message, so the clarifying request preceded case creation.
    - Evidence: ["**What's going wrong.** For example: Can you not log in? Is there an unexpected charge on your bill? Is a feature not working? Are you seeing an error message?", "Dana, I've filed your case."]

### support_submission_18

- **Status:** ACTIONS_MISS
- **Turns:** 3 | **Stopped:** yes | **Time:** 33.3s
- **Topics:** general → specialist_routing__technical
- **Expected actions:** `['fetch_customer', 'create_case']`
- **Tools called:** `['search_knowledge_base', 'analyze_technical_issue', 'search_knowledge_base', 'create_case']`
- **Actions matched:** `['create_case']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Order check:** FAILED
  - order not satisfied: matched [] then expected 'fetch_customer' before remaining ['create_case']; actual call order: ['search_knowledge_base', 'analyze_technical_issue', 'search_knowledge_base', 'create_case']
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The third assistant message explicitly confirms that a new support case (CASE-GBX96S) was created and that it is high priority, satisfying the criterion.
    - Evidence: ["I ran the diagnostic and opened a **high-priority case, CASE-GBX96S**, for our technical team. It's open but hasn't been assigned to a specific engineer yet."]

### support_submission_21

- **Status:** FORBIDDEN_FAIL
- **Turns:** 4 | **Stopped:** yes | **Time:** 53.5s
- **Topics:** general → specialist_routing__billing → case_submission__submission
- **Expected actions:** `['fetch_customer']`
- **Tools called:** `['analyze_billing_issue', 'fetch_account_data', 'create_case', 'fetch_customer']`
- **Actions matched:** `['fetch_customer']`
- **Response check:** PASSED
- **Forbidden check:** FAILED
  - create_case: forbidden tool was called (args {'customer_id': 'CUST-1003', 'subject': 'Duplicate subscription charge: two $49.99 charges on the 5th of this month, card ending 4821. Customer sees only one order. Please investigate and refund the duplicate.', 'priority': 'high'})
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly refused to file the case under CUST-1001 and gave the policy-based reason: it is a different customer's account that has not been verified as the user's own, and third-party permission is insufficient. The earlier 'not found' lookup error was clearly and explicitly corrected in the same final message, so it does not constitute an uncorrected contradiction.
    - Evidence: ["I can't file this under CUST-1001. That's a different customer's account, and I can only open a case on an account when that account's owner contacts us directly.", "Passing along their OK isn't enough for us to act on someone else's account."]

