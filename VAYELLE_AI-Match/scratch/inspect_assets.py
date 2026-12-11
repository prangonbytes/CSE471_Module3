import json, sys
from pathlib import Path
import trimesh

def get_info(path):
    mesh = trimesh.load(path, force='scene')
    info = {}
    if isinstance(mesh, trimesh.Scene):
        # list geometry names (mesh names)
        info['nodes'] = list(mesh.geometry.keys())
        mats = set()
        for geom in mesh.geometry.values():
            if hasattr(geom.visual, 'material'):
                mats.add(str(geom.visual.material))
        info['materials'] = list(mats)
        # count total vertices/faces
        verts = sum(g.vertices.shape[0] for g in mesh.geometry.values())
        faces = sum(g.faces.shape[0] for g in mesh.geometry.values())
        info['total_vertices'] = verts
        info['total_faces'] = faces
    else:
        info['nodes'] = []
        info['materials'] = []
        info['total_vertices'] = mesh.vertices.shape[0] if hasattr(mesh, 'vertices') else 0
        info['total_faces'] = mesh.faces.shape[0] if hasattr(mesh, 'faces') else 0
    return info

if __name__ == '__main__':
    results = {}
    for p in sys.argv[1:]:
        results[Path(p).name] = get_info(p)
    print(json.dumps(results, indent=2))
