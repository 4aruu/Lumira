import os
import shutil
from langchain_community.document_loaders import PyPDFLoader
# CHANGE: Switched from SemanticChunker to Recursive for reliable large chunks
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings.fastembed import FastEmbedEmbeddings
from langchain_chroma import Chroma

from services.chroma import chroma_settings

# Configuration
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chroma_db")


def ingest_document(file_path: str):
    print(f"🔄 Starting ingestion for: {file_path}")

    try:
        # 1. Load PDF
        loader = PyPDFLoader(file_path)
        documents = loader.load()
        if not documents:
            return False

        # 2. Initialize Fast Embeddings
        embeddings = FastEmbedEmbeddings(model_name="BAAI/bge-small-en-v1.5")

        print("🧠 Splitting text (Fine-Grained Mode)...")

        # 3. UPDATED: smaller chunks for sharper per-fact retrieval.
        # chunk_size=900 keeps each chunk close to one topic/idea instead of
        # averaging several unrelated sentences into one embedding.
        # Broad questions (summary/comparison) still work because bot.py now
        # pulls in MORE of these smaller chunks and uses a larger context
        # budget for those modes, instead of relying on one giant chunk.
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=900,
            chunk_overlap=150
        )

        chunks = text_splitter.split_documents(documents)

        # 🔍 DEBUG: See exactly how many chunks were created
        print(f"📄 SPLITTING REPORT: Created {len(chunks)} chunks from {os.path.basename(file_path)}")

        # 4. Add to Vector Store
        # Note: We append to the existing DB, we don't overwrite it
        vector_store = Chroma(
            persist_directory=DB_PATH,
            embedding_function=embeddings,
            client_settings=chroma_settings(),
        )
        vector_store.add_documents(chunks)

        print(f"✅ Successfully ingested {file_path}")
        return True

    except Exception as e:
        print(f"❌ Ingestion failed: {str(e)}")
        return False