# ADR-0003: Product manager and designer are CEO-dispatched staff roles

Status: accepted
Date: 2026-10-31

## Context

FR-ASR-26 deleted the product-manager role and moved spec writing to the CEO,
because an agent between the owner's idea and the spec is one more lossy
re-encoding. No role owned design at all: canon told leads and the CEO to judge
screens against "the project's design language", but nothing created that
language or decided a screen's states before the build.

The owner asked for both roles. That reverses FR-ASR-26, so the placement has to
keep the problem it named from returning.

## Decision

We add `product-manager` and `designer` as staff roles that only the CEO
dispatches, each with authority over a draft and none over a gate. The spec
stays the single artifact: the product manager drafts it with the owner's words
verbatim, the designer fills its UX notes, and the CEO keeps the owner
conversation, the spec-ready gate and the verdict on screens.

## Consequences

- Open asks and new screens get specialist attention before the build, and
  builders still read one spec rather than a design handoff.
- Neither role can spawn agents, so the depth cap and the tech lead's crew are
  unchanged.
- `quick`, `spec-lite`, `hotfix` and `/lean-company` work does not use them, so
  small work pays nothing.
- Each dispatch costs a full read-in, and a wrong draft can still mislead the
  CEO. The verbatim copy of the owner's request is the check on that.
- The write limits on both roles are doctrine, not a hook. `guard_spec` exempts
  everything under `company/`, and no guard reads which role is writing. The CEO
  catches a violation in the ownership diff.
- `tests/hooks/test_pm_designer_roles.py` pins the placement.

## Scope

- `.claude/agents/product-manager.md`
- `.claude/agents/designer.md`
- `company/models.json`
- `COMPANY.md`
- `company/METHOD.md`

## Supersedes

none. It reverses FR-ASR-26 of `company/specs/spec-ai-sdlc-rework.md`, which is a
spec requirement and not an ADR.
