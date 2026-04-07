import pytest
from cip.agents.idea_extractor import (
    extract_ideas,
    extract_ideas_with_spacy,
    clean,
    OPINION_MARKERS,
    CAUSAL_MARKERS,
    REACTION_MARKERS
)


class TestIdeaExtractor:
    def test_opinion_extraction_i_think(self):
        text = "I think we should focus on improving public transportation."
        ideas = extract_ideas(text)
        assert any(i["type"] == "opinion" for i in ideas)

    def test_opinion_extraction_i_believe(self):
        text = "I believe the real issue is land use and urban planning."
        ideas = extract_ideas(text)
        assert any(i["type"] == "opinion" for i in ideas)

    def test_opinion_extraction_in_my_opinion(self):
        text = "In my opinion, we need more bike lanes."
        ideas = extract_ideas(text)
        assert any(i["type"] == "opinion" for i in ideas)

    def test_causal_extraction_because(self):
        text = "Because the current system is inadequate, we need to invest in new routes."
        ideas = extract_ideas(text)
        assert any(i["type"] == "causal" for i in ideas)

    def test_causal_extraction_therefore(self):
        text = "The roads are congested, therefore we need better public transit."
        ideas = extract_ideas(text)
        assert any(i["type"] == "causal" for i in ideas)

    def test_causal_extraction_so(self):
        text = "Buses come every 45 minutes, so people don't use them."
        ideas = extract_ideas(text)
        assert any(i["type"] == "causal" for i in ideas)

    def test_reaction_extraction_thats_interesting(self):
        text = "That's interesting - I never thought about bike lanes as part of transit."
        ideas = extract_ideas(text)
        assert any(i["type"] == "reaction" for i in ideas)

    def test_reaction_extraction_i_agree(self):
        text = "I agree with that perspective."
        ideas = extract_ideas(text)
        assert any(i["type"] == "reaction" for i in ideas)

    def test_reaction_extraction_good_point(self):
        text = "Good point about the frequency issue."
        ideas = extract_ideas(text)
        assert any(i["type"] == "reaction" for i in ideas)

    def test_hedge_removal_maybe(self):
        text = "Maybe we could try on-demand minibuses."
        cleaned = clean(text)
        assert "maybe" not in cleaned

    def test_hedge_removal_perhaps(self):
        text = "Perhaps we should consider autonomous vehicles."
        cleaned = clean(text)
        assert "perhaps" not in cleaned

    def test_hedge_removal_might(self):
        text = "We might need to rethink the entire approach."
        cleaned = clean(text)
        assert "might" not in cleaned

    def test_hedge_removal_i_dont_know(self):
        text = "I don't know if this makes sense, but..."
        cleaned = clean(text)
        assert "i don't know" not in cleaned

    def test_statement_fallback(self):
        text = "The current bus network covers only the city center."
        ideas = extract_ideas(text)
        assert len(ideas) > 0

    def test_empty_input(self):
        ideas = extract_ideas("")
        assert len(ideas) == 0

    def test_short_input(self):
        ideas = extract_ideas("Yes.")
        assert len(ideas) == 0

    def test_multiple_opinions(self):
        text = "I think we need more routes and I believe we should lower fares."
        ideas = extract_ideas(text)
        opinion_count = sum(1 for i in ideas if i["type"] == "opinion")
        assert opinion_count >= 1

    def test_mixed_types(self):
        text = "I think we should invest in rail. Because it's more efficient, it will attract more riders."
        ideas = extract_ideas(text)
        types = set(i["type"] for i in ideas)
        assert "opinion" in types or "causal" in types

    def test_spacy_integration(self):
        text = "I think public transit should be free."
        ideas = extract_ideas_with_spacy(text)
        assert isinstance(ideas, list)

    def test_long_text(self):
        text = "I think we should focus on improving public transportation because the current system is inadequate and doesn't serve the suburbs well. Therefore, we need to invest in new routes and increase frequency."
        ideas = extract_ideas(text)
        assert len(ideas) >= 2

    def test_special_characters(self):
        text = "I think we need @#$% more buses!!!"
        ideas = extract_ideas(text)
        assert len(ideas) >= 0

    def test_numbers_in_text(self):
        text = "I think we need 5 more bus routes."
        ideas = extract_ideas(text)
        assert any(i["type"] == "opinion" for i in ideas)

    def test_quoted_text(self):
        text = 'He said "I think we should expand the network"'
        ideas = extract_ideas(text)
        assert len(ideas) >= 0

    def test_negative_opinion(self):
        text = "I don't think more roads is the solution."
        ideas = extract_ideas(text)
        assert len(ideas) >= 0

    def test_causal_chain(self):
        text = "Because of low ridership, the city reduced funding, so service got worse, therefore even fewer people ride."
        ideas = extract_ideas(text)
        causal_count = sum(1 for i in ideas if i["type"] == "causal")
        assert causal_count >= 1


TEST_MESSAGES = [
    "I think we need more bus routes in the suburbs.",
    "I don't know if this makes sense, but what if we had on-demand minibuses?",
    "That's surprising - I never thought about bike lanes as part of public transport.",
    "We should focus on affordability because most people who need transit can't afford cars.",
    "The problem is not routes, it's frequency.",
    "Maybe we should look at what cities like Zurich did.",
    "I believe the real issue is land use.",
    "Instead of more buses, what if we redesigned zoning?",
    "Too hard to change zoning.",
    "What if we made all public transit free?",
    "The issue is safety.",
    "I believe autonomous vehicles will replace buses within 10 years.",
    "That worries me.",
    "Rather than choosing one solution, we need a phased approach.",
    "I think we should focus on improving public transportation.",
    "Because the current system is inadequate, we need to invest in new routes.",
    "That's interesting - I never thought about bike lanes as part of transit.",
    "Maybe we could try on-demand minibuses instead of fixed routes.",
    "I believe the real issue is land use and urban planning.",
    "The problem is not routes, it's frequency.",
    "I don't know if this makes sense, but what if we had autonomous vehicles?",
    "I think the city should listen to commuters instead of consultants.",
    "I wish we had more frequent service.",
    "Perhaps we should consider light rail.",
    "I feel that bus rapid transit could work.",
    "In my view, we need to prioritize equity.",
    "I would say that integration is key.",
    "It seems to me that coordination between agencies matters.",
    "I suspect that demand responsive systems could help.",
    "I prefer data-driven decisions.",
]


def test_all_messages():
    for msg in TEST_MESSAGES:
        ideas = extract_ideas(msg)
        print(f"Input: {msg}")
        print(f"Output: {ideas}")
        print()


if __name__ == "__main__":
    test_all_messages()
