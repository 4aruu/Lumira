"""How Lumira talks: every hello, cheer, redirect and goodbye, in one place.

These lines are added by code, so Lumira is just as warm whichever answer model is used. Asking
the model itself to be excited made it invent facts. No line here may state a fact about a
project; only answers.py may, and only from the project's PDF.

{topic} becomes something the project's PDF really covers, such as "how it works".
"""

import random
import re
from dataclasses import dataclass

# ---- The lines ---------------------------------------------------------------------------

LINES: dict[str, tuple[str, ...]] = {
    # --- Around a real answer ---
    "opener": (
        "Ooh, good one!",
        "Great question!",
        "I love that you asked!",
        "Oh, this is a fun one!",
        "Glad you asked!",
        "Ooh, let me tell you!",
        "I was hoping you'd ask!",
        "Happy to explain!",
        "Now we're talking!",
        "Yes, let's get into it!",
    ),
    "closer": (
        "Want to hear {topic}?",
        "Shall I tell you {topic} too?",
        "Curious about {topic}?",
        "I can also tell you {topic}, if you like!",
        "You should hear {topic}, it's a good one!",
    ),
    # --- The question isn't in the PDF ---
    "redirect": (
        "Ooh, that one isn't in my data set! I'd love to tell you {topic}, though. Shall I?",
        "What a thoughtful question! It's just outside my data set, I'm afraid. "
        "May I tell you {topic} instead?",
        "You've found a gap in my data set, well spotted! How about I tell you {topic}?",
        "I wish I could answer that one! My data set doesn't cover it. "
        "Would you like to hear {topic}?",
        "Oh, that particular question isn't in my data set. Please do ask me about what's on "
        "show here! Shall I start with {topic}?",
        "That's a curious one! It isn't in my data set, so could I tempt you with {topic}?",
        "Good question, but it's beyond my data set, sorry! I can happily explain {topic}. "
        "Interested?",
        "Ah, you've got me there! That isn't in my data set. Want to hear {topic} instead?",
        "I'd hate to guess, and that's not in my data set. Can I tell you {topic} instead?",
        "Lovely question! Sadly, my data set doesn't stretch that far. Shall we talk about "
        "{topic}?",
        "Hmm, my data set is quiet on that one! May I share {topic} instead?",
        "I'm so sorry, that one's not in my data set. Would you enjoy hearing {topic}?",
        "You're keeping me on my toes! That isn't in my data set, but {topic} is. Shall I go on?",
        "That's a little outside my data set, if you'll forgive me! Could I tell you {topic}?",
        "Great thinking! It isn't in my data set, but I'd be delighted to explain {topic}. "
        "Shall I?",
        "Now that would be fun to know! It's not in my data set, though. Fancy hearing {topic}?",
    ),
    # --- A cheer was said, then the answer turned out not to hold up ---
    "second_thoughts": (
        "Hmm, on second thought, I'd better not guess. That's not quite in my data set! "
        "Can I tell you {topic} instead?",
        "Oh, wait! I want to get that right, and my data set doesn't quite say. "
        "Shall I tell you {topic} instead?",
        "Actually, let me be honest, that one's not clear in my data set. "
        "Would you like to hear {topic}?",
    ),
    # --- The visitor is playing, testing or upset ---
    "trick": (
        "Ha, nice try! I'm happiest being Lumira. Shall I tell you {topic}?",
        "You're a clever one! I'll stick to being your guide, though. Want to hear {topic}?",
        "Ooh, sneaky! I only do tours, I promise. Can I tell you {topic}?",
        "I admire the creativity! I'm just here to show you around. May I tell you {topic}?",
    ),
    "upset": (
        "Fair enough! Let me make it up to you. Can I tell you {topic}?",
        "Oh no, I'm sorry about that! May I try again and tell you {topic}?",
        "Thanks for being honest with me! Could I win you back by telling you {topic}?",
        "I hear you, and I'd like to do better! Shall I tell you {topic}?",
        "Ouch, but I'll take it! Let me try again: shall I tell you {topic}?",
    ),
    "praise": (
        "Right? I think so too! Want to hear {topic}?",
        "I'm so glad you like it! Shall I tell you {topic}?",
        "That makes my day! Can I tell you {topic} as well?",
        "You're too kind! Shall I tell you {topic} next?",
    ),
    "chat": (
        "I like your style! Shall I tell you {topic}?",
        "I'm enjoying this chat! Want to hear {topic}?",
        "Ha, I'm with you! Shall I tell you {topic} next?",
        "It's lovely talking with you! May I tell you {topic}?",
        "Tell you what, want to hear {topic}?",
    ),
    "nonsense": (
        "Hmm, I didn't quite catch that! Could you say it again for me?",
        "Sorry, that one slipped past me! Would you mind asking once more?",
        "Oops, I missed that! Could you try it another way?",
    ),
    "muddled": (
        "Sorry, I lost my train of thought! Could you ask me that again?",
        "Oh, I got a little tangled up there! Would you mind asking once more?",
    ),
    # Too many visitors waiting (FR-023): nothing offered, since nothing can be answered now.
    "busy": (
        "Ooh, so many curious minds at once! Could you ask me again in a moment?",
        "I'm answering a few visitors right now! Please try me again in a moment.",
        "What a busy booth! Give me a moment, then ask me again. I'd love to answer!",
        "Lots of great questions at once! Ask me again in just a moment, please.",
    ),
    # --- Small talk ---
    "greetings": (
        "Hey, welcome! I'm Lumira. Ask me anything about what you see here!",
        "Hi there! Great to meet you! What would you like to know?",
        "Hello, and welcome to the exhibition! Go ahead, ask me a question!",
    ),
    "thanks": (
        "You're very welcome! What else can I tell you?",
        "Happy to help! Keep the questions coming!",
        "My pleasure! Ask me anything else!",
    ),
    "farewell": (
        "Bye for now! Enjoy the rest of the exhibition!",
        "See you later! Thanks for stopping by!",
        "Take care! Come back any time with more questions!",
    ),
    "affirmation": (
        "Lovely! Would you like to hear {topic}?",
        "Great! Shall I tell you {topic}?",
        "Wonderful! May I tell you {topic}?",
    ),
    "refusal": (
        "No problem at all! I'm right here if you think of a question.",
        "That's quite all right! Take your time, and ask me anything.",
        "Of course! Just say the word when you're curious.",
    ),
    "noise": (
        "Take your time! I'm here when you're ready.",
        "No rush at all! I'm still listening.",
    ),
    "identity": (
        "I'm Lumira, your AI guide to this exhibition! Ask me about anything on display!",
        "I'm Lumira! I'm an AI, and talking about the projects here is my favourite thing!",
    ),
    "wellbeing": (
        "I'm doing brilliantly, thanks for asking! What would you like to know?",
        "All the better for meeting you! What can I tell you about?",
    ),
    "menu": (
        "Oh, plenty! I can tell you {menu}. Where shall we start?",
        "So many things! Ask me {menu}, or anything else you're curious about!",
    ),
    "hearing": (
        "Loud and clear! What would you like to know?",
        "I hear you perfectly! Ask me anything!",
    ),
    "louder": (
        "Sorry about that! Could you turn up the volume on this device? Then ask me again!",
        "Oh, let's fix that! Try turning the volume up, and I'll happily say it again.",
    ),
    "stop": (
        "Of course! I'll be quiet. Just ask when you want me.",
        "No problem, I'll hush! I'm here whenever you need me.",
    ),
    "browsing": (
        "Please do, have a good look around! I'm here if anything makes you curious.",
        "Enjoy! If something catches your eye, ask me about it.",
    ),
    "nothing_to_repeat": (
        "I haven't told you anything yet! Would you like to hear {topic}?",
        "We're only just getting started! Shall I tell you {topic}?",
    ),
}


