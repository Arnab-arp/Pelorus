import redis
from redis import RedisError
import json
import hashlib

try:
    from config import _redis
    from p_utility import prints
except ImportError:
    from investigator.config import _redis
    from investigator.p_utility import prints


# Command for runninf redis on docker
# docker run -d --name redis-cache -p 127.0.0.1:6379:6379 redis

class ToolCache:
    # TTL defines, how much amount of time does the (tool) cache is held on to memory.
    TTL = {
            "git_status": 5,
            "git_diff": 10,
            "read_repo_file": 30,
            "search_repo": 30,
            "list_repo_files": 60,
            "git_log": 60,
    }
    def __init__(self):
        self.client = redis.Redis.from_url(
            url=_redis,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        try:
            self.client.ping()
        except RedisError as exep:
            raise RuntimeError(f"Redis is unavailable. Start redis first.") from exep

    def create_key(self, repo_path, arguments, tool_name):
        raw_data = json.dumps({
            "repo": str(repo_path),
            "tool": tool_name,
            "arguments": arguments,
        }, sort_keys=True).encode("utf-8")

        digest = hashlib.sha256(raw_data).hexdigest() 
        return f"pelorus:tool:{digest}"  # returns the key
    
    def set(self, key, value, tool_name):
            ttl = self.TTL.get(tool_name, 15)
            self.client.setex(key, ttl, value) # SET with EXpiration: saves the value in Redis with an expiration time
    
    def get(self, key):
        return self.client.get(key)

    def clear_all(self):
        keys = list(self.client.scan_iter("pelorus:tool:*"))
        if keys:
            self.client.delete(*keys)
            prints(f"{len(keys)} Keys Cleared.", color="green")
            return 1
        else:
            prints("No Keys To Clear", color="yellow", prefix="!")
            return 0

    def show_keys(self):
        keys = list(self.client.scan_iter("pelorus:tool:*"))
        for i in keys:
            prints(i, prefix="*")
        return
    
    def close(self):
        self.client.close()


if __name__ == "__main__":

    tc = ToolCache()
    for i in range(35):
        x = tc.create_key(
            repo_path=f"a/repo/path_{i}",
            arguments=f"arguments_{i}", 
            tool_name="git_log"
        )
        print("Key", x)
        tc.set(
            key=x,
            value="some cache here nothing to show",
            tool_name="git_log"
        )
        print("Value", tc.get(x))
    tc.show_keys()
    tc.clear_all()