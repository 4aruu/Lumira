"""Small talk gets a ready-made reply; every real question must reach the PDF."""

import pytest


@pytest.mark.parametrize(
    "question",
    [
        # "hi" inside another word
        "What is this?",
        "What is this project?",
        "Who built this?",
        "How does this work?",
        "Which chip is used?",
        "What sensor is this?",
        # other small talk inside another word
        "Is there a warranty?",  # ty
        "How is it measured?",  # sure
        "Is it supervised?",  # sup
        "Does it need cooling?",  # cool
        "Who are your users?",  # who are you
        # small talk next to a real question
        "Hi, how accurate is it?",
        "Thanks, who built it?",
        "Ok, what does it cost?",
        "What's up with the battery?",
        "What's cool about it?",
        "Is it ok in the rain?",
        "What can you do offline?",
    ],
)
def test_a_real_question_reaches_the_pdf(question):
    from bot import match_small_talk

    assert match_small_talk(question) is None


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("hi", "greetings"),
        ("Hi!", "greetings"),
        ("Hello there.", "greetings"),
        ("hey Lumira", "greetings"),
        ("Good morning, Lumira!", "greetings"),
        ("What's up?", "greetings"),
        ("What\u2019s up?", "greetings"),  # the curly apostrophe phones type
        ("Thanks!", "thanks"),
        ("thank you so much", "thanks"),
        ("Ok, thanks", "thanks"),
        ("Thanks for your help!", "thanks"),
        ("Bye!", "farewell"),
        ("ok", "affirmation"),
        ("That's cool!", "affirmation"),
        ("Hmm...", "noise"),
        ("Who are you?", "identity"),
        ("What can you do?", "identity"),
    ],
)
def test_small_talk_gets_a_ready_made_reply(text, kind):
    from bot import SMALL_TALK_REPLIES, match_small_talk

    assert match_small_talk(text) in SMALL_TALK_REPLIES[kind]


@pytest.mark.parametrize("text", ["", "   ", "?!", "Lumira", "so much"])
def test_text_with_no_small_talk_in_it_gets_no_reply(text):
    from bot import match_small_talk

    assert match_small_talk(text) is None
