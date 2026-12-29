"""`python -m sim.serve api|worker|judge`: the real backend process, wired to the simulator."""

import os
import sys

from sim.common import setup

setup()
role = sys.argv[1]
if role == "judge":
    from app import judge

    judge.main()
else:
    from sim import replay

    replay.install()
    if role == "worker":
        from app import worker

        worker.main()
    else:
        import uvicorn

        from app.main import app

        uvicorn.run(app, host="127.0.0.1", port=int(os.environ["SIM_API_PORT"]), access_log=False)
