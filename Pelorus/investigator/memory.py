import chromadb
from uuid import uuid4
import time
import logging
import hashlib
from pathlib import Path
from sentence_transformers import SentenceTransformer
from config.agent_config import (CHROMA_PATH, EMBEDDING_MODEL, 
                                 DEVICE, EMBEDDING_MAX_SEQ_LENGTH,
                                 MEMORY_MAX_TEXT_CHARS, MEMORY_MAX_DISTANCE,
                                 HF_TOKEN)

logger = logging.getLogger(__name__)


# Vector Memory for our agent
class Memory:

    # Memory config for all 3 models
    MODELS =  MODELS = {
        # Lightweight general-purpose model
        "all-minilm-l6-v2": {
            "id": "sentence-transformers/all-MiniLM-L6-v2",
            "collection_name": "pelorus_memory",
            "max_length": 256,
            "remote_code": False,
            "query_prefix": "",
        },

        "sentence-transformers/all-minilm-l6-v2": {
            "id": "sentence-transformers/all-MiniLM-L6-v2",
            "collection_name": "pelorus_memory",
            "max_length": 256,
            "remote_code": False,
            "query_prefix": "",
        },

        # BGE general-purpose embeddings
        "baai/bge-base-en-v1.5": {
            "id": "BAAI/bge-base-en-v1.5",
            "collection_name": "pelorus_memory_bge",
            "max_length": 512,
            "remote_code": False,
            "query_prefix": (
                "Represent this sentence for searching relevant passages: "
            ),
        },

        # Lightweight code retrieval embeddings
        "f4roukb/denserepr-code-48m-en-v1.2-matryoshka": {
            "id": "f4roukb/denserepr-code-48M-EN-v1.2-matryoshka",
            "collection_name": "pelorus_memory_denserepr",
            "max_length": 8192,
            "remote_code": False,
            "query_prefix": "",
        },
    }

    def __init__(self):
        config = self.MODELS.get(EMBEDDING_MODEL.lower())
        if not config:
            raise ValueError(f"Unsupported embedding model: {EMBEDDING_MODEL}")

        CHROMA_PATH.mkdir(parents=True, exist_ok=True)
        
        self.model_name = config["id"]
        self.model = SentenceTransformer(self.model_name,
                                         device=DEVICE,
                                         trust_remote_code=config["remote_code"],
                                         token=HF_TOKEN or None)
        
        requested_length = int(EMBEDDING_MAX_SEQ_LENGTH)
        if requested_length < 1:
            raise ValueError("EMBEDDING_MAX_SEQ_LENGTH must be positive.")
        
        self.model.max_seq_length = min(requested_length, config["max_length"])
        self.collection_name = config["collection_name"]
        self.query_prefix = config["query_prefix"]

        self.max_chars = MEMORY_MAX_TEXT_CHARS
        self.max_distance = MEMORY_MAX_DISTANCE

        self.client = chromadb.PersistentClient(path=str(CHROMA_PATH))

        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"}
        )
        logger.info("ChromaDB memory initialized: %s | Records: %s", self.model_name, self.collection.count())

    def _encode(self, text, is_query=False):
        """Embeddings"""
        if is_query:
            text = self.query_prefix
        vector = self.model.encode([text], convert_to_numpy=True, 
                                   normalize_embeddings=True, 
                                   show_progress_bar=False)[0]
        return vector.tolist()

    def _store(self, repo_path, tool_name, text, file_path, record_type="raw_observation", title="", source_key=None):
        """record storing"""
        if not text or not str(text).strip():
            return None

        repo_path = str(Path(repo_path).resolve())
        file_path = str(file_path or "").replace("\\", "/")
        text = str(text)[:self.max_chars]

        # adding identities to prevent any duplicate record keeping
        if source_key:
            identity = str(source_key)
        elif title:
            identity = f"title:{title.casefold()}"
        elif file_path:
            identity = f"file:{file_path}"
        else:
            identity = hashlib.sha256(text.encode("utf-8")).hexdigest()

        raw_id = f"{repo_path}\0{record_type}\0{tool_name}\0{identity}"
        mem_id = hashlib.sha256(raw_id.encode("utf-8")).hexdigest()
        document = (
            f"Type: {record_type}\n"
            f"Tool: {tool_name}\n"
            f"Title: {title}\n"
            f"File: {file_path}\n\n"
            f"{text}"
        )

        self.collection.upsert(ids=[mem_id], 
                               documents=document, 
                               embeddings=[self._encode(document)],
                               metadatas=[{
                                   "repo_path": repo_path,
                                   "tool_name": tool_name,
                                   "file_path": file_path,
                                   "record_type": record_type,
                                   "title": title,
                                   "updated_at": time.time(),
                               }])
        return mem_id


    def add_observation(self, repo_path, tool_name, text, file_path="", source_key=None):
        if not text or not text.strip():
            return

        return self._store(repo_path=repo_path, tool_name=tool_name,
                           text=text, file_path=file_path,
                           record_type="raw_observation",
                           source_key=source_key)

    def add_insight(self, repo_path, text, title, file_path=""):
        """
        This function allows the agent to remember important stuffs about the repo
        and don't have to use tools againg and again, and increase api cost
        """
        if not title or not title.strip():
            raise ValueError("Insight title is required.")
        return self._store(repo_path, "agent_insight", text, 
                           file_path=file_path,
                           record_type="insight",
                           title=title.strip())

    def glob_search(self, repo_path, query, limit=3, record_type=None):
        if record_type not in ("raw_observation", "insight", None):
            raise ValueError("Invalid memory record type")

        count = self.collection.count()
        if count == 0:
            return []

        repo_path = str(Path(repo_path).resolve())
        limit = max(1, min(int(limit), 10))

        where = {"repo_path": repo_path}

        # Filter insights directly.
        if record_type == "insight":
            where = {"$and": [                
                {"repo_path": repo_path},
                {"record_type": "insight"}
            ]}

        fetch_limit = min(count, limit * 4 if record_type == "raw_observation" else limit)

        result = self.collection.query(query_embeddings=[self._encode(query, is_query=True)],
                                       n_results=fetch_limit,
                                       where=where,
                                       include=["documents", "metadatas", "distances"])

        documents = result["documents"][0] or []
        metadatas = result["metadatas"][0] or []
        distances = result["distances"][0] or []

        matches = []

        for doc, metadata, distance in zip(documents,metadatas, distances):
            metadata = metadata or {}

            # old records are considered raw observations
            actual_type = metadata.get("record_type","raw_observation")
            if record_type and actual_type != record_type:
                continue

            distance = float(distance)

            if distance > self.max_distance:
                continue

            matches.append({
                "content": str(doc)[:1200],
                "tool": metadata.get("tool_name", "unknown"),
                "file": metadata.get("file_path", ""),
                "title": metadata.get("title", ""),
                "record_type": actual_type,
                "distance": distance})

            if len(matches) >= limit:
                break

        return matches

    def search_observations(self, repo_path, query, limit=3):
        return self.glob_search(repo_path, query, limit, record_type="raw_observation")

    def search_insights(self, repo_path, query, limit=3):
        return self.glob_search(repo_path, query, limit, record_type="insight")

    def clear_memory(self, repo_path):
        repo_path = str(Path(repo_path).resolve())
        existing = self.client.list_collections()
        names = {item if isinstance(item, str) else item.name for item in existing}

        known = {config["collection_name"] for config in self.MODELS.values()}

        total_deleted = 0
        for name in known & names:
            collection = self.client.get_collection(name)
            result = collection.get(where={"repo_path": repo_path}, include=[])

            ids = result.get("ids", [])

            if ids:
                collection.delete(ids=ids)
                total_deleted += len(ids)

            remaining = collection.get(where={"repo_path": repo_path}, include=[])

            if remaining.get("ids"):
                raise RuntimeError(f"Memory deletion incomplete in {name}.")

        logger.info("Deleted %s memory records for %s", total_deleted, repo_path)

        return total_deleted

    def del_investigation_mem(self, repo_path):
        return self.clear_memory(repo_path)




