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
