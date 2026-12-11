import chromadb
from uuid import uuid4
import time
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction as stef

try:
    from config import _chroma_path
    from p_utility import prints
except ImportError:
    from investigator.config import _chroma_path
    from investigator.p_utility import prints



# Vector Memory for our agent
class Memory:
    def __init__(self):
        self.client = chromadb.PersistentClient(path=_chroma_path)
        self.embedding_func = stef(model_name="all-MiniLM-L6-v2", device='cpu')
        self.collection = self.client.get_or_create_collection(
            name="pelorus_memory",
            embedding_function=self.embedding_func,
            metadata={"hnsw:space": "cosine"},
        )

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
        _len = len(prev_items["ids"])

        if _len == 0:
            prints("Nothing To Clear.", color="yellow", prefix="!")
            return
        self.collection.delete(where={"repo_path": str(repo_path)})

        remain_items = self.collection.get(where={"repo_path": str(repo_path)}, include=[])
        _remain = len(remain_items["ids"])

        if _remain > 0:
            prints(f"Failed To Clear {_remain} Items.", prefix="x", color="red")
            return
        else:
            prints(f"Cleared {_len} Items From Repo Memory.", color="green")
            return
        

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