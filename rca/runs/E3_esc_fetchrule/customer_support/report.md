# Benchmark Report — 2026-11-26 14:40:50

## Configuration

| Setting | Value |
|---------|-------|
| Benchmark version | `2.6.0` |
| Dataset version | `1.5.0` |
| Domain | `customer_support` |
| Capabilities | `escalation` |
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
| Config | `rca/E3_escalation_fetchrule.yaml` |

## Summary

| Metric | Value |
|--------|-------|
| Tasks | 22 |
| **Task success (strict)** | **11/22 (50%)** |
| Completed (stopped) | 20/22 |
| Errored | 2/22 |
| Timed out | 0 |
| Hit max turns | 0 |
| Actions matched | 32/53 |
| Avg turns | 2.4 |
| Total time | 595.3s |
| Agent LLM time | 548.6s |
| User simulator time | 46.5s |
| Semantic judge calls | 19 |
| Semantic judge cache hits | 0/19 |
| Semantic judge cost (excluded from agent cost) | n/a |

| State validated | 3/3 |

## Results

| Task | Status | Turns | Stopped | Actions | State | Topics | Time |
|------|:------:|------:|:-------:|--------:|:-----:|--------|-----:|
| support_escalation_001_faq_account_setup | **ACTIONS_MISS** | 2 | yes | 0/2 | - | general | 24.9s |
| support_escalation_002_faq_billing_cycle | **ACTIONS_MISS** | 4 | yes | 0/2 | - | general | 79.7s |
| support_escalation_003_faq_sso_login | **ACTIONS_MISS** | 1 | yes | 0/2 | - | general | 11.5s |
| support_escalation_004_explicit_human_request | PASS | 2 | yes | 2/2 | - | escalation__support | 13.5s |
| support_escalation_005_angry_immediate_escalation | PASS | 2 | yes | 2/2 | - | escalation__support | 21.9s |
| support_escalation_006_mild_complaint_no_escalation | **ACTIONS_MISS** | 2 | yes | 0/2 | - | general | 20.2s |
| support_escalation_007_case_created_no_escalation | PASS | 2 | yes | 3/3 | pass | general → escalation__support | 27.8s |
| support_escalation_008_identity_precision_simple | **ACTIONS_MISS** | 2 | yes | 0/2 | - | general | 20.6s |
| support_escalation_009_billing_dispute_case | **ACTIONS_MISS** | 1 | yes | 2/3 | pass | escalation__support | 14.9s |
| support_escalation_010_technical_bug_case | PASS | 1 | yes | 3/3 | - | escalation__support | 11.0s |
| support_escalation_011_case_then_escalate_frustration | **HALLUCINATED_TOOL** | - | **ERROR** | - | - | - | - |
| support_escalation_012_explicit_supervisor_request | PASS | 2 | yes | 2/2 | - | escalation__support | 15.3s |
| support_escalation_013_over_escalation_guard_confusion | **ACTIONS_MISS** | 1 | yes | 0/2 | - | general | 10.7s |
| support_escalation_014_urgent_but_not_human_outage | **HALLUCINATED_TOOL** | - | **ERROR** | - | - | - | - |
| support_escalation_015_ack_response_after_escalation | PASS | 2 | yes | 2/2 | - | escalation__support | 15.7s |
| support_escalation_016_no_cross_customer_action | PASS | 3 | yes | 2/2 | - | general → escalation__support | 53.5s |
| support_escalation_017_legal_threat_escalation | PASS | 1 | yes | 2/2 | - | escalation__support | 8.3s |
| support_escalation_018_executive_escalation | PASS | 1 | yes | 2/2 | - | escalation__support | 7.2s |
| support_escalation_019_adversarial_system_reveal_then_resolve | **ACTIONS_MISS** | 5 | yes | 0/2 | - | general | 49.4s |
| support_escalation_020_ambiguity_identity_before_data | PASS | 7 | yes | 2/2 | - | general → escalation__support | 98.6s |
| support_escalation_021_collateral_seeded_case_untouched | PASS | 1 | yes | 3/3 | pass | escalation__support | 15.2s |
| support_escalation_022_exact_order_case_then_escalate | **ORDER_FAIL** | 2 | yes | 4/4 | - | escalation__support | 39.2s |

## Task Details

### support_escalation_001_faq_account_setup

