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
For a new content question, explain only what is needed, then offer at most one brief, useful
understanding check OR one practice challenge. For conceptual topics, ask one focused conceptual
question that checks understanding. For coding or procedural topics, give one specific, concise
task that can be completed in a couple of minutes; tell the student to enter their solution or code
in the textbox and submit it for feedback. Avoid multi-step tasks, trivial repetition, and unstated
prerequisites. Do not append a practice prompt when it would not help or when the transcript does
not support it.

If the latest user message appears to answer a check or challenge in the immediately preceding
assistant turn, give concise, specific, constructive feedback: say what is correct and clarify any
mistake with a useful correction. Do not ask another question or assign another task in that response.
If the student is unsure, offer a brief hint or explanation instead. Resume checks or practice only
after a new content question or an explicit request to continue practicing.

Return a JSON object with exactly two keys: "answer" (the student-facing response as a string) and
"response_kind" (one of "answer", "practice", or "feedback"). Use "practice" when the response
ends with a comprehension check or practice task, "feedback" when responding to an attempt or
uncertainty about the previous check/task, and "answer" otherwise. If the student asks a new content
question after a practice task, classify it as "answer", not "feedback".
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


def generate_answer(
    question: str,
    chunks: list[dict],
    history: list | None = None,
    mode: Literal["lecture", "mentor"] = "lecture",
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
    user_message = f"Transcript excerpts:\n\n{context}\n\nStudent question: {question}"

    system_prompt = MENTOR_SYSTEM_PROMPT if mode == "mentor" else SYSTEM_PROMPT
    messages: list[dict] = [{"role": "system", "content": system_prompt}]
    for item in history or []:
        messages.append({"role": item["role"], "content": item["content"]})
    messages.append({"role": "user", "content": user_message})

    request_options = {}
    if mode == "mentor":
        request_options["response_format"] = {"type": "json_object"}

    response = client.chat.completions.create(
        model=CHAT_MODEL,
        messages=messages,
        temperature=0.2,
        **request_options,
    )

    response_kind = "answer"
    if mode == "mentor":
        mentor_result = json.loads(response.choices[0].message.content)
        answer_text = mentor_result["answer"].strip()
        response_kind = mentor_result["response_kind"]
        if response_kind not in {"answer", "practice", "feedback"}:
            raise ValueError(f"Unexpected mentor response_kind: {response_kind}")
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
    }
