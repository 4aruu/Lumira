"""How Lumira opens its Chroma database."""

from chromadb.config import Settings


def chroma_settings() -> Settings:
    """Use these everywhere: Chroma refuses to open one folder with different settings."""
    return Settings(anonymized_telemetry=False)  # no usage reports over the internet
