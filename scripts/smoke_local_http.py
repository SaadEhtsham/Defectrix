"""Actual loopback HTTP with temporary Git/SQLite; no live Groq or remote collection."""
import argparse
from contextlib import ExitStack
import csv
from io import StringIO
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from threading import Thread
import time
from unittest.mock import patch

import httpx

PROJECT_DIR = Path(__file__).resolve().parents[1]


def wait_for(client, url, process=None):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            raise RuntimeError("Local frontend exited; check the frontend build and Node installation")
        try:
            response = client.get(url)
            if response.status_code == 200:
                return response
        except httpx.HTTPError:
            pass
        time.sleep(0.1)
    raise RuntimeError(f"Local server did not become ready: {url}")


def smoke():
    node = shutil.which("node")
    if not node or not (PROJECT_DIR / "frontend/dist/index.html").is_file():
        raise RuntimeError("Install local dependencies and run the frontend build first")
    with tempfile.TemporaryDirectory(prefix="sdp-http-smoke-") as directory, ExitStack() as stack:
        root = Path(directory)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            frontend_port = probe.getsockname()[1]
        frontend_url = f"http://127.0.0.1:{frontend_port}"
        os.environ.update(DATABASE_URL="", GROQ_ENABLE_LIVE="false", GROQ_API_KEY="",
            PREDICTION_MODEL_MODE="versioned", MAX_PREDICTION_WORKERS="1", MAX_SOURCE_FILES_PER_RUN="500",
            PREDICTION_HISTORY_DB_PATH=str(root / "history.db"), SDP_TEMP_REPO_DIR=str(root / "repos"),
            ALLOWED_ORIGINS=frontend_url)
        for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            os.environ[name] = "2"
        sys.path.insert(0, str(PROJECT_DIR))
        sys.path.insert(0, str(PROJECT_DIR / "backend"))
        from git import Actor, Repo
        import uvicorn
        from threadpoolctl import threadpool_limits
        import main

        fixture = root / "fixture"
        with Repo.init(fixture) as repo:
            actor = Actor("HTTP smoke fixture", "fixture@example.invalid")
            source = fixture / "calculate.py"
            source.write_text("def calculate(x):\n    return x\n", encoding="utf-8")
            repo.index.add(["calculate.py"])
            repo.index.commit("Initial fixture", author=actor, committer=actor,
                author_date="2020-01-01T00:00:00+0000", commit_date="2020-01-01T00:00:00+0000")
            source.write_text("def calculate(x):\n    if x > 0:\n        return x * 2\n    return 0\n", encoding="utf-8")
            repo.index.add(["calculate.py"])
            commit = repo.index.commit("Update fixture", author=actor, committer=actor,
                author_date="2020-02-01T00:00:00+0000", commit_date="2020-02-01T00:00:00+0000").hexsha

        def clone(*args, **kwargs):
            destination = root / "request-clone"
            shutil.copytree(fixture, destination)
            return str(destination)

        stack.enter_context(patch.object(main.pipeline.github_service, "clone_and_checkout", side_effect=clone))
        stack.enter_context(patch("services.github_service.urlopen", side_effect=AssertionError("Remote GitHub access forbidden")))
        stack.enter_context(threadpool_limits(limits=2))
        api_socket = socket.socket()
        api_socket.bind(("127.0.0.1", 0))
        api_socket.listen(128)
        api_url = f"http://127.0.0.1:{api_socket.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(main.app, log_level="error", lifespan="off"))
        thread = Thread(target=server.run, kwargs={"sockets": [api_socket]}, daemon=True)
        log = stack.enter_context((root / "frontend.log").open("w", encoding="utf-8"))
        frontend = subprocess.Popen([node, "node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1",
            "--port", str(frontend_port), "--strictPort"], cwd=PROJECT_DIR / "frontend",
            stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        thread.start()
        try:
            with httpx.Client(timeout=30, trust_env=False) as client:
                html = wait_for(client, frontend_url, frontend).text
                asset = re.search(r'<script[^>]+src="([^"]+)"', html)
                assert asset, "React entry script missing"
                javascript = client.get(frontend_url + asset.group(1))
                assert javascript.is_success and "javascript" in javascript.headers.get("content-type", "")
                health = wait_for(client, api_url + "/health").json()
                assert health["status"] == "ok" and health["active_model"]["model_id"] == "logistic_regression"
                options = client.options(api_url + "/predict", headers={"Origin": frontend_url,
                    "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
                assert options.status_code == 200 and options.headers["access-control-allow-origin"] == frontend_url
                assert client.get(api_url + "/quality-review/status").json()["groq_ready"] is False
                response = client.post(api_url + "/prediction-jobs", json={
                    "repo_url": "https://github.com/local/http-fixture", "commit_sha": commit})
                response.raise_for_status()
                identifier = response.json()["job_id"]
                main.prediction_jobs.jobs[identifier]["future"].result(timeout=30)
                job = client.get(api_url + f"/prediction-jobs/{identifier}").json()
                assert job["status"] == "completed", job.get("error")
                prediction = job["result"]
                assert prediction["results"][0]["shap_explanation"]["additivity_verified"]
                reopened = client.get(api_url + f"/prediction-history/{prediction['history_id']}").json()
                assert reopened["top_five"] == prediction["top_five"]
                exported = client.post(api_url + "/export-report", json=reopened)
                exported.raise_for_status()
                assert any(row and row[0] == "calculate.py" for row in csv.reader(StringIO(exported.text)))
                result = client.post(api_url + "/quality-reviews", json={"history_id": prediction["history_id"]})
                result.raise_for_status()
                report = result.json()
                assert report["mode"] == "mock" and report["llm"]["live_requests_attempted"] == 0
                assert report["top_files"][0]["risk_score"] == prediction["results"][0]["defect_risk_probability"]
                assert client.get(api_url + f"/quality-reviews/{report['review_id']}").json() == report
                return {"valid": True, "frontend_html_and_bundle": "passed", "api_health": "passed",
                    "cors_preflight": "passed", "async_prediction_shap_history_csv_review": "passed",
                    "live_llm_requests": 0, "remote_repository_requests": 0,
                    "storage": "temporary SQLite", "fixture": "temporary Git; not performance data",
                    "browser_rendering_checked": False}
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            main.prediction_jobs.executor.shutdown(wait=True)
            api_socket.close()
            frontend.terminate()
            try:
                frontend.wait(timeout=10)
            except subprocess.TimeoutExpired:
                frontend.kill()
                frontend.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = smoke()
    output = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
    print(output)
