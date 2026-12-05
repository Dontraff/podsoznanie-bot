import os
import subprocess
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env = os.environ.copy()
env["PYTHONPATH"] = root
py = os.path.join(root, ".venv", "Scripts", "python.exe")
test = os.path.join(root, "tests", "test_core.py")
out_path = os.path.join(root, "tests", "_capture_run_result.txt")

proc = subprocess.run([py, test], cwd=root, env=env, capture_output=True, text=True)
with open(out_path, "w", encoding="utf-8") as f:
    f.write(proc.stdout)
    if proc.stderr:
        f.write("\n--- STDERR ---\n")
        f.write(proc.stderr)
    f.write(f"\n--- EXIT_CODE: {proc.returncode} ---\n")
sys.exit(proc.returncode)
