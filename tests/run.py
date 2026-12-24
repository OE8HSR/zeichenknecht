"""Runs all tests at the same time. Usage: python3 tests/run.py [name ...]"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
names = sys.argv[1:] or sorted(f[5:-3] for f in os.listdir(HERE) if f.startswith("test_") and f.endswith(".py"))
begin = time.time()
tests = [(n, subprocess.Popen([sys.executable, f"{HERE}/test_{n}.py"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True)) for n in names]
failed = []
for name, p in tests:
    out = p.communicate()[0]
    lines = out.strip().split("\n")
    print(f"{'ok    ' if p.returncode == 0 else 'FAILED'} {name}: {lines[-1]}")
    if p.returncode:
        failed.append(name)
        print("       " + "\n       ".join(lines[-15:]))
print(f"\n{len(names) - len(failed)} of {len(names)} tests passed in {time.time() - begin:.0f} s")
sys.exit(bool(failed))
