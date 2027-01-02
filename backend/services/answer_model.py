"""The Ollama model that writes Lumira's answers: which one, and keeping it loaded."""

import logging

import ollama

logger = logging.getLogger(__name__)

MODEL = "qwen3.5:4b"
# Room for a whole project PDF, the conversation and the answer. Every request must use the same
# size: a different one makes Ollama load the model again.
CONTEXT_TOKENS = 8192
# Loading takes several seconds, so one load at startup should cover a whole day at the booth.
KEEP_ALIVE = "24h"


def is_installed() -> bool:
    """Raises ConnectionError or httpx.HTTPError when Ollama can't be reached."""
    names = {model.model for model in ollama.Client(timeout=5).list().models}
    return bool(names & {MODEL, f"{MODEL}:latest"})


def load_answer_model() -> None:
    """Load the model before the first question. On failure the first question loads it instead."""
    try:
        # An empty prompt only loads the model.
        ollama.Client(timeout=120).generate(
            model=MODEL, keep_alive=KEEP_ALIVE, options={"num_ctx": CONTEXT_TOKENS}
        )
        logger.info("answer model ready", extra={"fields": {"model": MODEL}})
    except Exception:
        logger.exception("answer model failed to load; the first question will retry")


def answer_model_check() -> None:
    if not is_installed():
        raise RuntimeError(f"{MODEL} is not installed in Ollama")
