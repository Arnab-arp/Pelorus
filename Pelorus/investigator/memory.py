import chromadb
from uuid import uuid4
import time
import logging
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction as stef
# from investigator.p_utility import prints
from config.agent_config import CHROMA_PATH, EMBEDDING_MODEL, DEVICE

logger = logging.getLogger(__name__)


# Vector Memory for our agent
class Memory:
    def __init__(self):
        CHROMA_PATH.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(CHROMA_PATH))
        self.embedding_func = stef(model_name=EMBEDDING_MODEL, device=DEVICE)
        self.collection = self.client.get_or_create_collection(
            name="pelorus_memory",
            embedding_function=self.embedding_func,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info("ChromaDB memory initialized.")

    def add_observation(self, repo_path, tool_name, text, file_path=""):
        if not text or not text.strip():
            return

        text = text[:5000] # storing large contexts can lead to higher memory and token usage, so keeping it short
        self.collection.add(ids=[uuid4().hex],
                            documents=[text],
                            metadatas=[{
                                "repo_path": str(repo_path),
                                "tool_name": tool_name,
                                "file_path": file_path,
                                "created_at": float(time.time()),
                            }])

    def search(self, repo_path, query, limit=3):
        if self.collection.count() == 0:
            return []
        limit = max(1, min(int(limit), 10))
        res = self.collection.query(query_texts=[query], 
                                    n_results=limit,
                                    where={"repo_path": str(repo_path)})

        documents = res.get("documents", [[]])[0]
        metadatas = res.get("metadatas", [[]])[0]

        observations = []

        for doc, md in zip(documents, metadatas):
            observations.append({
                "content": doc[:900],
                "tool": md.get("tool_name", "unknown"),
                "file": md.get("file_path", ""),
            })
        
        return observations

    def clear_memory(self, repo_path):
        prev_items = self.collection.get(where={"repo_path": str(repo_path)}, include=[])
        count = len(prev_items["ids"])

        if count == 0:
            logger.info("Nothing to clear.")
            # prints("Nothing To Clear.", color="yellow", prefix="!")
            return
        self.collection.delete(where={"repo_path": str(repo_path)})

        logger.info("Cleared %s ChromaDB observations for %s", count, repo_path)

        remain_items = self.collection.get(where={"repo_path": str(repo_path)}, include=[])
        _remain = len(remain_items["ids"])

        if _remain > 0:
            logger.info("Failed to clear %s items.", _remain)
            # prints(f"Failed To Clear {_remain} Items.", prefix="x", color="red")
            return
        
        logger.info("Cleared %s items from memory", count)
        # prints(f"Cleared {count} Items From Repo Memory.", color="green")
        return

    def del_investigation_mem(self, repo_path):
        repo_path = str(repo_path)
        result = self.collection.get(where={"repo_path": repo_path}, include=[])
        count = len(result.get("ids", []))

        if count == 0:
            logger.info("No observations found for %s", repo_path)
            return

        self.collection.delete(where={"repo_path": repo_path})
        remaining = self.collection.get(where={"repo_path": repo_path}, include=[])
        remaining_count = len(remaining.get("ids", []))

        if remaining_count:
            raise RuntimeError(f"ChromaDB deletion incomplete: {remaining_count} observations remain for {repo_path}")

        logger.info("Deleted %s ChromaDB observations for %s", count, repo_path)
        return count

if __name__ == "__main__":
    mem = Memory()
    test_repo = "/tmp/test_pelorus_dummy"

    mem.clear_memory(test_repo)
    assert mem.search(test_repo, "database") == [], "Expected empty results initially"

    mem.add_observation(test_repo, "read_file", "   ")
    mem.add_observation(
        repo_path=test_repo,
        tool_name="read_file",
        text="JWT authentication middleware verifies bearer tokens using RS256 public keys.",
        file_path="src/auth/middleware.py",
    )
    mem.add_observation(
        repo_path=test_repo,
        tool_name="grep_search",
        text="PostgreSQL connection pool configured with max_connections=20 in database.py.",
        file_path="src/db/database.py",
    )
    mem.add_observation(
        repo_path="/tmp/other_repo",
        tool_name="read_file",
        text="Secret token logic in another repository.",
        file_path="other.py",
    )
    results = mem.search(test_repo, query="how are user tokens validated?", limit=2)
    print("\nSearch Results\n[")
    for r in results:
        print(r)
    print("]\n")

    assert len(results) == 2, f"Expected 2 results, got {len(results)}"
    assert results[0]["file"] == "src/auth/middleware.py", "Top hit should be the auth middleware"
    assert all(r["file"] != "other.py" for r in results), "Leaked data from another repo!"

    mem.clear_memory(test_repo)
    assert mem.search(test_repo, "tokens") == [], "Memory was not cleared properly"

    mem.clear_memory("/tmp/other_repo")

    mem.clear_memory(test_repo)
    print("\nAll tests passed")