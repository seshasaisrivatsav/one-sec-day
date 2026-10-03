"""Writable runtime storage for source and packaged desktop builds."""
import os,sys
from pathlib import Path

def runtime_dir():
    if getattr(sys,'frozen',False):
        return Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'MediaToolkit'/'runtime'
    return Path(__file__).resolve().parents[1]/'runtime'
