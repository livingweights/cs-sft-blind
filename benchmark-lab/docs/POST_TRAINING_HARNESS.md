# Reusable post-training harness plan

**Status**: design, 2026-11-22. The lab has existing benchmark runners and measured baselines. The post-training harness described here has no implementation or trained checkpoint from this study.

## 1. Define what the experiment should establish

Can an open-weight model learn a domain's behavior through post-training, and how does it compare with the same model given the strongest practical task guidance at inference? Pick one behavior and one unit of evaluation, such as a complete support workflow or an evidence-based recommendation. Specify the intended gain, the quality that must be preserved, and any cost or latency trade-off worth accepting.

Use the lab's [improvement plan](IMPROVEMENT_PLAN.md) to select the target failure and the [experiment template](../experiments/TEMPLATE.md) to record the run. Public benchmarks help measure transfer and retention. The primary test should reflect the actual task and use independently sourced examples.

## 2. Compare prompts and weights on the same task

| Arm | Input and model | Question |
| --- | --- | --- |
| R | Current production or frontier reference with its tuned prompt | What does replacing the current workflow cost in quality, latency, and money? |
| T0 | Frozen open-weight base with a minimal task template | What does the base already do? |
| T1 | Same frozen base with a curated rubric, playbook, or eligible examples | What can prompt guidance buy? |
| W1 | Same base plus LoRA supervised fine-tuning (SFT), minimal template | How much of that behavior can approved examples teach directly? |
| W1 + prompt | W1 with the same prompt assets as T1 | Do weights and context add value together? |
| W2 | Same base trained on evidence-checked rationales | Does explicit supervision on the reasons improve decisions? |
| W3 | Student samples scored by a teacher with privileged training-only context | Does on-policy distillation improve a failure seen with SFT? |
| W4 | Trained starting checkpoint with reinforcement learning and a validated reward | Does optimizing an externally checkable outcome add value? |

Start with T0, T1, and W1. Use R if the operational comparison matters. Run later arms when development results motivate them. Keep task evidence, evaluator, model revision, inference precision, and sampling settings fixed wherever the comparison permits. Record prompt length and any settings that necessarily differ. T1 versus W1 compares two practical ways to supply guidance. T0 versus W1 and T1 versus W1 + prompt isolate the contribution of weights under each prompt condition. If the claim attributes gains to a special data recipe, use a matched example- or token-budget control.

SFT uses eligible inputs paired with approved completions, typically masking input tokens from the loss. Rationale supervision needs an evidence check before training. A rationale that predicts the supplied answer can still be a plausible explanation written after the fact. On-policy distillation needs fresh samples from the student being trained, aligned to the teacher's scoring context and student tokenization. Historical drafts from another model can provide demonstrations, edits, or hints. Record the actual loss, scoring approximation, teacher checkpoint, and sampling policy for the chosen recipe. Prompt distillation is worth testing when guidance consumes meaningful prompt budget or latency. Reinforcement learning needs a reward that measures the desired behavior, with checks for shortcuts and overfitting.

## 3. Data and evaluation contract

- Define what information exists at inference time. Keep accepted outcomes, labels, teacher hints, and later evidence in separate fields. Track provenance and approval for each artifact and service, including judges, trainers, checkpoints, and logs. Use synthetic fixtures to validate the pipeline.
- Register source IDs, timestamps, groups, revisions, and hashes. Split chronologically when deployment will face future cases. Keep the same entity, workflow template, schema family, and close duplicates together where relevant. Deduplicate across training data, prompt examples, retrieval corpora, auxiliary tasks, and teacher or judge inputs. Treat public BFCL, τ³, and CRM-Agent-Bench tasks, answers, contracts, and close paraphrases as evaluation material.
- Prefer source evidence captured before the judgment. If inputs must be reconstructed from an approved final record, inspect the selected spans for explicit or implied labels, document hindsight bias, and probe against independently assembled inputs when available. Strong baseline performance calls for inspection of the evidence and possible leakage. It can also reflect legitimate predictive features.
- Develop on the dev split, select the candidate there, and open the final holdout after locking the prompt, adapter, evaluator, and success margins. If using cross-validation for development, keep the locked holdout out of those folds. Fit input builders, prompt examples, and judge calibration separately within each development fold where applicable.

