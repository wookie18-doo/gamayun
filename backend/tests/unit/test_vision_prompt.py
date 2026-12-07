from app.services.subjects.prompts import render_prompt


def test_the_vision_prompt_asks_for_semicolons_between_several_answers() -> None:
    """The checker splits answers on semicolons and line breaks only."""
    prompt = render_prompt(
        "vision_check.md.j2",
        tasks=[
            {
                "assignment_id": "a1",
                "number": 1,
                "subject": "math",
                "text": "Find all roots",
                "answer_format": "expression",
            }
        ],
    )

    assert "separated by semicolons" in prompt
    assert "never with commas" in prompt
