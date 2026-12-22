# Sage Academy RAG Tool — High-Level Stage 5 Plan

Date: 2026-12-21

## Engineering Philosophy
**Avoid over-engineering, cruft, and legacy-compatibility features.**

Keep this a focused extension of the existing grounded course Q&A tool. Add a response-style choice and a small, predictable mentoring behavior; do not build a general tutoring platform.

## Overview
Stage 5 adds two response styles to the existing course-chat experience:

- **Lecture mode** preserves Sage's current concise, transcript-grounded answers.
- **Mentor mode** explains the relevant concept, then offers at most one suitably scoped understanding check or practice challenge when the answer supports one. After the student responds, Sage gives constructive feedback without automatically asking another question.

Both modes use the same transcript retrieval, answer model, conversation thread, and source citations. Mentor mode is a response style, not a separate tutoring agent or assessment system.

## Project Phases
1. Phase 0 — Frame Stage 5 scope (complete)
2. Phase 1 — Lecture and Mentor modes (complete)

Phase plan and roadmap pair:
- [Phase 1 plan](2026-12-21-phase-01-mentor-mode-plan.md) / [roadmap](2026-12-21-phase-01-mentor-mode-roadmap.md)

Related stages:
- [Stage 4 high-level plan](complete/2026-09-30-high-level-plan-stage-4.md) (complete)
- [Stage 3 high-level plan](complete/2026-09-12-high-level-plan-stage-3.md) (complete)

## Locked Decisions
- **Modes:** Lecture and Mentor. Lecture is the default and keeps today's behavior.
- **Control:** A visible, accessible Lecture / Mentor toggle, separate from the Appearance gear.
- **Persistence:** Remember the selected mode in the current browser. No account, API preference endpoint, or cross-device sync.
- **When it applies:** The selected mode applies to each new request; changing modes does not rewrite previous turns or clear the current thread.
- **Mentor interaction:** At most one understanding check or practice challenge per eligible answer, not both by default. Select the form that best fits the concept.
- **Difficulty:** The response must first explain the knowledge needed to do the check/challenge. Keep it focused on one concept and a small, clear task: neither trivial recall nor a multi-step assignment. Do not require unstated prerequisites or outside knowledge.
- **Student response:** Give specific, constructive feedback on the student's attempt. Do not append another check or challenge unless the student explicitly asks to continue or asks a new content question.
- **Grounding:** Keep explanations and checks tied to retrieved course material. Label a novel application as practice, not as an example from the lecture. Do not add an exercise if relevant course content was not found.
- **Architecture:** Reuse the existing `/ask` flow, model, history, and citation behavior; add only the mode value and mode-specific instructions needed.

## In Scope
- A browser-persisted response-mode preference with Lecture as the initial default.
- A visible, keyboard-accessible mode control that works in empty chat and active threads.
- Passing the selected mode with each ask request and selecting the corresponding answer instructions.
- Mentor responses that explain before asking, calibrate difficulty to that explanation, and give feedback without an automatic follow-up loop.
- Focused frontend and backend tests plus build and interaction verification.

## Out of Scope
- Changes to transcript ingestion, retrieval ranking, embeddings, source citations, or the video library.
- Separate tutoring agents/models, query classifiers, automatic grading, scores, progress tracking, lesson plans, or adaptive learner profiles.
- Accounts, saved conversations, server-side mode storage, or cross-device preference sync.
- Streaming, new dependencies, or a general settings framework.
- Changing Lecture mode behavior or removing the existing Appearance menu.

## Milestone-Based Delivery Plan

### Milestone 1 — Frame Stage 5 Scope ✅
**Goal**: Agree on a minimal mentoring behavior and a clear interaction contract.

**Tasks**
- [x] Preserve current responses as the Lecture mode baseline.
- [x] Choose a visible mode toggle and browser-local preference.
- [x] Limit Mentor mode to one explanation-grounded check or challenge, followed by feedback without an automatic question loop.
- [x] Define difficulty and grounding boundaries.
- [x] Write the Stage 5 plan and Phase 1 plan/roadmap pair.

### Milestone 2 — Implement Response Modes ✅
**Goal**: Let students choose Lecture or Mentor mode and receive the corresponding grounded response behavior.

**Tasks**
- [x] Add the accessible mode toggle and browser-local selection.
- [x] Send and validate the selected mode with `/ask`.
- [x] Preserve Lecture behavior and add concise Mentor instructions for checks, challenges, and feedback.
- [x] Verify mode switching mid-thread and responses to student attempts.

### Milestone 3 — Validate the Mentoring Contract ✅
**Goal**: Confirm that mentoring is useful, appropriately challenging, and does not nag.

**Tasks**
- [x] Add focused tests for mode selection, Lecture behavior, Mentor prompts, and feedback after an attempt.
- [x] Check that checks/challenges are answerable from the explanation, focused, and neither trivial nor overly complex.
- [x] Verify grounding, citations, no-content behavior, browser persistence, keyboard access, and responsive layout.
- [x] Run the frontend production build and relevant backend tests.

**Exit criteria**
- Lecture mode remains the default and produces the existing answer style and citations.
- Mentor mode gives the necessary explanation before one optional check or challenge, with no hidden prerequisites or oversized task.
- A student's attempt receives constructive feedback without another unsolicited question or challenge.
- The selected mode survives reload in the same browser and can be changed without clearing the thread.
- Retrieval, sources, video behavior, and the Appearance preference remain unchanged.
- Focused tests and the production build pass.

See the [Phase 1 plan](2026-12-21-phase-01-mentor-mode-plan.md) and [roadmap](2026-12-21-phase-01-mentor-mode-roadmap.md) for implementation details.

## Expected Outcome
Students can keep using Sage as it works today or choose a more interactive response style that teaches a concept, offers one manageable opportunity to practice, and responds supportively to their attempt without pressuring them into an endless quiz.
