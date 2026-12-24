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
        self.assertFalse(generate_answer.call_args.kwargs["practice_response"])

    def test_practice_submission_retrieves_from_original_question(self):
        history = [
            main.HistoryMessage(role="user", content="What is a for loop?"),
            main.HistoryMessage(
                role="assistant",
                content="### Practice challenge\nWrite a loop that prints 1 through 5.",
            ),
        ]
        with (
            patch.object(
                main,
                "retrieve_chunks",
                return_value=[{"chunk_text": "for loops repeat code"}],
            ) as retrieve_chunks,
            patch.object(
                main,
                "generate_answer",
                return_value={
                    "answer": "Your loop stops early.",
                    "sources": [],
                    "response_kind": "feedback",
                    "practice_type": None,
                },
            ) as generate_answer,
            patch.object(main, "_log_question"),
        ):
            main.ask(
                main.AskRequest(
                    question="for (let i = 1; i < 5; i++) console.log(i)",
                    history=history,
                    mode="mentor",
                    practice_response=True,
                )
            )

        retrieve_chunks.assert_called_once_with("What is a for loop?")
        self.assertTrue(generate_answer.call_args.kwargs["practice_response"])

    def test_mentor_feedback_hides_sources_but_content_answers_keep_them(self):
        sources = [
            main.Source(
                course="Course",
                video="Video",
                chunk_index=0,
                start_time=0,
                end_time=10,
                excerpt="Relevant course content.",
            )
        ]
        for response_kind, practice_type, expected_sources in (
            ("feedback", None, []),
            ("answer", None, sources),
            ("practice", "code", sources),
        ):
            with (
                patch.object(main, "retrieve_chunks", return_value=[{"chunk_text": "content"}]),
                patch.object(
                    main,
                    "generate_answer",
                    return_value={
                        "answer": "Mentor response.",
                        "sources": sources,
                        "response_kind": response_kind,
                        "practice_type": practice_type,
                    },
                ),
                patch.object(main, "_log_question"),
            ):
                response = main.ask(
                    main.AskRequest(question="Student response", mode="mentor")
                )

            self.assertEqual(response.sources, expected_sources)
            self.assertEqual(response.response_kind, response_kind)
            self.assertEqual(response.practice_type, practice_type)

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
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content='{"answer":"A grounded answer.","practice_prompt":null,"practice_type":null}'
                    )
                )
            ]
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
                practice_response=True,
            )

        messages = create_completion.call_args.kwargs["messages"]
        system_prompt = messages[0]["content"]
        self.assertIn("For EVERY new, answerable content question", system_prompt)
        self.assertIn("a couple of minutes", system_prompt)
        self.assertIn("value by value, and compare", system_prompt)
        self.assertIn("actual versus expected result", system_prompt)
        self.assertIn("through 5", system_prompt)
        self.assertIn("### Practice challenge", system_prompt)
        self.assertIn("the student to explain, compare, classify,", system_prompt)
        self.assertIn("Do not ask another question or assign another task", system_prompt)
        self.assertEqual(messages[1:3], history)
        self.assertIn("Evaluate this submission: Is this right?", messages[-1]["content"])
        self.assertEqual(
            create_completion.call_args.kwargs["response_format"],
            answer._mentor_response_format(practice_response=True),
        )

    def test_lecture_mode_keeps_the_existing_system_prompt(self):
        with (
            patch.object(answer, "get_conn", side_effect=RuntimeError("database not needed")),
            patch.object(
                answer.client.chat.completions,
                "create",
                return_value=SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(content="A grounded answer.")
                        )
                    ]
                ),
            ) as create_completion,
        ):
            answer.generate_answer("Explain loops", [self.chunk])

        messages = create_completion.call_args.kwargs["messages"]
        self.assertEqual(messages[0]["content"], answer.SYSTEM_PROMPT)
        self.assertNotIn("response_format", create_completion.call_args.kwargs)

    def test_mentor_answer_returns_response_kind(self):
        with (
            patch.object(answer, "get_conn", side_effect=RuntimeError("database not needed")),
            patch.object(
                answer.client.chat.completions,
                "create",
                return_value=SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(
                                content='{"answer":"That is correct.","practice_prompt":null,"practice_type":null}'
                            )
                        )
                    ]
                ),
            ),
        ):
            result = answer.generate_answer(
                "Is this right?",
                [self.chunk],
                mode="mentor",
                practice_response=True,
            )

        self.assertEqual(result["answer"], "That is correct.")
        self.assertEqual(result["response_kind"], "feedback")
        self.assertIsNone(result["practice_type"])

    def test_mentor_practice_returns_the_practice_type(self):
        completion = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content='{"answer":"A for loop repeats code.","practice_prompt":"Write a loop that prints the numbers 1 through 5.","practice_type":"code"}'
                    )
                )
            ]
        )
        with (
            patch.object(answer, "get_conn", side_effect=RuntimeError("database not needed")),
            patch.object(
                answer.client.chat.completions,
                "create",
                return_value=completion,
            ) as create_completion,
        ):
            result = answer.generate_answer("What is a for loop?", [self.chunk], mode="mentor")

        self.assertEqual(result["response_kind"], "practice")
        self.assertEqual(result["practice_type"], "code")
        self.assertIn("### Practice challenge", result["answer"])
        self.assertIn("prints the numbers 1 through 5", result["answer"])
        self.assertEqual(
            create_completion.call_args.kwargs["response_format"],
            answer._mentor_response_format(practice_response=False),
        )

    def test_mentor_rejects_empty_practice_prompt(self):
        completion = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content='{"answer":"Try this.","practice_prompt":"  ","practice_type":"code"}'
                    )
                )
            ]
        )
        with (
            patch.object(answer, "get_conn", side_effect=RuntimeError("database not needed")),
            patch.object(
                answer.client.chat.completions,
                "create",
                return_value=completion,
            ),
        ):
            with self.assertRaisesRegex(ValueError, "must include a practice prompt"):
                answer.generate_answer("What is a for loop?", [self.chunk], mode="mentor")


if __name__ == "__main__":
    unittest.main()
