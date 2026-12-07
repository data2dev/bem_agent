"""The number check on agent answers (validation/answer.py)."""

import json

from bem_agent.agent import Agent
from bem_agent.llm import LLMClient, LLMResponse, ToolCall, Usage
from bem_agent.tools import ToolContext
from bem_agent.validation.answer import question_sources, unverified_numbers

# Shaped like a parametric study result from the demo (30% WWR).
STUDY = json.dumps(
    {
        "cases": [
            {
                "label": "VAV / WWR 30%",
                "cooling_capacity_kw": 182.81,
                "cooling_capacity_tons": 52.0,
            },
            {
                "label": "PTHP / WWR 30%",
                "cooling_capacity_kw": 177.17,
                "cooling_capacity_tons": 50.4,
            },
        ],
        "comparisons": {"PTHP / WWR 30% vs VAV / WWR 30%": "-5.6 kW (-1.6 tons, -3.1%)"},
        "eui_kwh_m2": 190.2,
        "eui_kbtu_ft2": 60.3,
    }
)


def test_quoted_numbers_pass_at_the_answers_precision():
    answer = (
        "VAV needs 182.8 kW (52.0 tons), PTHP 177.2 kW (50.4 tons): about 3% smaller, "
        "1.6 tons less. EUI 60.3 kBtu/ft2."
    )
    assert unverified_numbers(answer, [STUDY]) == []


def test_numbers_the_model_computed_are_flagged():
    # Values the model computed itself, which don't match the reference values:
    # a 100x EUI conversion and a wrong delta.
    answer = "EUI is 6,985 kBtu/ft2, and PTHP needs ≈ 2.4 tons less (4.5% smaller)."
    assert unverified_numbers(answer, [STUDY]) == ["6,985", "2.4", "4.5"]


def test_known_limit_a_number_is_matched_anywhere_not_to_its_quantity():
    # "3 tons" is wrong (the result is 1.6 tons) but passes, because 3 matches the
    # -3.1% elsewhere in the result. The check catches invented numbers, not misplaced ones.
    assert unverified_numbers("PTHP needs about 3 tons less.", [STUDY]) == []


def test_counts_ids_years_and_units_are_not_numbers():
    answer = (
        "A 3-story office, 2 systems, study_20261201 in 2026; capacity in kBtu/ft2 and m2: "
        "182.8 kW."
    )
    assert unverified_numbers(answer, [STUDY]) == []


def test_question_inputs_and_their_area_conversion_count():
    q = "Compare VAV and PTHP for a 30,000 ft2 office at 30% and 50% WWR."
    answer = "For 30,000 ft2 (2,787 m2) at 30% and 50% window-to-wall ratio: 182.8 kW."
    assert unverified_numbers(answer, [STUDY, *question_sources(q)]) == []


class ScriptedClient(LLMClient):
    provider = "scripted"

    def __init__(self, responses):
        super().__init__("scripted-model", sleep=lambda s: None)
        self.responses = list(responses)

    def _chat(self, messages, tools, *, max_tokens, temperature):
        return self.responses.pop(0)


def _say(text):
    return LLMResponse(text=text, tool_calls=[], stop_reason="stop", usage=Usage(10, 5))


def test_agent_appends_a_note_for_unverified_numbers(tmp_path):
    call = ToolCall(id="c1", name="list_options", arguments={})
    client = ScriptedClient(
        [
            LLMResponse(text="", tool_calls=[call], stop_reason="tool_calls", usage=Usage(10, 5)),
            _say("Chicago is available, and its peak cooling is 999.9 kW."),
        ]
    )
    events = []
    agent = Agent(client, ToolContext(base_dir=tmp_path), on_event=lambda k, d: events.append(k))
    result = agent.run("Which cities can I use?")
    assert result.unverified_numbers == ["999.9"]
    assert result.answer.endswith("unverified: 999.9]")
    assert "unverified" in events
    assert result.to_dict()["unverified_numbers"] == ["999.9"]


def test_agent_answer_without_numbers_is_unchanged(tmp_path):
    client = ScriptedClient([_say("Which city should I use? Chicago or Washington DC?")])
    result = Agent(client, ToolContext(base_dir=tmp_path)).run("Simulate an office in Charlotte")
    assert result.unverified_numbers == []
    assert result.answer == "Which city should I use? Chicago or Washington DC?"
