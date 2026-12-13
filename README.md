# Redis job queue with Flask and a worker

[← Back to all guides: It Works On My Container](https://github.com/7thQuark/it-works-on-my-container)

Build a small job queue: a web container accepts jobs (square a number), a separate worker container picks them up from Redis and processes them slowly. Plain `redis-py` lists and hashes, no RQ or Celery. Docker runs everything, so you only need Docker installed.

**You'll end up with:**

```
redis-job-queue/
├── web.py               # Flask API: enqueue jobs, check status
├── worker.py            # pops jobs from Redis and processes them
├── requirements.txt     # Python packages
├── Dockerfile           # one image, used by web and worker
├── docker-compose.yml   # runs redis + web + worker
└── .gitignore
```

## 1. Make the project folder

```bash
mkdir redis-job-queue && cd redis-job-queue
```

## 2. Python packages

Flask is the web framework, gunicorn serves it, redis is the Redis client.

Copy into **`requirements.txt`**:

```
flask
gunicorn
redis
```

## 3. The web API

Each job is a Redis **hash** (`job:<id>`: status, input, result). The job id is also pushed onto a Redis **list** called `queue`, which is the waiting line.

Copy into **`web.py`**:

```python
import os
import uuid

import redis
from flask import Flask, jsonify, request

app = Flask(__name__)
r = redis.Redis(host=os.environ.get("REDIS_HOST", "redis"), decode_responses=True)


@app.route("/jobs", methods=["POST"])
def enqueue():
    data = request.get_json(silent=True) or {}
    n = data.get("n")
    if not isinstance(n, int):
        return jsonify({"error": "n must be an integer"}), 400
    job_id = uuid.uuid4().hex[:8]
    r.hset(f"job:{job_id}", mapping={"status": "queued", "n": n})  # the job's record
    r.lpush("queue", job_id)                                       # the waiting line
    return jsonify({"id": job_id, "status": "queued"}), 202


@app.route("/jobs/<job_id>")
def status(job_id):
    job = r.hgetall(f"job:{job_id}")
    if not job:
        return jsonify({"error": "no such job"}), 404
    return jsonify({"id": job_id, **job})
```

| Route | Does |
|---|---|
| `POST /jobs` | Enqueue a job: `{"n": 12}`. Returns its id |
| `GET /jobs/<id>` | Status (`queued`, `running`, `done`) and `result` when done |

## 4. The worker

Loops forever: `BRPOP` waits for a job id on the list, marks the job `running`, sleeps 5 seconds (pretend work), then stores the square and marks it `done`.

Copy into **`worker.py`**:

```python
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
```

## 5. The Dockerfile

One image holds both scripts. Web runs the default command; the worker overrides it in Compose.

Copy into **`Dockerfile`**:

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY web.py worker.py .
EXPOSE 8000
CMD ["gunicorn", "-b", "0.0.0.0:8000", "web:app"]
```

## 6. Docker Compose

Runs three containers: `redis`, `web` (on port **8005**) and `worker`. Redis is not published; only the other containers can reach it.

Copy into **`docker-compose.yml`**:

```yaml
services:
  redis:
    image: redis:7

  web:
    build: .
    ports:
      - "8005:8000"
    depends_on:
      - redis

  worker:
    build: .
    command: ["python", "worker.py"]
    depends_on:
      - redis
```

Keep build junk out of git. Copy into **`.gitignore`**:

```
__pycache__/
```

## 7. Run it

```bash
docker compose up --build
```

Wait for `worker ready`, then the API is on <http://localhost:8005>.

## 8. Try it

```bash
# enqueue two jobs and keep their ids
ID1=$(curl -s -X POST localhost:8005/jobs -H "Content-Type: application/json" -d '{"n":12}' | sed -E 's/.*"id":"([^"]+)".*/\1/')
ID2=$(curl -s -X POST localhost:8005/jobs -H "Content-Type: application/json" -d '{"n":7}' | sed -E 's/.*"id":"([^"]+)".*/\1/')

# right away: job 1 is "running", job 2 is "queued" (the worker does one at a time)
curl -s localhost:8005/jobs/$ID1
curl -s localhost:8005/jobs/$ID2

# wait 11 seconds: both "done", results "144" and "49"
sleep 11; curl -s localhost:8005/jobs/$ID1; curl -s localhost:8005/jobs/$ID2
```

The worker's log shows `job <id>: 12^2 = 144`.

## Stop and clean up

| Command | Does |
|---|---|
| `Ctrl+C` | Stop |
| `docker compose down` | Remove containers (Redis data is not persisted) |
