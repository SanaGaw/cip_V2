import pytest
from cip.agents.bridging import (
    detect_stance,
    compute_stance_decay,
    determine_framing_mode,
    format_bridged_message,
    bridge_idea
)
from cip.session_state import create_empty_session_state


class TestBridgingEngine:
    def test_detect_stance_positive(self):
        text = "I agree with that approach"
        stance = detect_stance(text)
        assert stance == "supporting"

    def test_detect_stance_negative(self):
        text = "I disagree with the proposal"
        stance = detect_stance(text)
        assert stance == "opposing"

    def test_detect_stance_neutral(self):
        text = "The bus came late today"
        stance = detect_stance(text)
        assert stance == "neutral"

    def test_detect_stance_with_but(self):
        text = "It's a good idea, but we need more data"
        stance = detect_stance(text)
        assert stance == "opposing"

    def test_detect_stance_with_however(self):
        text = "The proposal has merit, however there are concerns"
        stance = detect_stance(text)
        assert stance == "opposing"

    def test_detect_stance_agree(self):
        text = "I agree we should expand service"
        stance = detect_stance(text)
        assert stance == "supporting"

    def test_detect_stance_like(self):
        text = "I like the idea of free transit"
        stance = detect_stance(text)
        assert stance == "supporting"

    def test_detect_stance_love(self):
        text = "I love this proposal"
        stance = detect_stance(text)
        assert stance == "supporting"

    def test_compute_stance_decay_empty(self):
        decay = compute_stance_decay([])
        assert decay == 0.0

    def test_compute_stance_decay_single_supporting(self):
        history = [{"stance": "supporting"}]
        decay = compute_stance_decay(history, half_life=10)
        assert decay > 0

    def test_compute_stance_decay_single_opposing(self):
        history = [{"stance": "opposing"}]
        decay = compute_stance_decay(history, half_life=10)
        assert decay < 0

    def test_compute_stance_decay_mixed(self):
        history = [
            {"stance": "supporting"},
            {"stance": "opposing"},
            {"stance": "supporting"}
        ]
        decay = compute_stance_decay(history, half_life=10)
        assert decay > 0

    def test_compute_stance_decay_with_age(self):
        history = [
            {"stance": "supporting"},
            {"stance": "supporting"},
            {"stance": "supporting"}
        ]
        decay = compute_stance_decay(history, half_life=10)
        assert decay > 0

    def test_determine_framing_mode_extend_hint(self):
        mode = determine_framing_mode("neutral", "neutral", "EXTEND")
        assert mode == "EXTEND"

    def test_determine_framing_mode_challenge_hint(self):
        mode = determine_framing_mode("neutral", "neutral", "CHALLENGE")
        assert mode == "CHALLENGE"

    def test_determine_framing_mode_probe_hint(self):
        mode = determine_framing_mode("neutral", "neutral", "PROBE")
        assert mode == "PROBE"

    def test_determine_framing_mode_same_stance(self):
        mode = determine_framing_mode("supporting", "supporting", None)
        assert mode == "EXTEND"

    def test_determine_framing_mode_opposing(self):
        mode = determine_framing_mode("opposing", "neutral", None)
        assert mode == "CHALLENGE"

    def test_determine_framing_mode_default_probe(self):
        mode = determine_framing_mode("neutral", "neutral", None)
        assert mode == "PROBE"

    def test_format_bridged_message_extend(self):
        msg = format_bridged_message("Build more bus routes", "EXTEND", "user1")
        assert "Building on that idea" in msg

    def test_format_bridged_message_challenge(self):
        msg = format_bridged_message("Build more bus routes", "CHALLENGE", "user1")
        assert "alternative perspective" in msg

    def test_format_bridged_message_probe(self):
        msg = format_bridged_message("Build more bus routes", "PROBE", "user1")
        assert "interesting angle" in msg


class TestBridgingIntegration:
    @pytest.mark.asyncio
    async def test_bridge_idea_basic(self):
        session = create_empty_session_state("test-1", "Test Topic")
        session["users"]["user1"] = {
            "style": "analytical",
            "engagement": "active",
            "ideas": [],
            "assumptions": [],
            "shifts": [],
            "stance_history": [],
            "reaction_log": [],
            "surprise_scores": []
        }
        session["users"]["user2"] = {
            "style": "analytical",
            "engagement": "active",
            "ideas": [],
            "assumptions": [],
            "shifts": [],
            "stance_history": [],
            "reaction_log": [],
            "surprise_scores": []
        }

        result = await bridge_idea("We need more buses", "user1", "user2", session)

        assert "content" in result
        assert "mode" in result

    @pytest.mark.asyncio
    async def test_bridge_idea_with_orchestrator_hint(self):
        session = create_empty_session_state("test-2", "Test Topic")
        session["users"]["user1"] = {
            "style": "analytical",
            "engagement": "active",
            "ideas": [],
            "assumptions": [],
            "shifts": [],
            "stance_history": [],
            "reaction_log": [],
            "surprise_scores": []
        }
        session["users"]["user2"] = {
            "style": "analytical",
            "engagement": "active",
            "ideas": [],
            "assumptions": [],
            "shifts": [],
            "stance_history": [],
            "reaction_log": [],
            "surprise_scores": []
        }

        result = await bridge_idea("Consider bike lanes", "user1", "user2", session)
        assert result is not None


class TestBridgingEdgeCases:
    def test_detect_stance_empty(self):
        stance = detect_stance("")
        assert stance == "neutral"

    def test_detect_stance_special_chars(self):
        stance = detect_stance("!!!")
        assert stance == "neutral"

    def test_compute_stance_decay_none_history(self):
        decay = compute_stance_decay(None)
        assert decay == 0.0


if __name__ == "__main__":
    t = TestBridgingEngine()
    t.test_detect_stance_positive()
    print("test_detect_stance_positive passed")
    t.test_detect_stance_negative()
    print("test_detect_stance_negative passed")
    t.test_detect_stance_neutral()
    print("test_detect_stance_neutral passed")
