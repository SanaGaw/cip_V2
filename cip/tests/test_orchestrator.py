import pytest
from cip.agents.orchestrator import (
    classify_idea,
    check_stagnation,
    compute_diversity_score
)
from cip.session_state import create_empty_session_state


class TestOrchestrator:
    @pytest.mark.asyncio
    async def test_first_idea_creates_cluster(self):
        session = create_empty_session_state("test-1", "Test Topic")
        result = await classify_idea("First idea", "user1", session)

        assert result["band"] == "new"
        assert len(session["idea_pool"]) == 1
        assert session["idea_pool"][0]["ideas"][0] == "First idea"

    @pytest.mark.asyncio
    async def test_classify_returns_cluster_info(self):
        session = create_empty_session_state("test-2", "Test Topic")
        session["idea_pool"].append({
            "cluster_id": "cluster_0",
            "label": "Transportation",
            "ideas": ["First idea"],
            "count": 1,
            "author_ids": ["user1"],
            "dimension": "infrastructure",
            "tension_with": None,
            "phase_created": "divergence",
            "circulation_count": 0
        })

        result = await classify_idea("Second idea about roads", "user2", session)

        assert "cluster_id" in result
        assert "band" in result
        assert "dimension" in result

    @pytest.mark.asyncio
    async def test_stagnation_divergence_phase(self):
        session = create_empty_session_state("test-3", "Test Topic")
        session["phase"] = "divergence"
        session["stagnation_counter"] = 4

        result = await check_stagnation(session)
        assert result is False

        session["stagnation_counter"] = 5
        result = await check_stagnation(session)
        assert result is True

    @pytest.mark.asyncio
    async def test_stagnation_exploration_phase(self):
        session = create_empty_session_state("test-4", "Test Topic")
        session["phase"] = "exploration"
        session["stagnation_counter"] = 2

        result = await check_stagnation(session)
        assert result is False

        session["stagnation_counter"] = 3
        result = await check_stagnation(session)
        assert result is True

    @pytest.mark.asyncio
    async def test_stagnation_evaluation_phase(self):
        session = create_empty_session_state("test-5", "Test Topic")
        session["phase"] = "evaluation"
        session["stagnation_counter"] = 7

        result = await check_stagnation(session)
        assert result is False

        session["stagnation_counter"] = 8
        result = await check_stagnation(session)
        assert result is True

    def test_diversity_score_empty_pool(self):
        session = create_empty_session_state("test-6", "Test Topic")
        score = compute_diversity_score(session)
        assert score == 0.0

    def test_diversity_score_single_dimension(self):
        session = create_empty_session_state("test-7", "Test Topic")
        session["idea_pool"] = [
            {"dimension": "infrastructure", "count": 3},
            {"dimension": "infrastructure", "count": 2},
        ]
        score = compute_diversity_score(session)
        assert score < 1.0

    def test_diversity_score_multiple_dimensions(self):
        session = create_empty_session_state("test-8", "Test Topic")
        session["idea_pool"] = [
            {"dimension": "infrastructure", "count": 2},
            {"dimension": "funding", "count": 2},
            {"dimension": "equity", "count": 2},
        ]
        score = compute_diversity_score(session)
        assert score > 0.5

    def test_diversity_score_normalization(self):
        session = create_empty_session_state("test-9", "Test Topic")
        session["idea_pool"] = [
            {"dimension": "a", "count": 10},
            {"dimension": "b", "count": 10},
            {"dimension": "c", "count": 10},
        ]
        score = compute_diversity_score(session)
        assert score <= 1.0


class TestOrchestratorEdgeCases:
    @pytest.mark.asyncio
    async def test_idea_with_empty_text(self):
        session = create_empty_session_state("test-10", "Test Topic")
        result = await classify_idea("", "user1", session)
        assert "cluster_id" in result

    @pytest.mark.asyncio
    async def test_very_long_idea(self):
        session = create_empty_session_state("test-11", "Test Topic")
        long_idea = "x" * 1000
        result = await classify_idea(long_idea, "user1", session)
        assert result is not None

    def test_diversity_with_none_dimensions(self):
        session = create_empty_session_state("test-12", "Test Topic")
        session["idea_pool"] = [
            {"dimension": None, "count": 1},
            {"dimension": None, "count": 1},
        ]
        score = compute_diversity_score(session)
        assert score >= 0.0


if __name__ == "__main__":
    import asyncio

    async def run_tests():
        t = TestOrchestrator()
        await t.test_first_idea_creates_cluster()
        print("test_first_idea_creates_cluster passed")

        await t.test_classify_returns_cluster_info()
        print("test_classify_returns_cluster_info passed")

        await t.test_stagnation_divergence_phase()
        print("test_stagnation_divergence_phase passed")

    asyncio.run(run_tests())
