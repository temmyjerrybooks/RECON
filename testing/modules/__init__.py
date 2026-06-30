"""Exploit/test modules — established offensive tools wrapped for the orchestrator.

Each module declares its intensity + required capabilities (testing.base.ModuleSpec)
so the RoE gate can permit or deny it BEFORE it runs. Add a tool = add a module; the
orchestrator and the gate never change.
"""
from .metasploit import MetasploitCheckModule, metasploit_check
from .nuclei import NucleiModule, nuclei_exploits, nuclei_exposures
from .sqlmap import SqlmapModule, sqlmap_sqli

__all__ = [
    "MetasploitCheckModule",
    "metasploit_check",
    "NucleiModule",
    "nuclei_exposures",
    "nuclei_exploits",
    "SqlmapModule",
    "sqlmap_sqli",
]