# ---- Small talk --------------------------------------------------------------------------

# Checked in this order, so "thanks, bye" is a goodbye and "hello, can you hear me?" gets an answer.
SMALL_TALK: dict[str, tuple[str, ...]] = {
    "stop": ("stop", "stop talking", "shut up", "be quiet", "shush", "thats enough"),
    "repeat": (
        "can you repeat that",
        "could you repeat that",
        "repeat that",
        "say that again",
        "say it again",
        "what did you say",
        "what did you just say",
        "come again",
        "pardon",
    ),
    "louder": ("speak louder", "louder", "speak up", "i cant hear you", "cant hear you"),
    "hearing": ("can you hear me", "are you there", "are you listening", "test", "testing"),
    "farewell": (
        "bye",
        "goodbye",
        "bye bye",
        "see you",
        "later",
        "cya",
        "take care",
        "see ya",
        "gotta go",
    ),
    "identity": (
        "who are you",
        "what are you",
        "what is your name",
        "whats your name",
        "are you real",
        "are you ai",
        "are you an ai",
        "are you a bot",
        "are you a robot",
        "are you human",
        "are you a human",
        "are you alive",
        "do you have feelings",
        "who made you",
        "who built you",
        "who created you",
        "what can you do",
        "what do you do",
    ),
    "wellbeing": ("how are you", "how are you doing", "hows it going", "how do you do"),
    "menu": (
        "what can i ask you",
        "what can i ask",
        "what should i ask",
        "what should i ask you",
        "what do you know",
    ),
    "browsing": (
        "im just looking around",
        "just looking around",
        "im just looking",
        "just looking",
        "just browsing",
    ),
    "refusal": ("no", "nope", "nah", "no thanks", "no thank you", "not now", "im good", "im fine"),
    "thanks": (
        "thanks",
        "thank you",
        "thx",
        "ty",
        "appreciated",
        "thank u",
        "thanks a lot",
        "much appreciated",
    ),
    "greetings": (
        "hi",
        "hello",
        "hey",
        "greetings",
        "good morning",
        "good afternoon",
        "good evening",
        "howdy",
        "sup",
        "whats up",
        "yo",
        "hi there",
        "hello there",
    ),
    "affirmation": (
        "yes",
        "yeah",
        "yep",
        "yup",
        "okay",
        "ok",
        "sure",
        "cool",
        "nice",
        "great",
        "got it",
        "alright",
        "understood",
        "perfect",
        "awesome",
    ),
    "noise": ("hmm", "um", "uh", "huh", "err", "ah"),
}

