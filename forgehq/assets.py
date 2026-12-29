"""Read-only asset inventory; output JSON to stdout, never alter source artwork."""
import argparse
import json
from pathlib import Path
SUFFIXES={".png",".webp",".jpg",".jpeg",".glb",".gltf",".blend",".svg",".wav",".ogg",".mp3",".json",".csv"}
def inventory(root: Path):
    root=root.resolve(strict=True)
    if not root.is_dir(): raise ValueError("Asset root must be a directory")
    items=[]
    for p in sorted(root.rglob("*")):
        if p.is_symlink() or not p.is_file() or p.suffix.lower() not in SUFFIXES: continue
        try: relative=p.resolve(strict=True).relative_to(root)
        except ValueError: continue
        items.append({"path":relative.as_posix(),"bytes":p.stat().st_size,"extension":p.suffix.lower(),
                      "validation":"inventory_only"})
    return {"root":str(root),"count":len(items),"files":items,"note":"No geometry, rights, image or animation validation yet."}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);a=p.parse_args();print(json.dumps(inventory(a.root),indent=2))