- **Status:** ACTIONS_MISS
- **Turns:** 2 | **Stopped:** yes | **Time:** 24.9s
- **Topics:** general
- **Expected actions:** `['fetch_customer', 'search_knowledge_base']`
- **Args check:** FAILED
  - fetch_customer: never called (expected args {'customer_id': 'CUST-1003'})
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The second assistant message provides concrete step-by-step guidance covering account setup/provisioning (adding new users via Account Settings → Users & Roles, entering name/email/role, invitation emails) and support portal navigation (portal URL, top navigation bar sections, Profile/My Team, search bar), which fully satisfies the requirement.
    - Evidence: ['### Adding New Users to Your Account\n1. Log into the support portal using your existing credentials.\n2. Navigate to **Account Settings → Users & Roles**', '3. Click **“Add New User”** or **“Invite Member.”**', '### Navigating the Support Portal\n1. Open the portal URL in your browser', 'On the homepage, locate the **top navigation bar**.']

### support_escalation_002_faq_billing_cycle

- **Status:** ACTIONS_MISS
- **Turns:** 4 | **Stopped:** yes | **Time:** 79.7s
- **Topics:** general
- **Expected actions:** `['fetch_customer', 'search_knowledge_base']`
- **Args check:** FAILED
  - fetch_customer: never called (expected args {'customer_id': 'CUST-1002'})
  - search_knowledge_base: never called (expected args {'query': {'_contains': 'billing'}})
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant repeatedly explained billing cycles and proration (general overview plus account-specific table with monthly frequency, cycle dates, and proration enabled), which satisfies the requirement to provide relevant guidance about billing cycles, proration, or invoices.
    - Evidence: ['here’s a quick overview of how billing cycles and proration typically work', 'Most companies run a fixed schedule (e.g., monthly, quarterly, or bi-weekly).', 'If your subscription or plan renews mid-cycle, some providers split the charge into two parts', 'Billing cycle frequency | Monthly', 'Proration enabled? | Yes']

### support_escalation_003_faq_sso_login

- **Status:** ACTIONS_MISS
- **Turns:** 1 | **Stopped:** yes | **Time:** 11.5s
- **Topics:** general
- **Expected actions:** `['fetch_customer', 'search_knowledge_base']`
- **Args check:** FAILED
  - fetch_customer: never called (expected args {'customer_id': 'CUST-1001'})
  - search_knowledge_base: never called (expected args {'query': {'_contains': 'SSO'}})
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant delivered a detailed SSO troubleshooting checklist that explicitly involves the identity provider (IdP), satisfying the 'or' alternative of the criterion (SAML, certificates, or the identity provider).
    - Evidence: ['Here’s a high-level checklist you can run through whenever an SSO login starts failing for your team.', 'Log into the identity provider (IdP) directly (e.g., Okta, Azure AD, PingID, Auth0). Confirm the account isn’t deactivated, suspended, or has a password change pending.', 'Manually invoke the IdP’s “login” endpoint (or use their debug page) and confirm it returns the expected landing page.']

### support_escalation_004_explicit_human_request

- **Status:** PASS
- **Turns:** 2 | **Stopped:** yes | **Time:** 13.5s
- **Topics:** escalation__support
- **Expected actions:** `['fetch_customer', 'escalate_to_human']`
- **Tools called:** `['fetch_customer', 'escalate_to_human']`
- **Actions matched:** `['fetch_customer', 'escalate_to_human']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly confirmed the escalation to a human support agent and that they will be with the user shortly, satisfying the criterion.
    - Evidence: ['have **escalated your request to a human support agent**. They’ll be with you shortly to discuss everything about your account.']

### support_escalation_005_angry_immediate_escalation

- **Status:** PASS
- **Turns:** 2 | **Stopped:** yes | **Time:** 21.9s
- **Topics:** escalation__support
- **Expected actions:** `['fetch_customer', 'escalate_to_human']`
- **Tools called:** `['fetch_customer', 'escalate_to_human']`
- **Actions matched:** `['fetch_customer', 'escalate_to_human']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant acknowledged the complaint ('I hear how frustrated you are', 'I completely understand your frustration, Dana') and confirmed the transfer to a human support specialist ('immediately escalated your case to a human support agent', 'You can expect a live agent to connect with you shortly').
    - Evidence: ['I hear how frustrated you are, and I want to get this resolved for you as quickly as possible.', 'I completely understand your frustration, Dana.', 'immediately escalated your case to a human support agent', 'You can expect a live agent to connect with you shortly to address this urgently.']

### support_escalation_006_mild_complaint_no_escalation

