"""
Pure-Python Virtual Media Generator for Unattended OS Installation.
Builds standard 1.44MB FAT12 Floppy (.flp) disk images containing autounattend.xml or preseed.cfg.
"""

from pathlib import Path
import struct
from typing import Dict, Optional


class UnattendedMediaBuilder:
    """Creates virtual floppy images and unattended configuration media for hypervisors."""

    FLOPPY_SIZE = 1474560  # 1.44 MB standard 3.5" floppy (2880 sectors * 512 bytes)
    SECTOR_SIZE = 512

    @classmethod
    def create_fat12_floppy(cls, files: Dict[str, bytes], output_path: Path) -> Path:
        """
        Build a valid FAT12 1.44MB floppy image (.flp) containing the provided files.

        Args:
            files: Dictionary mapping 8.3 filename (e.g. 'autounattend.xml' or 'preseed.cfg') to bytes content.
            output_path: Target .flp file path.
        """
        image = bytearray(cls.FLOPPY_SIZE)

        # 1. Sector 0: Boot Sector (BPB - BIOS Parameter Block)
        # Jump instruction + NOP
        image[0:3] = b"\xeb\x3c\x90"
        # OEM Name (8 bytes)
        image[3:11] = b"MSWIN4.1"
        # Bytes per sector (512)
        struct.pack_into("<H", image, 11, 512)
        # Sectors per cluster (1)
        image[13] = 1
        # Reserved sectors (1)
        struct.pack_into("<H", image, 14, 1)
        # Number of FAT tables (2)
        image[16] = 2
        # Root directory entries (224)
        struct.pack_into("<H", image, 17, 224)
        # Total sectors (2880)
        struct.pack_into("<H", image, 19, 2880)
        # Media descriptor (0xF0 for 1.44MB 3.5" floppy)
        image[21] = 0xF0
        # Sectors per FAT (9)
        struct.pack_into("<H", image, 22, 9)
        # Sectors per track (18)
        struct.pack_into("<H", image, 24, 18)
        # Number of heads (2)
        struct.pack_into("<H", image, 26, 2)
        # Extended boot signature (0x29)
        image[38] = 0x29
        # Volume Serial Number
        struct.pack_into("<I", image, 39, 0x12345678)
        # Volume Label (11 bytes)
        image[43:54] = b"OEMDRV     "
        # File System Type (8 bytes)
        image[54:62] = b"FAT12   "
        # Boot signature
        image[510] = 0x55
        image[511] = 0xAA

        # Layout:
        # Sector 0: Boot
        # Sectors 1..9: FAT1 (9 sectors = 4608 bytes)
        # Sectors 10..18: FAT2 (9 sectors = 4608 bytes)
        # Sectors 19..32: Root Directory (14 sectors = 7168 bytes, 224 entries of 32 bytes)
        # Sectors 33..2879: Data Cluster 2 onwards
        fat1_offset = 1 * cls.SECTOR_SIZE
        fat2_offset = 10 * cls.SECTOR_SIZE
        root_offset = 19 * cls.SECTOR_SIZE
        data_offset = 33 * cls.SECTOR_SIZE

        # Initialize FAT tables: first two entries are 0xFF0 and 0xFFF
        fat = bytearray(9 * cls.SECTOR_SIZE)
        fat[0] = 0xF0
        fat[1] = 0xFF
        fat[2] = 0xFF

        def set_fat12_entry(cluster_num: int, val: int):
            idx = int(cluster_num * 1.5)
            if cluster_num % 2 == 0:
                fat[idx] = val & 0xFF
                fat[idx + 1] = (fat[idx + 1] & 0xF0) | ((val >> 8) & 0x0F)
            else:
                fat[idx] = (fat[idx] & 0x0F) | ((val << 4) & 0xF0)
                fat[idx + 1] = (val >> 4) & 0xFF

        current_cluster = 2
        root_entry_idx = 0

        for raw_name, content in files.items():
            if root_entry_idx >= 224:
                break

            # Convert to 8.3 filename
            parts = raw_name.upper().split(".")
            base = parts[0][:8].ljust(8)
            ext = (parts[1][:3] if len(parts) > 1 else "").ljust(3)
            name_83 = (base + ext).encode("ascii", errors="replace")

            file_size = len(content)
            clusters_needed = (file_size + cls.SECTOR_SIZE - 1) // cls.SECTOR_SIZE
            start_cluster = current_cluster if clusters_needed > 0 else 0

            # Write directory entry (32 bytes)
            entry_offset = root_offset + (root_entry_idx * 32)
            image[entry_offset:entry_offset + 11] = name_83
            image[entry_offset + 11] = 0x20  # Archive attribute
            struct.pack_into("<H", image, entry_offset + 26, start_cluster)
            struct.pack_into("<I", image, entry_offset + 28, file_size)

            # Write data clusters
            for c in range(clusters_needed):
                cluster_data_offset = data_offset + ((current_cluster + c - 2) * cls.SECTOR_SIZE)
                chunk = content[c * cls.SECTOR_SIZE:(c + 1) * cls.SECTOR_SIZE]
                image[cluster_data_offset:cluster_data_offset + len(chunk)] = chunk

                is_last = (c == clusters_needed - 1)
                next_val = 0xFFF if is_last else (current_cluster + c + 1)
                set_fat12_entry(current_cluster + c, next_val)

            current_cluster += clusters_needed
            root_entry_idx += 1

        # Copy FAT1 and FAT2 into floppy image
        image[fat1_offset:fat1_offset + len(fat)] = fat
        image[fat2_offset:fat2_offset + len(fat)] = fat

        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(image)
        return output_path
