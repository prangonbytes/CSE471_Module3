import json, sys
from pathlib import Path

def inspect_glb(path):
    try:
        import trimesh
    except ImportError:
        print('trimesh not installed')
        return None
    mesh = trimesh.load(path, file_type='glb')
    # Gather info
    info = {
        'nodes': [],
        'materials': [],
        'textures': []
    }
    # Nodes (geometry names)
    for node_name in mesh.geometry.keys():
        info['nodes'].append(node_name)
    # Materials
    if hasattr(mesh, 'visual') and hasattr(mesh.visual, 'material'):
        mat = mesh.visual.material
        info['materials'].append(str(mat))
    # Textures (if any)
    if hasattr(mesh, 'visual') and hasattr(mesh.visual, 'material'):
        tex = getattr(mesh.visual.material, 'image', None)
        if tex is not None:
            info['textures'].append(str(tex))
    return info

if __name__ == '__main__':
    paths = sys.argv[1:]
    result = {}
    for p in paths:
        info = inspect_glb(p)
        result[Path(p).name] = info
    print(json.dumps(result, indent=2))
