"""Reproduce the 0.2.1 test VPK from local original localization. No game writes."""
import argparse, hashlib, json, struct, zipfile, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
M = json.loads((ROOT/'translations/manifest.json').read_text(encoding='utf-8'))
def sha(b): return hashlib.sha256(b).hexdigest()
def md5(b): return hashlib.md5(b).digest()
def build(source):
    groups = {}; payload = bytearray(); records = bytearray()
    with zipfile.ZipFile(source) as z:
        for entry in M['resources']:
            base = z.read(entry['path'])
            patch = (ROOT/'translations'/entry['patch']).read_bytes()
            if sha(base) != entry['base_sha256'] or sha(patch) != entry['patch_sha256']:
                raise ValueError('Несовместимая версия исходных файлов или повреждённый патч.')
            i = entry['insertion_offset']; data = base[:i]+patch+base[i:]
            if sha(data) != entry['result_sha256']: raise ValueError('Ошибка проверки ресурса.')
            offset = len(payload); payload.extend(data)
            path = Path(entry['path']); ext = path.suffix[1:]; folder = path.parent.as_posix()
            groups.setdefault(ext, {}).setdefault(folder, []).append((path.stem, data, offset))
            records.extend(struct.pack('<III16s', 0x7fff, offset, len(data), md5(data)))
    tree = bytearray()
    def string(s): tree.extend(s.encode('utf-8')+b'\0')
    for ext, folders in groups.items():
        string(ext)
        for folder, entries in folders.items():
            string(folder)
            for name,data,offset in entries:
                string(name); tree.extend(struct.pack('<IHHIIH',zlib.crc32(data),0,0x7fff,offset,len(data),0xffff))
            tree.extend(b'\0')
        tree.extend(b'\0')
    tree.extend(b'\0')
    header = struct.pack('<7I',0x55aa1234,2,len(tree),len(payload),len(records),48,0)
    content = header+tree+payload+records+md5(tree)+md5(records)
    result = content+md5(content)
    if sha(result) != M['vpk_sha256']: raise ValueError('Итоговый VPK не совпадает с эталоном.')
    return result
if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('source',type=Path); p.add_argument('--output',type=Path,default=ROOT/'dist/pak02_dir.vpk'); a=p.parse_args()
    try:
        result=build(a.source); a.output.parent.mkdir(parents=True,exist_ok=True)
        with a.output.open('xb') as f: f.write(result)
        print(f'Готово: {a.output}\nSHA-256: {sha(result)}')
    except (OSError,ValueError,KeyError,zipfile.BadZipFile) as e: p.exit(1,f'Ошибка: {e}\n')
