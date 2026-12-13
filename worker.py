import os
import time

import redis

r = redis.Redis(host=os.environ.get("REDIS_HOST", "redis"), decode_responses=True)
print("worker ready", flush=True)

while True:
    _, job_id = r.brpop("queue")          # blocks until a job arrives
    key = f"job:{job_id}"
    r.hset(key, "status", "running")
    n = int(r.hget(key, "n"))
    time.sleep(5)                         # pretend this is slow work
    r.hset(key, mapping={"status": "done", "result": n * n})
    print(f"job {job_id}: {n}^2 = {n * n}", flush=True)
