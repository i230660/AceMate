from app.preprocessing.text_cleaner import clean_text, is_probable_heading


def test_rejoins_mid_sentence_line_wrap():
    raw = "Photosynthesis is the process by which green plants\nconvert light energy into chemical energy."
    cleaned = clean_text(raw)
    assert cleaned == (
        "Photosynthesis is the process by which green plants "
        "convert light energy into chemical energy."
    )


def test_collapses_excessive_whitespace():
    raw = "Water    boils   at  100 degrees Celsius."
    assert clean_text(raw) == "Water boils at 100 degrees Celsius."


def test_collapses_excessive_blank_lines_to_single_paragraph_break():
    raw = "First paragraph.\n\n\n\n\nSecond paragraph."
    cleaned = clean_text(raw)
    assert "\n\n\n" not in cleaned
    assert "First paragraph." in cleaned
    assert "Second paragraph." in cleaned


def test_rejoins_hyphenated_line_break_words():
    raw = "The process of photosynthe-\nsis occurs in chloroplasts."
    cleaned = clean_text(raw)
    assert "photosynthesis" in cleaned
    assert "photosynthe-" not in cleaned


def test_preserves_heading_as_its_own_line():
    raw = "THE RESPIRATORY SYSTEM\nThe respiratory system is responsible for breathing."
    cleaned = clean_text(raw)
    lines = [l for l in cleaned.split("\n") if l.strip()]
    assert lines[0] == "THE RESPIRATORY SYSTEM"
    assert lines[1].startswith("The respiratory system")


def test_empty_input_returns_empty_string():
    assert clean_text("") == ""
    assert clean_text("   \n\n  ") == ""


def test_does_not_alter_educational_wording():
    raw = "Chlorophyll absorbs sunlight and provides the energy required for the reaction."
    assert clean_text(raw) == raw


def test_preserves_fill_in_the_blank_marker():
    # A blank is part of what the task asks; removing it changes the meaning.
    raw = "When water falls from clouds to the ground, it is called __________."
    assert "__________" in clean_text(raw)


def test_drops_a_line_that_is_only_a_drawn_rule():
    raw = "Explain why clouds form.\n__________________________\nNext question."
    cleaned = clean_text(raw)
    assert "Explain why clouds form." in cleaned
    assert "Next question." in cleaned
    assert not any(
        set(line.strip()) <= {"_"} and line.strip() for line in cleaned.split("\n")
    )


def test_is_probable_heading_detects_all_caps_short_line():
    assert is_probable_heading("THE RESPIRATORY SYSTEM") is True


def test_is_probable_heading_rejects_normal_sentence():
    assert is_probable_heading("The respiratory system is responsible for breathing.") is False


def test_is_probable_heading_rejects_long_lines():
    long_caps = "THIS IS A VERY LONG LINE THAT LOOKS LIKE A HEADING BUT IS ACTUALLY TOO LONG TO BE ONE REALISTICALLY"
    assert is_probable_heading(long_caps) is False
