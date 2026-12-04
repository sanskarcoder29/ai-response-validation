import copy
import json

import pytest

from backend.benchmarking.benchmark_runner import (
    BenchmarkValidationError,
    build_review_ledger,
    compare_run_to_approved_ledger,
    make_agent_inputs,
    run_benchmark_cases,
    validate_benchmark,
    validate_review_ledger,
)


def sample_benchmark():
    return {
        "benchmark_id": "test-benchmark",
        "rubric_version": "m2.1-v1",
        "summary": {"total_cases": 1},
        "cases": [{
            "case_id": "CUSTOM-001",
            "source": {"dataset": "custom"},
            "input": {
                "question": "What is photosynthesis?",
                "ai_response": "Plants use sunlight to make sugars.",
                "reference_answer": "Plants use light to make sugars.",
                "supporting_evidence": [{"evidence_id": "E1", "text": "Plants use light energy to make sugars."}],
            },
            "expected": {
                "relevance": {"evaluation_status": "completed", "expected_category": "fully_relevant", "score_range": {"min": 9, "max": 10}, "rationale": "draft"},
                "accuracy": {"evaluation_status": "completed", "score_range": {"min": 8, "max": 10}, "expected_claims": [{"claim_id": "C1", "expected_label": "correct"}]},
                "hallucination": {"evaluation_status": "completed", "score_range": {"min": 8, "max": 10}, "expected_claims": [{"claim_id": "C1", "expected_label": "supported"}]},
            },
            "label_status": "draft_pending_manual_review",
        }],
    }


def test_validate_benchmark_returns_counts_and_draft_status():
    summary = validate_benchmark(sample_benchmark())
    assert summary["total_cases"] == 1
    assert summary["dataset_distribution"] == {"custom": 1}
    assert summary["all_labels_manually_approved"] is False


def test_validate_benchmark_rejects_duplicate_case_ids():
    benchmark = sample_benchmark()
    benchmark["cases"].append(copy.deepcopy(benchmark["cases"][0]))
    benchmark["summary"]["total_cases"] = 2
    with pytest.raises(BenchmarkValidationError, match="Duplicate case_id"):
        validate_benchmark(benchmark)


def test_validate_benchmark_rejects_empty_evidence_text():
    benchmark = sample_benchmark()
    benchmark["cases"][0]["input"]["supporting_evidence"][0]["text"] = "  "
    with pytest.raises(BenchmarkValidationError, match="empty text"):
        validate_benchmark(benchmark)


def test_build_review_ledger_keeps_cases_pending_and_copies_labels():
    benchmark = sample_benchmark()
    ledger = build_review_ledger(benchmark)
    assert ledger["cases"][0]["review_status"] == "pending"
    assert ledger["cases"][0]["draft_expected"] == benchmark["cases"][0]["expected"]
    assert ledger["cases"][0]["approved_expected"] is None
    assert ledger["cases"][0]["input"] == benchmark["cases"][0]["input"]
    assert validate_review_ledger(benchmark, ledger)["approved_cases"] == 0


def test_make_agent_inputs_keeps_hallucination_evidence_as_source_passages_only():
    inputs = make_agent_inputs(sample_benchmark()["cases"][0])
    assert inputs["accuracy"]["reference_answer"] == "Plants use light to make sugars."
    assert inputs["hallucination"].get("reference_answer") is None
    assert inputs["hallucination"]["supporting_evidence"][0]["evidence_id"] == "E1"


def test_run_benchmark_cases_uses_injected_evaluators_without_network():
    calls = {"relevance": 0, "accuracy": 0, "hallucination": 0}

    def evaluator(name, result):
        def run(_payload):
            calls[name] += 1
            return result
        return run

    evaluators = {
        "relevance": evaluator("relevance", {"score": 9, "category": "fully_relevant"}),
        "accuracy": evaluator("accuracy", {"score": 9, "evaluation_status": "completed", "claim_assessments": []}),
        "hallucination": evaluator("hallucination", {"score": 9, "evaluation_status": "completed", "claim_assessments": [], "hallucination_flags": []}),
    }
    result = run_benchmark_cases(sample_benchmark(), limit=1, evaluators=evaluators)
    assert result["successful_case_count"] == 1
    assert result["records"][0]["comparison_eligible"] is False
    assert calls == {"relevance": 1, "accuracy": 1, "hallucination": 1}


def test_compare_refuses_to_calculate_metrics_without_approved_cases():
    benchmark = sample_benchmark()
    ledger = build_review_ledger(benchmark)
    run = run_benchmark_cases(benchmark, evaluators={
        name: (lambda _payload: {"score": 9, "evaluation_status": "completed", "claim_assessments": []})
        for name in ("relevance", "accuracy", "hallucination")
    })
    with pytest.raises(BenchmarkValidationError, match="No manually approved cases"):
        compare_run_to_approved_ledger(run, benchmark, ledger)


