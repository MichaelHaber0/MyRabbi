# CLAUDE.md - instructions for AI engineers working on MyRabbi

Read CONSTITUTION.md, PROJECT_STATE.md and BLOCKERS.md first. Roles: Michael Haber = founder;
ChatGPT = chief architect (approves milestones); Claude = lead software engineer.

## Non-negotiables
* **Accuracy over everything.** When unsure, abstain. Never "improve" an answer rate by loosening a check.
* **$0 budget.** Free inference only. No paid calls, purchases, card-requiring signups, or activating
  potentially billable services without explicit founder approval.
* **WhatsApp is the only production channel.**
* **Never fabricate religious sources, research findings, test results or integrations.** Mark anything
  unverified as UNVERIFIED. Distinguish IMPLEMENTED / TESTED / PROPOSED / BLOCKED in all reports.
* **No unlicensed text ingestion.** Per-edition license must pass `LicensePolicy`. Unknown = forbidden.
* **No speculative rulings or rankings of authorities.** Policy data needs evidence + rabbinic review.
* **Enforcement lives outside the model.** A model never verifies itself, approves output, or edits rules.
* **Privacy:** no PII/message text in logs, no cross-user access, no user data in commits or external requests.
* **Fail closed.** Errors in checks mean "do not send".

## Workflow
* `uv sync --frozen`; run `make check` before every commit (ruff, mypy --strict, secret scan, pytest with warnings-as-errors).
* Write the failing test first for any gate/validation logic. Tests use synthetic fixtures only.
* Changing the constitution: edit JSON -> `uv run python scripts/pin_constitution.py` ->
  `uv run python scripts/render_constitution.py` -> record in DECISIONS.md. Never hand-edit CONSTITUTION.md.
* Record every architectural decision in DECISIONS.md, unresolved items in BLOCKERS.md, milestones in PROJECT_STATE.md.
* Branch: develop on the assigned feature branch; open PRs as drafts; do not push elsewhere.

## Layout
`src/myrabbi/<module>/` (see ARCHITECTURE.md), `tests/`, `scripts/`, `docs/research/`, `data/poc/`.
