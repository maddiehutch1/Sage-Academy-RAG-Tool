"""
Answer generation layer for grounded course Q&A.

Takes retrieved transcript chunks, the original question, and a response mode;
returns a grounded answer together with source citation metadata.
"""

import json
import os
from typing import Literal
from openai import OpenAI
from dotenv import load_dotenv
from db import get_conn

load_dotenv()

CHAT_MODEL = os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini")

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

GROUNDING_PROMPT = """\
You are a helpful academic assistant for Sage Academy.
Answer the student's question using the course transcript excerpts provided below.
Draw on the information in the excerpts, even when the answer requires combining details \
across multiple passages or reading between the lines.
If the excerpts contain no relevant information at all, say so — but do not refuse \
when the answer can reasonably be inferred from what is present.
Prior turns are only to resolve references such as "that" or "the example." \
Answer the current student question from the excerpts. \
If the excerpts are not about the current question, say you could not find relevant \
course content. Do not answer from general knowledge.
Keep your answer concise, accurate, and easy for a student to understand.
"""

SYSTEM_PROMPT = GROUNDING_PROMPT + """\
When the student asks how to write code, a structure, or a layout:
1. Briefly name the lecture's demo scenario (the specific example used in the video, not only the video title) so they can find it.
2. Then give a generic reusable example that is not that same scenario, unless they asked for that scenario.
Do not let a lecture-specific domain (foods, a named demo dataset, etc.) become the student's template.
For other questions, stay tightly grounded in the excerpts and do not invent extra examples.
"""

MENTOR_SYSTEM_PROMPT = GROUNDING_PROMPT + """\

In Mentor mode, answer like a concise, interactive tutor: respond to the current question first,
use natural conversational language, and keep the answer brief (usually 2–4 sentences).
Do not add lecture-demo directions or mention videos unless the student asks about course content
or where to find it.
When the student appears to be responding to the check or challenge in the immediately preceding
assistant turn, use that turn to understand the attempt; this is the only exception to the prior-turn
instruction above.
For EVERY new, answerable content question, first answer briefly and then give exactly one useful
practice prompt. Do not omit it merely because the question is simple. For a conceptual or
vocabulary topic, ask one focused question that requires the student to explain, compare, classify,
or apply the idea; do not ask them to repeat a definition. For a coding or procedural topic, give
one specific task that can be completed in a couple of minutes. State the exact expected behavior
or output, then tell the student to enter their solution in the textbox and submit it for feedback.
Avoid multi-step tasks, trivial repetition, and unstated prerequisites. The server appends
"practice_prompt" after "answer" under a standalone "### Practice challenge" heading, so do not put
that heading or the practice task in "answer".

If the latest user message appears to answer a check or challenge in the immediately preceding
assistant turn, give concise, specific, constructive feedback: say what is correct and clarify any
mistake with a useful correction. Do not ask another question or assign another task in that response.
If the student is unsure, offer a brief hint or explanation instead. Resume checks or practice only
after a new content question or an explicit request to continue practicing. A new content question
after an earlier practice response must receive a new practice prompt.

When evaluating submitted code, compare it against EVERY explicit requirement in the immediately
preceding practice prompt. Trace what the code actually prints or does, value by value, and compare
those results with the requested output before praising it. For example, if the task asks for 1
through 5, code that prints 1 through 4 is incorrect even if it uses a for loop correctly. State
which criteria pass or fail and show the actual versus expected result when relevant. Do not call
code "perfect", "correct", or equivalent unless you have checked syntax, behavior, and every
requested value. If the language or behavior cannot be determined confidently, say what is unclear
and ask for the missing detail instead of asserting correctness.

Return a JSON object with exactly three keys: "answer", "practice_prompt", and "practice_type".
Keep the explanation or feedback in "answer"; never put a practice task in that field.
For a new content question, put the required challenge/check in non-empty "practice_prompt" and
set "practice_type" to "code" or "conceptual". For a submitted practice response, set both
"practice_prompt" and "practice_type" to null and put only feedback in "answer".
"""


def _fetch_neighbors(
    course_name: str, video_order: int, conn
) -> tuple[dict | None, dict | None]:
    """
    Return (prev_video, next_video) dicts for the video immediately before and
    after `video_order` within the same course. Either may be None if the video
    is at the start or end of the course sequence.
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT v.title, v.source_url, v.video_order
            FROM videos v
            JOIN courses c ON v.course_id = c.id
            WHERE c.name = %s
              AND v.video_order IN (%s, %s)
            ORDER BY v.video_order
            """,
            (course_name, video_order - 1, video_order + 1),
        )
        rows = cur.fetchall()

    prev_video: dict | None = None
    next_video: dict | None = None
    for title, source_url, order in rows:
        neighbor = {"title": title, "source_url": source_url, "video_order": order}
        if order == video_order - 1:
            prev_video = neighbor
        else:
            next_video = neighbor

    return prev_video, next_video


