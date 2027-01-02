"""services.speech_text: what is said aloud. The text on screen is never changed."""

import pytest


@pytest.mark.parametrize(
    ("shown", "said"),
    [
        # whole numbers
        ("It has 4 layers.", "It has four layers."),
        ("It has 0 errors.", "It has zero errors."),
        ("It took 13 days.", "It took thirteen days."),
        ("About 21 people.", "About twenty-one people."),
        ("It costs 105 coins.", "It costs one hundred and five coins."),
        ("It covers 1,000 units.", "It covers one thousand units."),
        (
            "It covers 12,345 units.",
            "It covers twelve thousand three hundred and forty-five units.",
        ),
        ("Over 2,000,000 trees.", "Over two million trees."),
        # decimals
        ("It runs on 3.5 volts.", "It runs on three point five volts."),
        ("Only 0.05 remain.", "Only zero point zero five remain."),
        # years
        ("Built in 2024.", "Built in twenty twenty-four."),
        ("Built in 2005.", "Built in two thousand and five."),
        ("Built in 1999.", "Built in nineteen ninety-nine."),
        ("Built in 1900.", "Built in nineteen hundred."),
        # percent, money, temperature
        ("It is 95% accurate.", "It is ninety-five percent accurate."),
        ("It costs $50.", "It costs fifty dollars."),
        ("It costs $1.", "It costs one dollar."),
        ("It costs ₹1,500.", "It costs one thousand five hundred rupees."),
        ("Up to 40 °C.", "Up to forty degrees Celsius."),
        ("Up to 40°C.", "Up to forty degrees Celsius."),
        # units
        ("The range is 10 km.", "The range is ten kilometers."),
        ("It weighs 1 kg.", "It weighs one kilogram."),
        ("It uses 3.3V at 80mA.", "It uses three point three volts at eighty milliamps."),
        ("It runs at 240 MHz.", "It runs at two hundred and forty megahertz."),
        # ranges and times
        ("Between 10-20 sensors.", "Between ten to twenty sensors."),
        ("Between 10–20 sensors.", "Between ten to twenty sensors."),
        ("Open at 10:30.", "Open at ten thirty."),
        ("It can read -5 degrees.", "It can read minus five degrees."),
        # long digit strings are read digit by digit
        (
            "Call 9876543210123.",
            "Call nine eight seven six five four three two one zero one two three.",
        ),
        ("Code 007.", "Code zero zero seven."),
    ],
)
def test_numbers_are_said_as_words(shown, said):
    from services.speech_text import for_speech

    assert for_speech(shown) == said


@pytest.mark.parametrize(
    "text",
    [
        "It uses ESP32 chips and INMP441 microphones.",
        "A 3D model on a 4G network.",
        "The km marker and the V shape.",
        "TinyML is edge-based.",
    ],
)
def test_product_names_are_left_alone(text):
    from services.speech_text import for_speech

    assert for_speech(text) == text


@pytest.mark.parametrize(
    ("shown", "said"),
    [
        ("## Overview\nIt **works** well.", "Overview It works well."),
        ("- first\n- second", "first second"),
        ("1. first\n2. second", "first second"),
        ("See [the docs](https://x.example/a).", "See the docs."),
        ("Wait... what??", "Wait. what?"),
        ("It's fast, isn't it?", "It's fast, isn't it?"),
    ],
)
def test_formatting_is_not_read_out(shown, said):
    from services.speech_text import for_speech

    assert for_speech(shown) == said


@pytest.mark.parametrize("text", ["...", "!!!", "😀", "**", " - ", "💡 🔒"])
def test_nothing_sayable_is_silence(text):
    from services.speech_text import for_speech

    assert for_speech(text) == ""
