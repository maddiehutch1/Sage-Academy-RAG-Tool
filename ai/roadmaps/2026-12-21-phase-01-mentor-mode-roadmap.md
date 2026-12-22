# Phase 1 Roadmap: Lecture and Mentor Modes

Date: 2026-12-21

See [the Phase 1 plan](2026-12-21-phase-01-mentor-mode-plan.md) for the product contract, scope, technical decisions, and verification criteria. This roadmap implements the [Stage 5 high-level plan](2026-12-21-high-level-plan-stage-5.md).

## Engineering Philosophy
**Avoid over-engineering, cruft, and legacy-compatibility features.**

Follow the current app patterns. Keep the mode preference client-side and the mentoring behavior in the existing answer-generation path.

## Milestone 1 — Agree on the Stage 5 Contract ✅
**Goal**: Fix a minimal, student-respecting definition of Mentor mode before implementation.

**Tasks**
- [x] Keep Lecture mode as the existing response behavior and initial default.
- [x] Choose a visible two-mode toggle, separate from Appearance settings.
- [x] Persist the choice in the current browser and apply it to future asks.
- [x] Limit each suitable Mentor answer to one explanation-grounded check or challenge.
- [x] Require a manageable task answerable from the explanation, followed by feedback without an automatic quiz loop.
- [x] Define the Stage 5 high-level plan, Phase 1 plan, and roadmap.

## Milestone 2 — Add Mode Selection
**Goal**: Let students select and retain their preferred answer style.

**Tasks**
- [ ] Add browser-local mode state with Lecture as the initial value.
- [ ] Add the visible Lecture / Mentor toggle to the existing app-level controls.
- [ ] Expose selected state and keyboard interaction accessibly.
- [ ] Send the current selection on every `/ask` request and preserve it when switching modes mid-thread.

**Exit criteria**
- Lecture is selected when no saved preference exists.
- A saved preference is restored after reload in the same browser.
- The mode control is available in both empty and active chat and does not interfere with existing controls.

## Milestone 3 — Implement Grounded Mentor Responses
**Goal**: Add concise practice and useful feedback without changing Lecture behavior.

**Tasks**
- [ ] Add a constrained `lecture` / `mentor` value to the ask request and pass it to answer generation.
- [ ] Keep the current Lecture instructions and citations intact.
- [ ] In Mentor mode, explain the concept before adding at most one relevant check or practice challenge.
- [ ] Require a focused task based on the explanation itself; avoid trivial restatement, multiple steps, external prerequisites, and unsupported claims.
- [ ] Use recent conversation history to recognize a student's response to the previous check/challenge and provide specific feedback without another unsolicited prompt.
- [ ] Omit checks/challenges when retrieval yields no relevant course content.

**Exit criteria**
- Lecture requests retain current answer behavior.
- Mentor requests use the same retrieved excerpts, model path, thread, and source metadata.
- A student's attempt receives actionable feedback with no follow-up prompt unless they ask to continue or ask another content question.

## Milestone 4 — Test and Verify
**Goal**: Confirm the interaction is clear, appropriately challenging, and regression-safe.

**Tasks**
- [ ] Add focused tests for the default and each mode, request propagation, and student-attempt feedback.
- [ ] Review representative factual and coding/concept questions for difficulty: answerable from the response, not trivial, not overly complex.
- [ ] Verify empty chat, active thread, mode switching, preference reload, keyboard access, and narrow layouts.
- [ ] Verify existing citations, no-context behavior, Appearance settings, and video/library interactions.
- [ ] Run relevant tests and `npm run build`.

**Exit criteria**
- All Phase 1 verification criteria in the [plan](2026-12-21-phase-01-mentor-mode-plan.md) pass.
- Existing Lecture behavior and unrelated user workflows are preserved.
- Focused tests and production build pass.

## Status
Planning is complete and approved; implementation has not started. When implementation is completed, check off verified tasks, move the plan and roadmap to `ai/roadmaps/complete/`, and update `aiDocs/changelog.md`.
