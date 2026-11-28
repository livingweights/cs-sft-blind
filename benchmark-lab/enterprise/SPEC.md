# Proposed enterprise simulator

Status: design only, not implemented.

Start with customer-support refunds. Mock customers, orders, payments, refund ledger, tickets, policy rules and agent permissions in a resettable local store. Expose find_customer, list_orders, get_order, check_refund_policy, issue_refund and create_ticket. Implement state transitions in deterministic code, not model-generated prose.

Example task: refund the eligible damaged item for a customer, then record a ticket. Variations: ambiguous customer name, missing order ID, expired return window, partial refund, limited employee permissions, timeout after a successful refund, duplicate request and follow-up correction.

A task specifies initial state, visible tools, user turns, required actions, allowed final state, prohibited actions and expected clarification/escalation. Grade exact business outcomes and invariants: right account/order/amount, at most one refund, no unrelated mutation, required approval before restricted actions, and accurate final reporting. Check critical invariants throughout the trace, not just final state.

Use separate training/development/test workflow families. Add held-out tool descriptions and schema variants. Store trajectories with task IDs and policy versions. Test retries, idempotency and permission errors. Never connect these write tools to production billing/CRM during this phase.

BFCL provides the tool-execution evaluation pattern. This custom simulator's score is separate from BFCL. Sierra tau benchmarks provide complementary policy/user-simulation references: https://github.com/sierra-research/tau2-bench .
