from backend.app.orchestrator import run_evaluation
from backend.benchmarking.benchmark_runner import make_agent_inputs


def test_make_agent_inputs_passes_reference_and_rag_evidence_to_completeness():
    evidence = [{"evidence_id": "E1", "text": "RAG combines retrieval and generation."}]
    prepared = make_agent_inputs({
        "input": {
            "question": "Explain RAG.",
            "ai_response": "RAG retrieves information.",
            "reference_answer": "RAG combines retrieval and generation.",
            "supporting_evidence": evidence,
        }
    })

    assert prepared["completeness"]["question"] == "Explain RAG."
    assert prepared["completeness"]["ai_response"] == "RAG retrieves information."
    assert prepared["completeness"]["reference_answer"] == "RAG combines retrieval and generation."
    assert prepared["completeness"]["supporting_evidence"] == evidence


def test_orchestrator_invokes_all_four_dimensions_when_completeness_is_registered():
    called = []

    def evaluator(name):
        def run(data):
            called.append((name, data))
            return {"score": 8, "reasoning": f"{name} stub result"}
        return run

    evaluators = {
        "relevance": evaluator("relevance"),
        "accuracy": evaluator("accuracy"),
        "hallucination": evaluator("hallucination"),
        "completeness": evaluator("completeness"),
    }
    result = run_evaluation(
        {
            "question": "Explain RAG.",
            "ai_response": "RAG retrieves information.",
            "reference_answer": "RAG combines retrieval and generation.",
            "supporting_evidence": [{"evidence_id": "E1", "text": "RAG source."}],
        },
        evaluators=evaluators,
    )

    assert result["evaluation_status"] == "completed"
    assert set(result["results"]) == {
        "relevance", "accuracy", "hallucination", "completeness"
    }
    assert len(called) == 4
    completeness_input = next(data for name, data in called if name == "completeness")
    assert completeness_input["reference_answer"] == "RAG combines retrieval and generation."
    assert completeness_input["supporting_evidence"][0]["evidence_id"] == "E1"


def test_orchestrator_keeps_legacy_three_judge_injected_maps_compatible():
    evaluators = {
        name: (lambda data, dimension=name: {"score": 8, "reasoning": dimension})
        for name in ("relevance", "accuracy", "hallucination")
    }
    result = run_evaluation(
        {"question": "What is RAG?", "ai_response": "Retrieval augmented generation."},
        evaluators=evaluators,
    )
    assert result["evaluation_status"] == "completed"
    assert set(result["results"]) == {"relevance", "accuracy", "hallucination"}