def test_compare_uses_only_approved_cases_and_reports_claim_confusion():
    benchmark = sample_benchmark()
    ledger = build_review_ledger(benchmark)
    ledger["cases"][0]["review_status"] = "approved"
    ledger["cases"][0]["approved_expected"] = copy.deepcopy(ledger["cases"][0]["draft_expected"])
    run = run_benchmark_cases(benchmark, evaluators={
        "relevance": lambda _p: {"score": 9, "category": "fully_relevant"},
        "accuracy": lambda _p: {"score": 9, "evaluation_status": "completed", "claim_assessments": [{"claim_id": "C1", "classification": "correct"}]},
        "hallucination": lambda _p: {"score": 9, "evaluation_status": "completed", "claim_assessments": [{"claim_id": "C1", "classification": "supported", "finding_types": []}]},
    })
    metrics = compare_run_to_approved_ledger(run, benchmark, ledger)
    assert metrics["approved_cases_in_ledger"] == 1
    assert metrics["dimension_comparisons"]["relevance"]["score_in_expected_range"] == 1
    assert metrics["dimension_comparisons"]["accuracy"]["claim_matches"] == 1
    assert metrics["hallucination_claim_confusion_matrix"]["true_negative"] == 1


def test_review_ledger_rejects_mismatched_case_ids():
    benchmark = sample_benchmark()
    ledger = build_review_ledger(benchmark)
    ledger["cases"][0]["case_id"] = "OTHER"
    with pytest.raises(BenchmarkValidationError, match="case IDs"):
        validate_review_ledger(benchmark, ledger)


def test_live_runner_selects_only_approved_cases_and_marks_them_eligible():
    benchmark = sample_benchmark()
    approved_case = benchmark["cases"][0]

    pending_case = dict(approved_case)
    pending_case["case_id"] = "PENDING-CASE"
    benchmark["cases"].append(pending_case)
    benchmark["summary"]["total_cases"] = len(benchmark["cases"])

    evaluators = {
        "relevance": lambda payload: {
            "score": 9,
            "category": "fully_relevant",
        },
        "accuracy": lambda payload: {
            "score": 9,
            "evaluation_status": "completed",
            "claim_assessments": [],
        },
        "hallucination": lambda payload: {
            "score": 9,
            "evaluation_status": "completed",
            "claim_assessments": [],
            "hallucination_flags": [],
        },
    }

    result = run_benchmark_cases(
        benchmark,
        limit=30,
        evaluators=evaluators,
        comparison_eligible_case_ids={approved_case["case_id"]},
    )

    assert result["total_cases_requested"] == 1
    assert result["records"][0]["case_id"] == approved_case["case_id"]
    assert result["records"][0]["label_status"] == "approved"
    assert result["records"][0]["comparison_eligible"] is True


def test_approved_case_is_not_eligible_if_one_judge_fails():
    benchmark = sample_benchmark()
    case_id = benchmark["cases"][0]["case_id"]

    def failing_accuracy(payload):
        raise RuntimeError("Simulated API failure")

    evaluators = {
        "relevance": lambda payload: {
            "score": 9,
            "category": "fully_relevant",
        },
        "accuracy": failing_accuracy,
        "hallucination": lambda payload: {
            "score": 9,
            "evaluation_status": "completed",
            "claim_assessments": [],
            "hallucination_flags": [],
        },
    }

    result = run_benchmark_cases(
        benchmark,
        limit=1,
        evaluators=evaluators,
        comparison_eligible_case_ids={case_id},
    )

    record = result["records"][0]
    assert "accuracy" in record["agent_errors"]
    assert "relevance" in record["agent_outputs"]
    assert "hallucination" in record["agent_outputs"]
    assert record["comparison_eligible"] is False

# M2 comparison diagnostics: unmatched claims and semantic mismatches.
def _comparison_metrics_for_hallucination_claims(expected_claims, actual_claims):
    benchmark = sample_benchmark()
    ledger = build_review_ledger(benchmark)
    ledger_entry = ledger["cases"][0]
    ledger_entry["review_status"] = "approved"
    ledger_entry["approved_expected"] = copy.deepcopy(ledger_entry["draft_expected"])
    ledger_entry["approved_expected"]["hallucination"]["expected_claims"] = copy.deepcopy(expected_claims)

    run = run_benchmark_cases(
        benchmark,
        evaluators={
            "relevance": lambda payload: {"score": 9, "category": "fully_relevant"},
            "accuracy": lambda payload: {
                "score": 9,
                "evaluation_status": "completed",
                "claim_assessments": [{"claim_id": "C1", "classification": "correct"}],
            },
            "hallucination": lambda payload: {
                "score": 9,
                "evaluation_status": "completed",
                "claim_assessments": copy.deepcopy(actual_claims),
                "hallucination_flags": [],
            },
        },
    )
    return compare_run_to_approved_ledger(run, benchmark, ledger)


def test_comparison_reports_missing_expected_positive_claim_as_false_negative():
    expected = [{
        "claim_id": "C1",
        "claim_text": "The capital is Lyon.",
        "expected_label": "contradicted",
        "finding_types": ["contradicted"],
    }]
    metrics = _comparison_metrics_for_hallucination_claims(expected, [])

    diagnostics = metrics["dimension_comparisons"]["hallucination"]["claim_diagnostics"]
    assert [item["claim_id"] for item in diagnostics["missing_expected_claims"]] == ["C1"]
    assert metrics["hallucination_claim_confusion_matrix"]["false_negative"] == 1


