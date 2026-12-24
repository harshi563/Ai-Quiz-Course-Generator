from backend.agent import run_quiz_agent, verify_rag_citation
from backend.models import (
    QuestionVerification,
    Quiz,
    QuizQuestion,
    RAGQuizQuestion,
    RegeneratedTopicQuestions,
    VerificationReport,
)

FAKE_TEL = {
    "latency_ms": 100,
    "input_tokens": 50,
    "output_tokens": 50,
    "estimated_cost_usd": 0.0001,
}


def test_code_citation_checker_catches_fake_quote_and_wrong_page():
    chunk_map = {
        "p2-c1": {
            "chunk_id": "p2-c1",
            "page": 2,
            "text": "Reciprocal Rank Fusion merges BM25 and vector rankings cleanly.",
        }
    }

    good_q = QuizQuestion(
        question="What does RRF merge?",
        options=["BM25 and vector rankings", "SQL tables", "Images", "Audio"],
        correct_answer="BM25 and vector rankings",
        explanation="Stated in chunk.",
        source_page=2,
        source_chunk_id="p2-c1",
        source_quote="Reciprocal Rank Fusion merges BM25 and vector rankings",
    )
    assert verify_rag_citation(good_q, chunk_map) == []

    bad_quote_q = good_q.model_copy(
        update={"source_quote": "This quote was totally invented by the AI."}
    )
    assert len(verify_rag_citation(bad_quote_q, chunk_map)) == 1

    wrong_page_q = good_q.model_copy(update={"source_page": 9})
    assert len(verify_rag_citation(wrong_page_q, chunk_map)) == 1


def test_agent_drops_rewritten_question_that_fails_twice(monkeypatch):
    q1 = QuizQuestion(
        question="What is 2 + 2?",
        options=["3", "4", "5", "6"],
        correct_answer="4",
        explanation="2 + 2 = 4.",
    )
    q2_bad = QuizQuestion(
        question="Bad ambiguous question?",
        options=["A", "B", "C", "D"],
        correct_answer="A",
        explanation="Bad.",
    )
    q2_still_bad = QuizQuestion(
        question="Still bad after rewrite?",
        options=["A", "B", "C", "D"],
        correct_answer="A",
        explanation="Still bad.",
    )

    fake_quiz = Quiz(
        topic="Math",
        title="Math Quiz",
        difficulty="Beginner",
        estimated_minutes=5,
        questions=[q1, q2_bad],
    )

    monkeypatch.setattr(
        "backend.agent.generate_quiz_with_telemetry",
        lambda **kwargs: (fake_quiz, FAKE_TEL),
    )

    calls = {"n": 0}

    def fake_structured(prompt, schema):
        calls["n"] += 1
        if schema is VerificationReport and calls["n"] == 1:
            # First verify: Q1 passes, Q2 fails
            return (
                VerificationReport(
                    evaluations=[
                        QuestionVerification(
                            question_index=0,
                            passed=True,
                            factual_grounding=5,
                            ambiguity_score=5,
                            distractor_quality=4,
                            answer_leakage=False,
                        ),
                        QuestionVerification(
                            question_index=1,
                            passed=False,
                            factual_grounding=2,
                            ambiguity_score=2,
                            distractor_quality=2,
                            answer_leakage=True,
                            issues=["Ambiguous"],
                        ),
                    ]
                ),
                FAKE_TEL,
            )
        if schema is RegeneratedTopicQuestions:
            return RegeneratedTopicQuestions(questions=[q2_still_bad]), FAKE_TEL

        # Second verify (verify_repairs): rewritten Q2 STILL fails
        return (
            VerificationReport(
                evaluations=[
                    QuestionVerification(
                        question_index=0,
                        passed=False,
                        factual_grounding=2,
                        ambiguity_score=2,
                        distractor_quality=2,
                        answer_leakage=False,
                        issues=["Still bad"],
                    )
                ]
            ),
            FAKE_TEL,
        )

    monkeypatch.setattr(
        "backend.agent.generate_structured_json_with_telemetry", fake_structured
    )

    result = run_quiz_agent(mode="topic", topic="Math", num_questions=2)

    # Bad rewritten question must be removed, leaving only the good Q1!
    assert len(result.questions) == 1
    assert result.questions[0].question == "What is 2 + 2?"
    assert result.agent_trace.regenerated_count == 1
    assert result.agent_trace.final_passed == 1