Evaluate correctness or decision agreement, evidence faithfulness, and domain-specific reasoning separately. Outcomes can supply a distinct metric where the target is defined and labels are reliable. For example, assess a funding-decision forecast with Brier score only if the model emits a probability for that event. Record human-reviewed reasons, argument prioritization, critical omissions, and unsupported facts. For tool workflows, keep task completion, policy violations, and simulator or endpoint failures distinct. Pin public evaluators and preserve their scoring.

Use deterministic checks where possible. Calibrate any judge against blind human judgments and lock its rubric before the final holdout. Randomize output order, give fact reviewers the source evidence, and record ties. Report paired differences and uncertainty by independent team or workflow group. Use predefined quality margins and critical-failure rules. Report small or inconclusive comparisons as such. Log prompt and completion tokens, latency, and total cost. Re-run independent retention probes and test deployment settings before drawing conclusions about release.

## 4. Build the smallest offline path first

| Component | Responsibility |
| --- | --- |
| Task specification | Input/output schema, inference-time evidence, metrics, hard failures, and acceptance margins |
| Input builder and splitter | Reproducible evidence assembly, allowed fields, provenance, grouping, and stable splits |
| Prompt and arm configuration | Versioned template, playbook, base digest, adapter revision, and decoding settings |
| Trainer adapters | LoRA SFT first. Add a distillation or RL backend when a study needs it |
| Evaluator and gate | Per-case predictions and errors, locked scoring, paired comparisons, and promotion decision |
| Run registry | Immutable run directory, manifest, data hashes, metrics, artifact references, and restore instructions |

Use the existing benchmark runners for their pinned evaluations. Add an offline runner that can render a common task schema, generate outputs, grade them, and write a manifest. Save the model digest and tokenizer/template revision, precision, limits, package versions, split and asset hashes, trainer settings and seed, raw predictions and failures, scores and exclusions. Controlled storage holds sensitive artifacts. Use references and hashes in shareable reports.

Prove a small synthetic fixture end to end. Then run the prompted arms on dev, train one SFT adapter, and compare it on the same examples. Before any promotion, bundle the base, prompt, adapter, evaluator revision, and deployment config. Test restoring the previous bundle and shadow the candidate where workflow effects matter.

Add rollout capture only when live feedback or a multi-step environment requires it. An integration spike should verify one synthetic rollout carries prompt/generated token IDs, the completion mask, chosen-token logprobs if the loss requires them, model revision, and reward through to the trainer. Agent Lightning can be evaluated for its own training rollout lifecycle. AC2 BYOH has distinct submit, status, and collection endpoints, so compatibility would require its own adapter and contract test. Batch datasets need neither integration. [Agent Lightning gateway](https://microsoft.github.io/agent-lightning/1.0.0/5-api-gateway-configuration/) · [AC2 BYOH smoke example](https://github.com/Applied-Compute/ac2-cookbook/tree/3ef39c5/byoh-smoke-example)

## 5. Copy this into the next experiment record

```yaml
study:
  claim:
  target_behavior:
  independent_group:
  deployment_reference:
data:
  evidence_available_at_inference:
  approved_sources_and_artifact_locations:
  split_manifest:
  overlap_checks:
  frozen_holdout:
arms:
  base_digest:
  prompt_and_template_revision:
  first_comparisons: [T0, T1, W1]
  training_budget_and_control:
evaluation:
  primary_metric_and_minimum_gain:
  quality_margins:
  critical_failures:
  retention_probes:
  judge_calibration:
  latency_and_cost_budget:
run:
  synthetic_fixture:
  output_artifact_manifest:
  dev_selection_rule:
  holdout_opened_at:
  result_and_decision:
```
