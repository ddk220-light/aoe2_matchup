"""Spike bootstrap.

The repo venv (apps/video/.venv) is stale: its base Python moved from the user profile's
miniconda3 to D:/miniconda3. So we run D:/miniconda3/python.exe (same 3.12.9) and put the
venv's site-packages FIRST on sys.path. Nothing in the venv is modified.
"""
import sys

VENV_SITE = "D:/AI/aoe2_matchup/apps/video/.venv/Lib/site-packages"
REPO = "D:/AI/aoe2_matchup"
GRPC_DIR = "D:/AI/aoe2_matchup/aoe2x/grpc"
for p in (GRPC_DIR, REPO, VENV_SITE):
    if p not in sys.path:
        sys.path.insert(0, p)