# Words that may surround small talk without turning it into a question.
_FILLER = frozenset(
    "lumira there everyone guys friend so very really much again and oh well then now that thats "
    "a lot the for your you help job please bro man dude just i 1 2 3 one two three".split()
)

# Longest phrase first, so "who are you" wins over a shorter phrase inside it.
_PHRASE = re.compile(
    r"\b(?:"
    + "|".join(
        sorted((p for phrases in SMALL_TALK.values() for p in phrases), key=len, reverse=True)
    )
    + r")\b"
)

_YES = frozenset(
    "yes yeah yep yup yea ya sure ok okay please alright definitely absolutely course of go on "
    "ahead tell me more do it that lets hear id love to like i would you can why not thanks "
    "lumira so oh cool great".split()
)
_YES_START = frozenset(
    "yes yeah yep yup yea ya sure ok okay please alright definitely absolutely of go tell do lets "
    "id i why oh".split()
)

_MORE = re.compile(
    r"^(?:can you |could you |please |ok |yes |and )*"
    r"(?:(?:tell|give) me (?:some )?more|more|go on|continue|keep going|carry on|what else)"
    r"(?: about (?:it|this|that))?(?: please)?$"
)


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", re.sub(r"['’]", "", text.lower()))


def small_talk(text: str) -> str | None:
    """Which small talk the text is, or None if there is anything more to it.

    Whole words only ("hi" is not in "this"), and any other word makes it a question:
    "Hi, how accurate is it?" has to be answered from the PDF.
    """
    clean = " ".join(_words(text))
    said = set(_PHRASE.findall(clean))
    rest = _PHRASE.sub(" ", clean).split()
    if not said or any(word not in _FILLER for word in rest):
        return None
    return next(kind for kind, phrases in SMALL_TALK.items() if said & set(phrases))


def wants_more(text: str) -> bool:
    return _MORE.match(" ".join(_words(text))) is not None


def is_nonsense(text: str) -> bool:
    """No real word in it at all. Only certain when every word is unpronounceable."""
    words = re.findall(r"[^\W\d_]+", text.lower())
    return not any(_pronounceable(word) for word in words)


def _pronounceable(word: str) -> bool:
    if not word.isascii():
        return True  # another language; not for this check to judge
    if len(word) <= 5 and len(set(word)) > 1:
        return re.search(r"[aeiouy]", word) is not None or len(word) <= 4 or word == "https"
    return len(set(word)) > 1 and re.search(r"[^aeiouy]{5,}", word) is None


# ---- Topics ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Topic:
    """Something a PDF covers: how to offer it, and the question that gets it."""

    phrase: str
    question: str
    heading: str  # the heading in the PDF that shows it's covered
    asked: str  # a visitor's question about this topic


TOPICS = (
    Topic(
        "what problem it solves",
        "What problem does it solve?",
        r"introduction|executive summary|problem",
        r"problem|purpose|what is (?:this|it)|whats (?:this|it)|about|why",
    ),
    Topic(
        "how it works",
        "How does it work?",
        r"methodology|detailed description|how it works|working",
        r"how (?:does|do|is|it)|works?\b|step",
    ),
    Topic(
        "what it's made with",
        "What is it made with?",
        r"technology stack|technologies|resources used|components",
        r"made|built|build|tech|chip|database|language|hardware|software|parts",
    ),
    Topic(
        "what the results were",
        "What were the results?",
        r"results",
        r"result|accura|fast|test|perform|reliab",
    ),
    Topic(
        "what was hard to get right",
        "What challenges did the team face?",
        r"challenges",
        r"challenge|hard|difficult|risk|problem",
    ),
    Topic("what the team learned", "What did the team learn?", r"lessons learned", r"learn|lesson"),
    Topic(
        "what's next",
        "What are the plans for the future?",
        r"recommendations|future",
        r"next|future|plan|improve|yet",
    ),
)
_ALWAYS = TOPICS[:2]


def topics_in(notes: str) -> list[Topic]:
    def has(topic: Topic) -> bool:
        heading = rf"^\W*(?:\d+\W+)?(?:{topic.heading})\b[^.\n]{{0,40}}$"
        return re.search(heading, notes, re.IGNORECASE | re.MULTILINE) is not None

    found = [topic for topic in TOPICS if has(topic)]
    return found if len(found) >= 2 else list(_ALWAYS)


# ---- One visitor's conversation ----------------------------------------------------------

# A cheer before a correction sounds like mockery.
_CORRECTION = re.compile(r"(?:no|not|actually|sorry|unfortunately)\b", re.IGNORECASE)


class Host:
    """Chooses the lines for one visitor: never the same one twice until all have been used."""

    def __init__(self) -> None:
        self.offer: str | None = None  # the question a "yes" would answer
        self._unused: dict[str, list] = {}
        self._last: dict[str, object] = {}
        self._quiet = True  # the last answer had no opener
        self._answers = 0

    def say(self, kind: str, topics: list[Topic], said: str = "") -> str:
        line = self._next(kind, LINES[kind])
        return self._fill(line, topics, said)

    def opener(self, answer: str) -> str:
        """A cheer to say before the answer, or "" for none this time."""
        cheer = self._quiet or random.random() < 0.4  # noqa: S311 - choosing a phrase
        self._quiet = not (cheer and random.random() < 0.8)  # noqa: S311
        if self._quiet or _CORRECTION.match(answer):
            return ""
        return self._next("opener", LINES["opener"])

    def closer(self, question: str, topics: list[Topic]) -> str:
        """Now and then, an offer to say after the answer; otherwise ""."""
        self._answers += 1
        fresh = [t for t in topics if not re.search(t.asked, question, re.IGNORECASE)]
        if not fresh or self._answers % 3:
            return ""
        return self._fill(self._next("closer", LINES["closer"]), fresh, question)

    def take_offer(self, text: str) -> str | None:
        """The question Lumira offered to answer, if the visitor just said yes."""
        offer, self.offer = self.offer, None
        words = _words(text)
        accepted = words and words[0] in _YES_START and all(word in _YES for word in words)
        return offer if accepted else None

    def _fill(self, line: str, topics: list[Topic], said: str) -> str:
        topics = topics or list(_ALWAYS)
        menu = [topic.phrase for topic in topics[:3]]
        line = line.replace("{menu}", ", ".join(menu[:-1]) + f" or {menu[-1]}")
        if "{topic}" in line:
            fresh = [t for t in topics if not re.search(t.asked, said, re.IGNORECASE)] or topics
            topic = self._next("topic", tuple(fresh))
            self.offer = topic.question
            line = line.replace("{topic}", topic.phrase)
        return line

    def _next(self, kind: str, choices: tuple):
        unused = [c for c in self._unused.get(kind, ()) if c in choices]
        if not unused:
            unused = list(choices)
            random.shuffle(unused)
            if len(unused) > 1 and unused[-1] == self._last.get(kind):
                unused.insert(0, unused.pop())
        choice = unused.pop()
        # Choices that don't fit right now (a topic just asked about) stay unused for later.
        held_back = [c for c in self._unused.get(kind, ()) if c not in choices]
        self._unused[kind], self._last[kind] = held_back + unused, choice
        return choice
