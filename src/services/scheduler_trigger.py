"""Authenticated Job Scheduler callback that launches isolated Horizon Jobs."""

import copy
import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from uuid import UUID

import httpx


def job_for_run(template: dict, run_id: str) -> dict:
    run_id = str(UUID(run_id))
    job = copy.deepcopy(template)
    job["metadata"] = {"name": f"horizon-{run_id}", "labels": {"app": "horizon-run"}}
    return job


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Request headers and credentials must never appear in logs.
        print(format % args, flush=True)

    def respond(self, status, message):
        body = json.dumps({"message": message}).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.respond(200 if self.path == "/health" else 404, "ready")

    def do_POST(self):
        if self.path != "/run":
            self.respond(404, "Not found")
            return
        key = os.environ["HORIZON_TRIGGER_KEY"]
        if not hmac.compare_digest(self.headers.get("X-Worker-Key", ""), key):
            self.respond(401, "Unauthorized")
            return
        try:
            template = json.loads(Path("/etc/horizon-job/job.json").read_text())
            job = job_for_run(template, self.headers.get("X-Scheduler-Run-Id", ""))
        except ValueError:
            self.respond(400, "Valid X-Scheduler-Run-Id UUID required")
            return
        token = Path("/var/run/secrets/kubernetes.io/serviceaccount/token").read_text()
        base = "https://kubernetes.default.svc/apis/batch/v1/namespaces/horizon/jobs"
        try:
            with httpx.Client(verify="/var/run/secrets/kubernetes.io/serviceaccount/ca.crt", headers={"Authorization": f"Bearer {token}"}, timeout=20) as client:
                existing = client.get(base + "/" + job["metadata"]["name"])
                if existing.status_code == 200:
                    self.respond(200, "Run already accepted")
                    return
                if existing.status_code != 404:
                    existing.raise_for_status()
                jobs = client.get(base, params={"labelSelector": "app=horizon-run"})
                jobs.raise_for_status()
                for running in jobs.json()["items"]:
                    terminal = any(c.get("type") in {"Complete", "Failed"} and c.get("status") == "True" for c in running.get("status", {}).get("conditions", []))
                    if not terminal:
                        self.respond(409, "Previous Horizon run is still active")
                        return
                result = client.post(base, json=job)
                if result.status_code == 409:
                    self.respond(200, "Run already accepted")
                    return
                result.raise_for_status()
                self.respond(202, job["metadata"]["name"])
        except httpx.HTTPError:
            self.respond(503, "Kubernetes launch failed")


def main():
    if len(os.environ.get("HORIZON_TRIGGER_KEY", "")) < 32:
        raise RuntimeError("A strong HORIZON_TRIGGER_KEY is required")
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()


if __name__ == "__main__":
    main()
