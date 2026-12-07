# -*- coding: utf-8 -*-
"""Read-only extraction of Dota 2 localization files. Python 3, no dependencies."""
import argparse
import json
import struct
import sys
import zipfile
import zlib
from pathlib import Path

BASES = ("dark_carnival_game_mode", "novels/darkcarnival", "dota",
         "abilities", "items", "gameui", "richpresence", "tips",
         "quartero", "patchnotes/patchnotes")
TARGETS = {f"resource/localization/{base}_{lang}.txt"
           for base in BASES for lang in ("english", "russian")}

def index(path):
    with path.open("rb") as f:
        signature, version, tree_size = struct.unpack("<III", f.read(12))
        if signature != 0x55AA1234 or version not in (1, 2):
            raise ValueError("Not a supported VPK index.")
        header_size = 28 if version == 2 else 12
        f.seek(header_size)
        tree = f.read(tree_size)
        if len(tree) != tree_size:
            raise ValueError("Incomplete VPK directory tree.")
    pos = 0
    def read_string():
        nonlocal pos
        end = tree.index(b"\0", pos)
        value = tree[pos:end].decode("utf-8", "replace")
        pos = end + 1
        return value
    found = {}
    while (ext := read_string()):
        while (folder := read_string()):
            while (name := read_string()):
                crc, preload_len, part, offset, length, end = struct.unpack_from(
                    "<IHHIIH", tree, pos)
                pos += 18
                if end != 0xFFFF:
                    raise ValueError("Invalid VPK directory entry.")
                preload = tree[pos:pos+preload_len]
                pos += preload_len
                key = f"{folder}/{name}.{ext}"
                if key in TARGETS:
                    found[key] = (crc, part, offset, length, preload)
    return found, header_size + tree_size

def extract(path, output, found, data_start):
    report = {"index": path.name, "extracted": [], "missing": [], "errors": []}
    prefix = path.name[:-len("_dir.vpk")]
    # Exclusive creation: never overwrite existing files.
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for key in sorted(TARGETS):
            if key not in found:
                report["missing"].append(key)
                continue
            crc, part, offset, length, preload = found[key]
            try:
                source = path if part == 0x7FFF else path.with_name(f"{prefix}_{part:03d}.vpk")
                payload = b""
                if length:
                    with source.open("rb") as f:
                        f.seek(offset + (data_start if part == 0x7FFF else 0))
                        payload = f.read(length)
                    if len(payload) != length:
                        raise ValueError("Incomplete resource.")
                value = preload + payload
                if zlib.crc32(value) & 0xFFFFFFFF != crc:
                    raise ValueError("CRC32 mismatch.")
                z.writestr(key, value)
                report["extracted"].append({"path": key, "bytes": len(value), "crc32": f"{crc:08x}"})
            except (OSError, ValueError) as e:
                report["errors"].append({"path": key, "error": str(e)})
        z.writestr("extraction_report.json", json.dumps(report, ensure_ascii=False, indent=2))
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vpk", nargs="?", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    root = None
    if args.vpk is None:
        import tkinter as tk
        from tkinter import filedialog, messagebox
        root = tk.Tk()
        root.withdraw()
        selected = filedialog.askopenfilename(title="Выберите game/dota/pak01_dir.vpk",
                                              filetypes=[("VPK index", "*_dir.vpk")])
        if not selected:
            return 0
        args.vpk = Path(selected)
    try:
        path = args.vpk.resolve()
        if not path.name.endswith("_dir.vpk"):
            raise ValueError("Выберите именно pak01_dir.vpk.")
        found, start = index(path)
        if args.list:
            for key, (_, part, offset, length, preload) in sorted(found.items()):
                print(f"{key}: {len(preload)+length} bytes; part {part}")
            return 0
        output = args.out
        if output is None and root is not None:
            selected = filedialog.asksaveasfilename(title="Сохранить архив локализации",
                       initialfile="Dark_Carnival_Localization.zip", defaultextension=".zip",
                       filetypes=[("ZIP archive", "*.zip")])
            if not selected:
                return 0
            output = Path(selected)
        if output is None:
            output = Path.cwd() / "Dark_Carnival_Localization.zip"
        if output.suffix.lower() != ".zip":
            raise ValueError("Output must be a ZIP file.")
        report = extract(path, output, found, start)
        summary = (f"Извлечено: {len(report['extracted'])}/{len(TARGETS)}\n"
                   f"Отсутствуют: {len(report['missing'])}\n"
                   f"Ошибки: {len(report['errors'])}\n\n{output}")
        print(summary)
        if root is not None:
            messagebox.showinfo("Dark Carnival RU — извлечение", summary)
        return int(bool(report["errors"]))
    except Exception as e:
        print(str(e), file=sys.stderr)
        if root is not None:
            messagebox.showerror("Ошибка", str(e))
        return 1
    finally:
        if root is not None:
            root.destroy()

if __name__ == "__main__":
    raise SystemExit(main())
