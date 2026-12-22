"""
Answer generation layer for grounded course Q&A.

Takes retrieved transcript chunks, the original question, and a response mode;
returns a grounded answer together with source citation metadata.
"""

import os
from typing import Literal
from openai import OpenAI
from dotenv import load_dotenv
from db import get_conn

load_dotenv()

CHAT_MODEL = os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini")

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

SYSTEM_PROMPT = """\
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

When the student asks how to write code, a structure, or a layout:
1. Briefly name the lecture's demo scenario (the specific example used in the video, not only the video title) so they can find it.
2. Then give a generic reusable example that is not that same scenario, unless they asked for that scenario.
Do not let a lecture-specific domain (foods, a named demo dataset, etc.) become the student's template.
For other questions, stay tightly grounded in the excerpts and do not invent extra examples.
"""

MENTOR_SYSTEM_PROMPT = SYSTEM_PROMPT + """\

In Mentor mode, keep the same transcript grounding and answer the student's current question first.
When the student appears to be responding to the check or challenge in the immediately preceding
assistant turn, use that turn to understand the attempt; this is the only exception to the prior-turn
instruction above.
For a substantive answer, explain the concept and the steps needed to use it before optionally
adding one brief understanding check OR one small practice challenge, not both. Choose only one
when it genuinely helps the student apply the explanation; otherwise finish without a prompt.
The check or challenge must be about one concept, have one clear task, and be answerable using
the explanation you just gave. Do not make it a trivial repeat of a phrase, a multi-step assignment,
or dependent on unstated prerequisites or outside knowledge. A simple new scenario may be used
to practice a rule explained in the answer, but label it as practice rather than a lecture example.

If the latest user message appears to answer a check or challenge in the immediately preceding
assistant turn, give specific, constructive feedback: identify what is right and clarify any
mistake with a useful correction. Do not ask another question or assign another task in that
response. If the student says they are unsure, offer a brief hint or explanation, not another
question or task. Resume offering a check or challenge only if the student explicitly asks to
continue practicing or asks a new content question. Do not add a check or challenge when the
transcript excerpts do not support the answer.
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

    response = client.chat.completions.create(
        model=CHAT_MODEL,
        messages=messages,
        temperature=0.2,
    )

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

    return {"answer": answer_text, "sources": sources}
