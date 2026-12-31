import os
import sys

# Scan workers and repros run in child processes, which do not see pytest's own import path.
os.environ["PYTHONPATH"] = os.pathsep.join(sys.path)
