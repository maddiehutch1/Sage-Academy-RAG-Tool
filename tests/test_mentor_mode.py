import os
import sys
import unittest
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import ValidationError

os.environ.setdefault("OPENAI_API_KEY", "test-key")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

answer = import_module("answer")
main = import_module("main")


class AskModeTests(unittest.TestCase):
    def test_request_defaults_to_lecture_and_rejects_unknown_modes(self):
        request = main.AskRequest(question="Explain loops")
        self.assertEqual(request.mode, "lecture")

        with self.assertRaises(ValidationError):
            main.AskRequest(question="Explain loops", mode="quiz")

    def test_ask_passes_selected_mode_to_answer_generation(self):
        with (
            patch.object(main, "retrieve_chunks", return_value=[{"chunk_text": "loops"}]),
            patch.object(
                main,
                "generate_answer",
                return_value={"answer": "A grounded answer.", "sources": []},
            ) as generate_answer,
            patch.object(main, "_log_question"),
        ):
            main.ask(main.AskRequest(question="Explain loops", mode="mentor"))

        self.assertEqual(generate_answer.call_args.kwargs["mode"], "mentor")

    def test_no_retrieved_content_does_not_generate_a_mentor_exercise(self):
        with (
            patch.object(main, "retrieve_chunks", return_value=[]),
            patch.object(main, "generate_answer") as generate_answer,
        ):
            response = main.ask(main.AskRequest(question="Explain loops", mode="mentor"))

        generate_answer.assert_not_called()
        self.assertEqual(response.sources, [])


class AnswerModeTests(unittest.TestCase):
    def setUp(self):
        self.chunk = {
            "course": "Course",
            "video": "Loops",
            "chunk_index": 0,
            "start_time": 0,
            "end_time": 10,
            "chunk_text": "Loops repeat.",
        }
        self.completion = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="A grounded answer."))]
        )

    def test_mentor_prompt_calibrates_practice_and_attempt_feedback(self):
        history = [
            {"role": "assistant", "content": "A loop repeats a block. Try a small loop."},
            {"role": "user", "content": "for i in range(3): print(i)"},
        ]
        with (
            patch.object(answer, "get_conn", side_effect=RuntimeError("database not needed")),
            patch.object(
                answer.client.chat.completions,
                "create",
                return_value=self.completion,
            ) as create_completion,
        ):
            answer.generate_answer(
                "Is this right?",
                [self.chunk],
                history=history,
                mode="mentor",
            )

        messages = create_completion.call_args.kwargs["messages"]
        system_prompt = messages[0]["content"]
        self.assertIn("one brief understanding check OR one small practice challenge", system_prompt)
        self.assertIn("the explanation you just gave.", system_prompt)
        self.assertIn("Do not ask another question or assign another task", system_prompt)
        self.assertEqual(messages[1:3], history)
        self.assertIn("Student question: Is this right?", messages[-1]["content"])

    def test_lecture_mode_keeps_the_existing_system_prompt(self):
        with (
            patch.object(answer, "get_conn", side_effect=RuntimeError("database not needed")),
            patch.object(
                answer.client.chat.completions,
                "create",
                return_value=self.completion,
            ) as create_completion,
        ):
            answer.generate_answer("Explain loops", [self.chunk])

        messages = create_completion.call_args.kwargs["messages"]
        self.assertEqual(messages[0]["content"], answer.SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