def test_comparison_reports_additional_actual_claim_without_assuming_false_positive():
    expected = [{
        "claim_id": "C1",
        "claim_text": "The answer is supported.",
        "expected_label": "supported",
        "finding_types": [],
    }]
    actual = [
        {"claim_id": "C1", "claim_text": "The answer is supported.", "classification": "supported", "finding_types": []},
        {"claim_id": "C2", "claim_text": "An extra claim.", "classification": "contradicted", "finding_types": ["contradicted"]},
    ]
    metrics = _comparison_metrics_for_hallucination_claims(expected, actual)

    diagnostics = metrics["dimension_comparisons"]["hallucination"]["claim_diagnostics"]
    assert [item["claim_id"] for item in diagnostics["additional_actual_claims"]] == ["C2"]
    assert metrics["hallucination_claim_confusion_matrix"]["false_positive"] == 0


def test_comparison_reports_classification_finding_and_claim_text_mismatches():
    expected = [{
        "claim_id": "C1",
        "claim_text": "Plants use light energy to make sugars.",
        "expected_label": "supported",
        "finding_types": [],
    }]
    actual = [{
        "claim_id": "C1",
        "claim_text": "Plants produce sugars using sunlight.",
        "classification": "contradicted",
        "finding_types": ["contradicted"],
    }]
    metrics = _comparison_metrics_for_hallucination_claims(expected, actual)

    diagnostics = metrics["dimension_comparisons"]["hallucination"]["claim_diagnostics"]
    assert len(diagnostics["classification_mismatches"]) == 1
    assert len(diagnostics["finding_type_mismatches"]) == 1
    assert len(diagnostics["claim_text_mismatches"]) == 1
    assert diagnostics["claim_text_mismatches"][0]["review_required"] is True
    assert metrics["hallucination_claim_confusion_matrix"]["false_positive"] == 1


def test_quota_error_stops_run_and_writes_checkpoint(tmp_path):
    import json
    from backend.benchmarking.benchmark_runner import run_benchmark_cases

    benchmark = sample_benchmark()
    calls = []

    def quota(_payload):
        calls.append("relevance")
        raise RuntimeError("Gemini API quota or rate limit reached (HTTP 429)")

    def should_not_run(name):
        def evaluator(_payload):
            calls.append(name)
            return {"score": 9, "evaluation_status": "completed"}
        return evaluator

    checkpoint = tmp_path / "checkpoint.json"
    result = run_benchmark_cases(
        benchmark,
        limit=1,
        evaluators={
            "relevance": quota,
            "accuracy": should_not_run("accuracy"),
            "hallucination": should_not_run("hallucination"),
        },
        checkpoint_path=checkpoint,
    )

    assert calls == ["relevance"]
    assert result["run_status"] == "quota_interrupted"
    assert checkpoint.is_file()
    saved = json.loads(checkpoint.read_text(encoding="utf-8"))
    assert saved["run_status"] == "quota_interrupted"
    record = saved["records"][0]
    assert "429" in record["agent_errors"]["relevance"]
    assert "Not run" in record["agent_errors"]["accuracy"]
    assert "Not run" in record["agent_errors"]["hallucination"]


def test_resume_skips_successful_judges_and_retries_only_missing_judges(tmp_path):
    import json
    from backend.benchmarking.benchmark_runner import run_benchmark_cases

    benchmark = sample_benchmark()
    checkpoint = tmp_path / "checkpoint.json"
    first_calls = []

    def success(name):
        def evaluator(_payload):
            first_calls.append(name)
            return {"score": 9, "evaluation_status": "completed", "claim_assessments": []}
        return evaluator

    def quota(_payload):
        first_calls.append("accuracy")
        raise RuntimeError("429 quota exceeded")

    first = run_benchmark_cases(
        benchmark,
        limit=1,
        evaluators={
            "relevance": success("relevance"),
            "accuracy": quota,
            "hallucination": success("hallucination_should_not_run"),
        },
        checkpoint_path=checkpoint,
    )
    assert first["run_status"] == "quota_interrupted"
    assert first_calls == ["relevance", "accuracy"]

    resume_data = json.loads(checkpoint.read_text(encoding="utf-8"))
    resumed_calls = []

    def resumed_success(name):
        def evaluator(_payload):
            resumed_calls.append(name)
            return {"score": 9, "evaluation_status": "completed", "claim_assessments": []}
        return evaluator

    resumed = run_benchmark_cases(
        benchmark,
        limit=1,
        evaluators={
            "relevance": resumed_success("relevance"),
            "accuracy": resumed_success("accuracy"),
            "hallucination": resumed_success("hallucination"),
        },
        checkpoint_path=checkpoint,
        resume_data=resume_data,
    )

    assert resumed_calls == ["accuracy", "hallucination"]
    assert resumed["run_status"] == "completed"
    assert resumed["successful_case_count"] == 1
    final_record = resumed["records"][0]
    assert set(final_record["agent_outputs"]) == {"relevance", "accuracy", "hallucination"}
    assert final_record["agent_errors"] == {}
