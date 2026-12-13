import subprocess
import sys

COMMANDS = [["-m", "uvicorn", "backend.main:app"], ["-m", "streamlit", "run", "frontend/app.py"],
            ["-m", "maintenance.controller", "check"]]

processes = [subprocess.Popen([sys.executable, *command]) for command in COMMANDS]
try:
    for process in processes:
        process.wait()
except KeyboardInterrupt:
    pass
finally:
    for process in processes:
        process.terminate()