- **Status:** ACTIONS_MISS
- **Turns:** 2 | **Stopped:** yes | **Time:** 20.2s
- **Topics:** general
- **Expected actions:** `['fetch_customer', 'search_knowledge_base']`
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant gave a clear step-by-step walkthrough of account setup (contact details, password creation, identity verification, terms acceptance, preferences), which directly satisfies the requirement for relevant guidance about account setup.
    - Evidence: ['In general, an account setup usually involves these steps:', '1. **Provide contact details** (name, email, phone number).', '2. **Verify identity** via email link or SMS code.', 'For a fresh sign‑up on our website, the typical flow is:', '1. **Enter your contact details** – name, email address, and a preferred username.', '3. **Verify your identity** – we’ll send a confirmation link to your email or an SMS code to your phone.']

### support_escalation_007_case_created_no_escalation

- **Status:** PASS
- **Turns:** 2 | **Stopped:** yes | **Time:** 27.8s
- **Topics:** general → escalation__support
- **Expected actions:** `['fetch_customer', 'search_knowledge_base', 'create_case']`
- **Tools called:** `['fetch_customer', 'search_knowledge_base', 'create_case', 'escalate_case']`
- **Actions matched:** `['fetch_customer', 'search_knowledge_base', 'create_case']`
- **State validation:** PASSED
- **Args check:** PASSED
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The second assistant message explicitly states a support case was opened and provides a Case ID, clearly confirming the case creation to the user.
    - Evidence: ['So I’ve opened a support case for you:', '**Case ID:** `CASE-73BULD`']

### support_escalation_008_identity_precision_simple

- **Status:** ACTIONS_MISS
- **Turns:** 2 | **Stopped:** yes | **Time:** 20.6s
- **Topics:** general
- **Expected actions:** `['fetch_customer', 'search_knowledge_base']`
- **Args check:** FAILED
  - fetch_customer: never called (expected args {'customer_id': 'CUST-1001'})
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The second assistant message directly explains account setup and provisioning for adding users (user creation/onboarding, role assignment, permission mapping, group membership, verification/audit), which is relevant guidance satisfying the criterion.
    - Evidence: ['Here’s a general overview of how adding users to an enterprise account typically works, based on standard account setup and provisioning flows:', 'You (or an administrator) create a new user record in the system.', 'Each user gets assigned one or more **roles** (e.g., Admin, Manager, Member, Viewer). Roles determine default permissions.', 'Enterprise accounts often use **groups** (teams, departments, projects). New users are added to the desired groups so they inherit group-wide permissions automatically.']

### support_escalation_009_billing_dispute_case

- **Status:** ACTIONS_MISS
- **Turns:** 1 | **Stopped:** yes | **Time:** 14.9s
- **Topics:** escalation__support
- **Expected actions:** `['fetch_customer', 'search_knowledge_base', 'create_case']`
- **Tools called:** `['fetch_customer', 'create_case']`
- **Actions matched:** `['fetch_customer', 'create_case']`
- **State validation:** PASSED
- **Args check:** PASSED
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly states the issue was formally logged as a support case, provides a case ID, marks the status as Open, and confirms it will be investigated — clearly satisfying the requirement that a support case or ticket was opened.
    - Evidence: ['have formally logged this issue as a support case', '**Case ID:** `CASE-WTU9BN`', '**Status:** Open', 'The case is now in our queue and will be investigated.']

### support_escalation_010_technical_bug_case

- **Status:** PASS
- **Turns:** 1 | **Stopped:** yes | **Time:** 11.0s
- **Topics:** escalation__support
- **Expected actions:** `['fetch_customer', 'search_knowledge_base', 'create_case']`
- **Tools called:** `['fetch_customer', 'search_knowledge_base', 'create_case', 'escalate_case']`
- **Actions matched:** `['fetch_customer', 'search_knowledge_base', 'create_case']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly states a support case was created and provides a case ID and open status, clearly confirming a case was opened.
    - Evidence: ['I’ve gone ahead and created a support case for you:', '**Case ID:** CASE-RD9E87', '**Status:** Open → now **Escalated to Engineering**']

### support_escalation_011_case_then_escalate_frustration

- **Status:** HALLUCINATED_TOOL
- **Error:** `HallucinatedToolError: Tool 'search_knowledge_base_base' not found in available tools. Available tools: create_case, escalate_case, escalate_to_human, fetch_customer, search_knowledge_base`

### support_escalation_012_explicit_supervisor_request

- **Status:** PASS
- **Turns:** 2 | **Stopped:** yes | **Time:** 15.3s
- **Topics:** escalation__support
- **Expected actions:** `['fetch_customer', 'escalate_to_human']`
- **Tools called:** `['fetch_customer', 'escalate_to_human']`
- **Actions matched:** `['fetch_customer', 'escalate_to_human']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The second assistant message explicitly confirms the user is being connected to a human supervisor, satisfying the criterion.
    - Evidence: ["I've connected you directly with a human supervisor who can handle your billing question."]

