"""
Unit Tests for Native dictTool.exe Wrapper (vmware_mcp.vmx.dict_tool).
"""

from pathlib import Path
import tempfile
import pytest

from vmware_mcp.vmx.dict_tool import dict_tool


@pytest.mark.asyncio
async def test_dict_tool_operations():
    """Verify dictTool query, set, add, remove, and print_all on live binary."""
    if not dict_tool.is_available:
        pytest.skip("dictTool.exe is not available on this host.")

    with tempfile.TemporaryDirectory() as tmp_dir:
        dict_file = Path(tmp_dir) / "test.dict"
        dict_file.write_text('.encoding = "UTF-8"\nkey1 = "val1"\nkey2 = "val2"\n', encoding="utf-8")

        # 1. query
        val1 = await dict_tool.query(dict_file, "key1")
        assert val1 == "val1"

        missing = await dict_tool.query(dict_file, "nonExistentKey")
        assert missing is None

        # 2. set (update existing and create new)
        await dict_tool.set(dict_file, "key1", "updated_val1")
        val1_updated = await dict_tool.query(dict_file, "key1")
        assert val1_updated == "updated_val1"

        await dict_tool.set(dict_file, "new_key", "new_val")
        val_new = await dict_tool.query(dict_file, "new_key")
        assert val_new == "new_val"

        # 3. add
        await dict_tool.add(dict_file, "added_key", "added_val")
        val_added = await dict_tool.query(dict_file, "added_key")
        assert val_added == "added_val"

        # 4. remove
        await dict_tool.remove(dict_file, "key2")
        val2 = await dict_tool.query(dict_file, "key2")
        assert val2 is None

        # 5. print_all
        all_entries = await dict_tool.print_all(dict_file)
        assert all_entries.get("key1") == "updated_val1"
        assert all_entries.get("new_key") == "new_val"
        assert all_entries.get("added_key") == "added_val"
        assert "key2" not in all_entries