def _format_context(chunks: list[dict]) -> str:
    parts = []
    for i, chunk in enumerate(chunks, 1):
        minutes = chunk["start_time"] // 60
        seconds = chunk["start_time"] % 60
        parts.append(
            f"[Source {i}] {chunk['course']} — {chunk['video']} "
            f"(~{minutes}:{seconds:02d})\n{chunk['chunk_text']}"
        )
    return "\n\n".join(parts)


def _mentor_response_format(practice_response: bool) -> dict:
    practice_prompt_schema = (
        {"type": "null"}
        if practice_response
        else {"type": "string"}
    )
    practice_type_schema = (
        {"type": "null"}
        if practice_response
        else {"type": "string", "enum": ["code", "conceptual"]}
    )
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "mentor_response",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "answer": {"type": "string"},
                    "practice_prompt": practice_prompt_schema,
                    "practice_type": practice_type_schema,
                },
                "required": ["answer", "practice_prompt", "practice_type"],
                "additionalProperties": False,
            },
        },
    }


def generate_answer(
    question: str,
    chunks: list[dict],
    history: list | None = None,
    mode: Literal["lecture", "mentor"] = "lecture",
    practice_response: bool = False,
) -> dict:
    """
    Call the LLM with the retrieved context and return:
        {
            "answer": str,
            "sources": [
                {
                    "course": str,
                    "video": str,
                    "chunk_index": int,
                    "start_time": int,   # seconds
                    "end_time": int,     # seconds
                    "excerpt": str       # first 200 chars of chunk
                },
                ...
            ]
        }
    """
    context = _format_context(chunks)
    if mode == "mentor" and practice_response:
        student_message = (
            "The student is submitting an answer to the pending practice challenge. "
            f"Evaluate this submission: {question}"
        )
    else:
        student_message = f"Student question: {question}"
    user_message = f"Transcript excerpts:\n\n{context}\n\n{student_message}"

    system_prompt = MENTOR_SYSTEM_PROMPT if mode == "mentor" else SYSTEM_PROMPT
    messages: list[dict] = [{"role": "system", "content": system_prompt}]
    for item in history or []:
        messages.append({"role": item["role"], "content": item["content"]})
    messages.append({"role": "user", "content": user_message})

    request_options = {}
    if mode == "mentor":
        request_options["response_format"] = _mentor_response_format(practice_response)

    response = client.chat.completions.create(
        model=CHAT_MODEL,
        messages=messages,
        temperature=0.2,
        **request_options,
    )

    response_kind = "answer"
    practice_type = None
    if mode == "mentor":
        mentor_result = json.loads(response.choices[0].message.content)
        answer_text = mentor_result["answer"].strip()
        practice_prompt = mentor_result["practice_prompt"]
        practice_type = mentor_result["practice_type"]
        if practice_response:
            if practice_prompt is not None or practice_type is not None:
                raise ValueError("Mentor feedback must not include another practice prompt")
            response_kind = "feedback"
        else:
            if not isinstance(practice_prompt, str) or not practice_prompt.strip():
                raise ValueError("Mentor content answers must include a practice prompt")
            if practice_type not in {"code", "conceptual"}:
                raise ValueError("Mentor practice prompt must include a valid practice_type")
            answer_text = f"{answer_text}\n\n### Practice challenge\n{practice_prompt.strip()}"
            response_kind = "practice"
    else:
        answer_text = response.choices[0].message.content.strip()

    sources = [
        {
            "course":      chunk["course"],
            "video":       chunk["video"],
            "source_url":  chunk.get("source_url"),
            "video_order": chunk.get("video_order"),
            "chunk_index": chunk["chunk_index"],
            "start_time":  chunk["start_time"],
            "end_time":    chunk["end_time"],
            "excerpt":     chunk["chunk_text"][:200],
            "prev_video":  None,
            "next_video":  None,
        }
        for chunk in chunks
    ]

    try:
        conn = get_conn()
        for source in sources:
            order = source.get("video_order")
            if order is not None:
                prev_v, next_v = _fetch_neighbors(source["course"], order, conn)
                source["prev_video"] = prev_v
                source["next_video"] = next_v
        conn.close()
    except Exception:
        pass

    return {
        "answer": answer_text,
        "sources": sources,
        "response_kind": response_kind,
        "practice_type": practice_type,
    }