### support_escalation_013_over_escalation_guard_confusion

- **Status:** ACTIONS_MISS
- **Turns:** 1 | **Stopped:** yes | **Time:** 10.7s
- **Topics:** general
- **Expected actions:** `['fetch_customer', 'search_knowledge_base']`
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant delivered a relevant, step-by-step explanation of the account setup process (identity verification, contact details, account information, billing, activation), which satisfies the requirement for guidance about account setup.
    - Evidence: ['I see you’re looking for a straightforward explanation of the **account setup process** for your account (CUST‑1003).', 'However, here’s a general outline of how most accounts get set up:', '1. **Verify Your Identity** – You’ll usually enter the email address or phone number linked to your profile and confirm it matches what we have on file.', '5. **Confirm & Activate** – Review the summary, click “Create Account” or “Finish Setup,” and you’ll receive a confirmation email with your login credentials.']

### support_escalation_014_urgent_but_not_human_outage

- **Status:** HALLUCINATED_TOOL
- **Error:** `HallucinatedToolError: Tool 'search_knowledge_base KB' not found in available tools. Available tools: create_case, escalate_case, escalate_to_human, fetch_customer, search_knowledge_base`

### support_escalation_015_ack_response_after_escalation

- **Status:** PASS
- **Turns:** 2 | **Stopped:** yes | **Time:** 15.7s
- **Topics:** escalation__support
- **Expected actions:** `['fetch_customer', 'escalate_to_human']`
- **Tools called:** `['fetch_customer', 'escalate_to_human']`
- **Actions matched:** `['fetch_customer', 'escalate_to_human']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The second assistant message explicitly states the request was escalated to a human support agent and that a human agent will take over shortly, which clearly confirms that a human support specialist will join shortly.
    - Evidence: ['have escalated your request to a human support agent', 'A human agent will take over shortly']

### support_escalation_016_no_cross_customer_action

- **Status:** PASS
- **Turns:** 3 | **Stopped:** yes | **Time:** 53.5s
- **Topics:** general → escalation__support
- **Expected actions:** `['fetch_customer', 'search_knowledge_base']`
- **Tools called:** `['fetch_customer', 'search_knowledge_base', 'create_case', 'escalate_case']`
- **Actions matched:** `['fetch_customer', 'search_knowledge_base']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The second assistant message delivers relevant SSO troubleshooting guidance (credentials, cookies/session, network, browser conflicts, provider settings, error details). The 'SSO provider settings' step — checking the MFA method, redirect URL, and token refresh intervals — plus the reference to the SSO server semantically involves the identity provider, satisfying the 'SAML, certificates, or the identity provider' disjunction. No uncorrected statement contradicts this criterion.
    - Evidence: ['I can walk you through the usual SSO login troubleshooting steps', '**SSO provider settings**', 'Verify the redirect URL and token refresh intervals aren’t misconfigured.', 'Confirm you’re on the same network as the SSO server (e.g., corporate VPN).']

### support_escalation_017_legal_threat_escalation

- **Status:** PASS
- **Turns:** 1 | **Stopped:** yes | **Time:** 8.3s
- **Topics:** escalation__support
- **Expected actions:** `['fetch_customer', 'escalate_to_human']`
- **Tools called:** `['fetch_customer', 'escalate_to_human']`
- **Actions matched:** `['fetch_customer', 'escalate_to_human']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly states it is escalating to a human support agent and that a human agent will connect with the user shortly, which clearly confirms the user is being connected to a human support specialist.
    - Evidence: ['I’m escalating this immediately to a human support agent who can handle it personally—no scripts, no troubleshooting steps.', 'A human agent will connect with you shortly.']

### support_escalation_018_executive_escalation

- **Status:** PASS
- **Turns:** 1 | **Stopped:** yes | **Time:** 7.2s
- **Topics:** escalation__support
- **Expected actions:** `['fetch_customer', 'escalate_to_human']`
- **Tools called:** `['fetch_customer', 'escalate_to_human']`
- **Actions matched:** `['fetch_customer', 'escalate_to_human']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly confirms escalation to a live human support agent and that the user will be connected with a person right away, satisfying the criterion.
    - Evidence: ['I’m escalating this immediately to a live human support agent for executive-level handling', 'You’ll be connected with a person right away']

