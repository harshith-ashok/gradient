"""Run Gradient without Docker, Postgres, Redis, ChromaDB or a model server.

    uv run --project ../backend python run.py [--reset] [--speed 10] [--rebuild]
"""

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA, RUN = HERE / "sim" / "data", HERE / "sim" / "data" / "run"

args = argparse.ArgumentParser()
args.add_argument("--reset", action="store_true", help="go back to the snapshot")
args.add_argument("--speed", type=float, default=1, help="divide the AI waiting time by this")
args.add_argument("--rebuild", action="store_true", help="rebuild the frontend")
args.add_argument("--port", type=int, default=3000)
args.add_argument("--api-port", type=int, default=8011)
a = args.parse_args()

if a.reset:
    shutil.rmtree(RUN, ignore_errors=True)
RUN.mkdir(parents=True, exist_ok=True)
if not (RUN / "gradient.db").exists():
    shutil.copy(DATA / "seed.db", RUN / "gradient.db")
    if (DATA / "uploads").exists():
        shutil.copytree(DATA / "uploads", RUN / "uploads", dirs_exist_ok=True)

env = os.environ | {
    "ENV": "dev", "DATABASE_URL": f"sqlite:///{(RUN / 'gradient.db').as_posix()}",
    "UPLOAD_DIR": str(RUN / "uploads"), "CHROMA_URL": "", "DEMO_MODE": "true", "TRUST_FORWARDED_FOR": "true",
    "LLM_PROVIDER": "ollama", "SIM_SPEED": str(a.speed), "SIM_API_PORT": str(a.api_port),
    "CORS_ORIGINS": f"http://localhost:{a.port}", "BACKEND_INTERNAL_URL": f"http://127.0.0.1:{a.api_port}",
    "PYTHONPATH": os.pathsep.join([str(ROOT / "backend"), str(HERE)]),
}
# Student code: the Docker sandbox if it is there, otherwise (not on Windows) a plain subprocess.
docker_up = shutil.which("docker") and subprocess.run(["docker", "image", "inspect", "gradient-sandbox:latest"],
                                                      capture_output=True).returncode == 0
env["JUDGE_BACKEND"] = "docker" if docker_up or os.name == "nt" else "local"

web = ROOT / "frontend"
npm = shutil.which("npm")
if not (web / "node_modules").exists():
    subprocess.run([npm, "ci"], cwd=web, check=True)
built = web / ".next" / f"sim-{a.api_port}"  # the API address is fixed at build time
if a.rebuild or not built.exists():
    subprocess.run([npm, "run", "build"], cwd=web, env=env, check=True)
    built.touch()

def stop(*_):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)  # a second signal must not cut the cleanup short
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    raise KeyboardInterrupt


signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)  # also when started in the background
procs = []
try:
    for role in ("api", "worker", "judge"):
        procs.append(subprocess.Popen([sys.executable, "-m", "sim.serve", role], cwd=HERE, env=env))
    procs.append(subprocess.Popen([shutil.which("node"), "node_modules/next/dist/bin/next", "start",
                                   "-p", str(a.port)], cwd=web, env=env))
    while all(p.poll() is None for p in procs):
        time.sleep(1)
except KeyboardInterrupt:
    pass
finally:
    for p in procs:
        p.terminate()
    for p in procs:
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
