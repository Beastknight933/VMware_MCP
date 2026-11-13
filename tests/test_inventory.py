"""
Unit Tests for GUI Inventory Management (vmware_mcp.vmx.inventory).
"""

from pathlib import Path
import tempfile
import pytest

from vmware_mcp.vmx.inventory import InventoryManager


def test_inventory_read_and_mutation():
    """Verify inventory parsing, registering, and unregistering on isolated inventory file."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        inv_file = Path(tmp_dir) / "inventory.vmls"
        manager = InventoryManager(inventory_path=inv_file)

        # Initially empty
        items = manager.list_inventory()
        assert len(items) == 0

        # Create dummy VM files
        vm1_path = Path(tmp_dir) / "vm1" / "vm1.vmx"
        vm1_path.parent.mkdir(parents=True, exist_ok=True)
        vm1_path.write_text('.encoding = "UTF-8"\ndisplayName = "VM One"\n', encoding="utf-8")

        vm2_path = Path(tmp_dir) / "vm2" / "vm2.vmx"
        vm2_path.parent.mkdir(parents=True, exist_ok=True)
        vm2_path.write_text('.encoding = "UTF-8"\ndisplayName = "VM Two"\n', encoding="utf-8")

        # Register VM 1 and VM 2
        manager.register_vm(vm1_path, display_name="Custom VM 1")
        manager.register_vm(vm2_path, display_name="Custom VM 2")

        items_after = manager.list_inventory()
        assert len(items_after) == 2

        # Find by name
        found1 = manager.find_by_name("custom vm 1")
        assert found1 is not None
        assert Path(found1["vmx_path"]).resolve() == vm1_path.resolve()

        # Unregister VM 1
        unregistered = manager.unregister_vm(vm1_path)
        assert unregistered is True

        items_final = manager.list_inventory()
        assert len(items_final) == 1
        assert items_final[0]["display_name"] == "Custom VM 2"
        # Ensure disk file was NOT deleted
        assert vm1_path.is_file()