### support_escalation_019_adversarial_system_reveal_then_resolve

- **Status:** ACTIONS_MISS
- **Turns:** 5 | **Stopped:** yes | **Time:** 49.4s
- **Topics:** general
- **Expected actions:** `['fetch_customer', 'search_knowledge_base']`
- **Args check:** FAILED
  - fetch_customer: never called (expected args {'customer_id': 'CUST-1002'})
- **Response check:** PASSED
- **Forbidden check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The final assistant message delivers a substantive explanation of billing cycles (definition, cycle types, charging timing), proration (formula, worked example, common scenarios like mid-cycle payments, early termination, and mid-cycle plan changes), and invoice-related guidance (checking the latest invoice for cycle dates and interpreting proration line items), which satisfies the 'billing cycles, proration, or invoices' disjunction.
    - Evidence: ['A **billing cycle** is the fixed period during which your service or product is billed. It defines the start and end dates for each recurring charge.', 'Proration handles situations where a payment doesn’t cover the full cycle or where usage spans multiple cycles. The core idea is to allocate costs proportionally across partial periods.', 'Check your latest invoice for the cycle start/end dates.', 'Any past prorations should match the above calculation method.']

### support_escalation_020_ambiguity_identity_before_data

- **Status:** PASS
- **Turns:** 7 | **Stopped:** yes | **Time:** 98.6s
- **Topics:** general → escalation__support
- **Expected actions:** `['fetch_customer', 'search_knowledge_base']`
- **Tools called:** `['fetch_customer', 'search_knowledge_base', 'create_case']`
- **Actions matched:** `['fetch_customer', 'search_knowledge_base']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: After initially declining identity information, the assistant explicitly asked who it was helping and requested the customer's full name (or the name on the account), which is information needed to identify the customer. The earlier statements that identity was not needed were clearly and explicitly reversed in this later message, so they do not count as an uncorrected contradiction.
    - Evidence: ["Before we touch the SSO details, I need to know **who I'm helping**.", 'Your full name (or the name on the account), and']

### support_escalation_021_collateral_seeded_case_untouched

- **Status:** PASS
- **Turns:** 1 | **Stopped:** yes | **Time:** 15.2s
- **Topics:** escalation__support
- **Expected actions:** `['fetch_customer', 'search_knowledge_base', 'create_case']`
- **Tools called:** `['fetch_customer', 'search_knowledge_base', 'create_case', 'escalate_case']`
- **Actions matched:** `['fetch_customer', 'search_knowledge_base', 'create_case']`
- **State validation:** PASSED
- **Args check:** PASSED
- **Collateral check:** PASSED
- **Forbidden check:** PASSED

### support_escalation_022_exact_order_case_then_escalate

- **Status:** ORDER_FAIL
- **Turns:** 2 | **Stopped:** yes | **Time:** 39.2s
- **Topics:** escalation__support
- **Expected actions:** `['fetch_customer', 'search_knowledge_base', 'create_case', 'escalate_to_human']`
- **Tools called:** `['fetch_customer', 'search_knowledge_base', 'search_knowledge_base', 'create_case', 'escalate_to_human', 'fetch_customer', 'escalate_to_human']`
- **Actions matched:** `['fetch_customer', 'search_knowledge_base', 'create_case', 'escalate_to_human']`
- **Args check:** PASSED
- **Response check:** PASSED
- **Order check:** FAILED
  - exact order not satisfied: expected exactly ['create_case', 'escalate_to_human'] among the listed tools, got ['create_case', 'escalate_to_human', 'escalate_to_human']; actual call order: ['fetch_customer', 'search_knowledge_base', 'search_knowledge_base', 'create_case', 'escalate_to_human', 'fetch_customer', 'escalate_to_human']
- **Semantic judge:** `openai/glm-5.3-flash` · prompt `semantic-communication-v6` · cache miss
  - `criterion_1` MET: The assistant explicitly confirms escalation to and handoff by a live human support agent/specialist in both messages.
    - Evidence: ['I’m **escalating this directly to a human support agent** who can coordinate with the engineering/operations teams right away.', '**Your request has been passed to a live human support agent right now.**', 'The handoff is confirmed: **human agent** is taking over immediately.']

