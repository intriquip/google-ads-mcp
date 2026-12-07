"""Intriquip: the deployed tools config exposes only the three read tools."""

import asyncio
import os
import pathlib
import subprocess
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
CONFIG = REPO / "intriquip" / "tools_config.yaml"
EXPECTED = {
    "customers_list_accessible_customers",
    "search_search",
    "metadata_get_resource_metadata",
}

_LIST_TOOLS = """
import asyncio
from fastmcp import Client
from ads_mcp.coordinator import mcp

async def main():
    async with Client(mcp) as c:
        for t in await c.list_tools():
            print(t.name)

asyncio.run(main())
"""


class IntriquipReadOnlyTest(unittest.TestCase):

    def _tools_with(self, config_path):
        env = {
            k: v for k, v in os.environ.items() if not k.startswith("GOOGLE_ADS_MCP_")
        }
        env["GOOGLE_ADS_MCP_TOOLS_CONFIG"] = str(config_path)
        return subprocess.run(
            [sys.executable, "-c", _LIST_TOOLS],
            cwd=REPO,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )

    def test_only_read_tools_are_exposed(self):
        result = self._tools_with(CONFIG)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(set(result.stdout.split()), EXPECTED)

    def test_missing_config_fails_closed(self):
        result = self._tools_with(REPO / "intriquip" / "does-not-exist.yaml")
        self.assertNotEqual(result.returncode, 0)

    def test_dockerfile_points_at_intriquip_config(self):
        dockerfile = (REPO / "Dockerfile").read_text()
        self.assertIn(
            "ENV GOOGLE_ADS_MCP_TOOLS_CONFIG=/app/intriquip/tools_config.yaml",
            dockerfile,
        )


if __name__ == "__main__":
    unittest.main()
