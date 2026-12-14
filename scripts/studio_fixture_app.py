"""Streamlit browser-test entry point; synthetic fixtures, no network sources."""
from copy import deepcopy
from pathlib import Path
import runpy
import sys
import streamlit as st

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
fixture=runpy.run_path(str(root/"tests/test_intelligence_dashboard.py"))
ui=fixture["ui"]
model=fixture["dashboard_model"].__wrapped__()
ui.load_dashboard=lambda root:deepcopy(model)
ui.Store=fixture["MemoryStore"]
ui.public_status=lambda root:{"status":"IDLE"}
from app import operational_workspace as ops
ops._automatic_snapshot=lambda:{"origin":"MISSING"}
ops._encrypted_snapshot=lambda:None
ui.main()
