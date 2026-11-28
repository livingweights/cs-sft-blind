# Security Policy

## Reporting a Vulnerability

Please do **not** open a public GitHub issue for security vulnerabilities or suspected credential leaks.

Report vulnerabilities privately through GitHub's **Private Vulnerability Reporting** (Security -> Advisories -> *Report a vulnerability* on this repository).

## Credential Hygiene

- Never commit `.env` files, API keys, SSH keys, or credential files (`*.pem`, `*.key`, `credentials.env`, `*.secret`).
- Runtime credentials must be supplied exclusively through environment variables (see [`.env.example`](.env.example)).
- Benchmark manifests and trace recorders redact API keys (`<set>` / `[REDACTED]`) and omit `Authorization` headers and URL query parameters.
- Secret scanning (`gitleaks`, configured via [`.gitleaks.toml`](.gitleaks.toml)) and GitHub Secret Scanning / Push Protection are used to guard commits.

## Supply-Chain Pinning

- Model loading (`trust_remote_code=True` in [`step0/`](step0/), [`sft/train.py`](sft/train.py), and [`benchmark-lab/scripts/`](benchmark-lab/scripts/)) pins the exact Hugging Face model revision (`LiquidAI/LFM3-1.7B` @ `1da06bec6a819da10b54c67e5c90972b46d81871`). Do not remove `--revision` / `revision=REVISION` pins when modifying training or evaluation scripts.
- External harness clones (`salesforce-misc/crm-agent-bench`) and evaluator packages (`bfcl-eval`) are pinned to audited commit SHAs / lockfile versions.

## Synthetic Data Boundary

- All 14 company packs in [`data/companies/`](data/companies/) and generated scenarios in [`data/scenarios/`](data/scenarios/) are 100% fictional and synthetic.
- Never commit real customer PII, production CRM exports, or unredacted private holdout tasks to this repository.
