"""Test-only external service boundaries for the offline suite."""

import os
import sys
import types


if os.getenv("TALENTGRAPH_TEST_OFFLINE") == "1":
    class OfflineSupabase:
        def rpc(self, *_args: object, **_kwargs: object) -> object:
            raise AssertionError("offline tests must not call Supabase")

    database_module = types.ModuleType("ingestion.database")
    database_module.supabase = OfflineSupabase()
    sys.modules["ingestion.database"] = database_module
