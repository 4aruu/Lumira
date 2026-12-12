# Module contracts: `backend/rag/`

Internal interfaces the routes and `bot.py` depend on. Signatures are the contract; bodies are
for the tasks.

```python
# rag/parse.py  (US-001)
@dataclass(frozen=True)
class Passage: section: str; page_start: int; page_end: int; lines: list[tuple[int, str]]
class Unreadable(Exception): ...                 # message is shown to the exhibitor
def parse_pdf(path: Path) -> tuple[str, list[Passage]]   # (title, passages); raises Unreadable

# rag/store.py  (US-001)
def active_document(project: str) -> Document | None
def lines_of(project: str) -> list[tuple[int, str]]      # whole active PDF, for "fits whole";
                                                          # no active document yet → in-memory parse of the file (research R9)
def vectors(project: str) -> tuple[np.ndarray, list[int]]  # cached per (project, document_id)
def forget(project: str) -> None                          # drop cached vectors

# rag/index.py  (US-001)
def index_pdf(path: Path) -> IndexResult                  # no-op if sha256 unchanged; atomic swap
def remove(project: str) -> None                          # documents, passages, vectors, cache
def sync_all(dataset_dir: Path) -> None                   # startup: clean `building`, index new/changed, drop missing

# rag/search.py  (US-002)
@dataclass(frozen=True)
class Hit: passage_id: int; project: str; score: float; keyword: bool; cosine: float
def search(question: str, projects: Sequence[str], k: int = 8) -> list[Hit]   # RRF k=60
def route_projects(question: str, current: str | None, allowed: Callable[[str], bool]) -> list[str]
def relevant(hits: list[Hit]) -> bool                     # the gate (FR-018)

# rag/agent.py  (US-003)
@dataclass(frozen=True)
class Reply: text: str; pages: list[int]; project: str | None; checked: bool
def answer(question: str, project: str | None, turns: list[tuple[str, str]],
           allowed: Callable[[str], bool], trace: Trace) -> Reply | Refusal

# rag/cache.py  (US-004)
def get(project: str, document_id: int, question: str) -> Reply | None
def put(project: str, document_id: int, question: str, reply: Reply) -> None
def evict(project: str) -> None
def prepare(project: str) -> None                         # suggested questions, background

# rag/trace.py  (US-005)
class Trace:                                              # context manager; writes one row on exit
    def step(self, name: str) -> ContextManager[None]
def unanswered(project: str, limit: int = 100) -> list[dict]
def recent(project: str, limit: int = 50) -> list[dict]
def clear() -> None
```

`bot.py` keeps `ask_lumira(message, project, session_id) -> Iterator[str]` and its per-visitor
memory; it becomes the doorway that calls `rag.agent.answer` and personality for wording, and
yields the `SOURCES_METADATA:` trailer for checked answers.
