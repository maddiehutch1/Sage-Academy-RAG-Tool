# Phase 1 Plan: Lecture and Mentor Modes

Date: 2026-12-21

See [the Phase 1 roadmap](2026-12-21-phase-01-mentor-mode-roadmap.md) for the implementation sequence and [the Stage 5 high-level plan](2026-12-21-high-level-plan-stage-5.md) for the stage boundary.

## Engineering Philosophy
**Avoid over-engineering, cruft, and legacy-compatibility features.**

Add only the response-mode preference and the mentoring behavior needed for a focused first release. Do not introduce a tutoring framework, learner profile, or separate agent.

## Context
Sage currently sends a question and recent conversation history to `/ask`. The backend retrieves transcript excerpts and generates one grounded answer; the frontend displays the answer and its source cards in the existing thread. Stage 5 adds a user-selected response style without changing that retrieval and citation flow.

## Goal
Allow a student to choose between the current Lecture response and a Mentor response that supports understanding and practice without turning the chat into an unsolicited quiz loop.

## User Experience Contract
- A visible Lecture / Mentor toggle is available in both the empty-chat and active-thread views, independently of the Appearance menu.
- Lecture is selected by default. The selected mode is remembered in the current browser.
- Changing modes affects future requests only. It does not rewrite prior answers, clear the thread, or change the current theme.
- Lecture mode retains the current grounded answer behavior.
- Mentor mode first explains the relevant concept using retrieved course material. When suitable, it adds at most one short understanding check **or** one practice challenge.
- The check/challenge assesses or applies what the answer just explained. It is not so easy that it only repeats a phrase, nor so difficult that it requires multi-step work or unstated knowledge. A student should be able to attempt it using the answer alone.
- A practice example may apply a lecture concept in a new, clearly labeled scenario; it must not be misrepresented as a scenario from the lecture.
- When the student responds to a check/challenge, Sage identifies what is correct and gives a specific correction or next-step explanation where useful. It does not add another question/challenge unless the student explicitly asks to continue or asks a new content question.
- If no relevant course content is retrieved, keep the existing no-content response and do not invent an explanation or exercise.
- Existing sources and citations remain attached to the answer as they are today.

## Scope

### In scope
- A small client-side Lecture / Mentor preference with browser-local persistence and Lecture as the initial default.
- An accessible two-option control in the existing app-level thread controls.
- A validated mode field on `/ask` and concise mode-specific answer instructions.
- Mentor guidance for answer-first explanation, one appropriately sized check or challenge, and constructive feedback on a student attempt.
- Focused tests and user-flow verification for the above behavior.

### Out of scope
- New retrieval behavior, embeddings, database schema, source-card behavior, or video-library changes.
- Automatic grading, scores, progress tracking, adaptive difficulty, learner profiles, or saved tutoring state.
- Accounts, server-side preference storage, and cross-device sync.
- More than one unsolicited check/challenge per answer, multiple-choice quiz flows, hints/attempt counters, or a new tutoring UI.
- Changes to the existing Appearance setting or visual redesign unrelated to the mode control.

## Design and Technical Decisions

| Decision | Choice | Rationale |
| --- | --- | --- |
| Initial mode | Lecture | Preserves the established Sage behavior for new users |
| Mode control | Visible Lecture / Mentor toggle | Easier to discover than another item inside the gear menu |
| Preference storage | Browser-local storage | Matches the requested lightweight, individual preference; no account/backend persistence |
| Mode lifetime | Browser preference; applies per new request | Students can switch styles without losing the current thread |
| API contract | Add a constrained `lecture` / `mentor` mode to `/ask`, defaulting to Lecture | Keeps mode explicit while preserving the current response as the default |
| Generation | Reuse current retrieval, model, conversation, and source pipeline with mode-specific instructions | Avoids duplicate answer pipelines and extra model calls |
| Mentor follow-up | One explanation-grounded check or challenge, then feedback without another unsolicited prompt | Supports practice while respecting the student's stopping point |
| Difficulty calibration | One concept, one focused prompt, answerable from the explanation, no hidden prerequisites | Keeps the task meaningful but manageable |
| No relevant context | Keep the current no-content answer and omit mentoring prompts | Prevents unsupported tutoring content |

## Likely Implementation Surface
- `frontend/app/page.tsx`: mode state, browser preference, and including the selected mode in `/ask` requests.
- `frontend/app/ChatThread.tsx`: visible accessible toggle and selected-state presentation in both chat states.
- `backend/main.py`: constrained request mode and passing the selected mode to generation.
- `backend/answer.py`: preserve the current Lecture instructions and add Mentor-specific guidance for one manageable check/challenge and feedback on attempts.
- Existing frontend/backend test locations: focused coverage for mode selection, request propagation, prompt behavior, and the no-repeat feedback contract.

Keep the implementation in the current frontend and backend. Do not add packages, endpoints, database state, or separate model calls unless implementation reveals a concrete blocker and the scope is revisited.

## Verification Criteria
- New browser state selects Lecture; choosing either mode persists across reload in that browser.
- The control has an accessible name/state, works by keyboard, and is available in empty chat and an active thread without overlapping the Appearance or New Thread controls.
- Each `/ask` request carries the selected mode; switching modes affects the next response while retaining the thread.
- Lecture mode remains grounded and does not acquire Mentor's extra check/challenge behavior.
- Mentor mode explains the skill needed before offering at most one check or challenge.
- Representative checks/challenges are answerable from the explanation, require no unstated prerequisite, and avoid both trivial restatement and excessive multi-step work.
- A student's attempt receives specific, supportive feedback without an unsolicited next question or challenge; explicit requests to continue are handled as follow-ups.
- Unsupported/no-context responses do not introduce a practice task, and citations remain unchanged.
- Appearance selection, existing thread interactions, and source/video behavior still work.
- Focused backend/frontend tests and the frontend production build succeed.

## Deliverables
- [x] Accessible Lecture / Mentor toggle with browser-local preference.
- [x] Mode-aware `/ask` behavior with Lecture as the unchanged default.
- [x] Focused coverage for explanation-grounded difficulty and feedback without an automatic loop.
- [x] Verified production build and end-to-end manual checks.

## Status
Implementation and verification are complete. See the matching roadmap and Stage 5 high-level plan for completed milestones.
