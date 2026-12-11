"""Render six-angle, original-colour previews for VAYELLE GLB models.

Reads embedded GLB base-colour textures and material factors with Trimesh and
renders with VTK. One render window is reused per model. A failure is isolated
per model and does not stop the batch or delete already-created previews.
"""
from __future__ import annotations
import json, logging, argparse
from pathlib import Path
import numpy as np
import trimesh
import vtk
from PIL import Image
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIRS = [
    ROOT / 'app/static/models/imported', ROOT / 'app/static/models',
    ROOT / 'app/static/models/sneaker', ROOT / 'app/static/models/heel',
    ROOT / 'app/static/models/sneaker_realistic', ROOT / 'app/static/models/heel_realistic',
]
OUT_DIR = ROOT / 'app/static/images/model_previews'
MANIFEST = ROOT / 'MODEL_PREVIEW_MANIFEST.json'
SIZE = (500, 390)
VIEWS = {
    'three_quarter': ((3.0, 2.0, 4.0), (0.0, 1.0, 0.0)),
    'side': ((0.0, 0.14, 1.0), (0.0, 1.0, 0.0)),
    'front': ((1.0, 0.12, 0.0), (0.0, 1.0, 0.0)),
    'rear': ((-1.0, 0.12, 0.0), (0.0, 1.0, 0.0)),
    'top': ((0.0, 1.0, 0.001), (0.0, 0.0, -1.0)),
    'bottom': ((0.0, -1.0, 0.001), (0.0, 0.0, 1.0)),
}
logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')


def _as_factor(material):
    factor = getattr(material, 'baseColorFactor', None) if material is not None else None
    if factor is None:
        return (1.0, 1.0, 1.0, 1.0)
    values = np.asarray(factor, dtype=float).flatten()
    if values.size < 3:
        return (1.0, 1.0, 1.0, 1.0)
    if values.max() > 1.0:
        values = values / 255.0
    rgba = list(np.clip(values[:4], 0, 1))
    while len(rgba) < 4:
        rgba.append(1.0)
    return tuple(float(v) for v in rgba)


def _image_for_material(material):
    if material is None:
        return None
    image = getattr(material, 'baseColorTexture', None)
    if image is None:
        image = getattr(material, 'image', None)
    if image is None:
        return None
    if not isinstance(image, Image.Image):
        try:
            image = Image.fromarray(np.asarray(image))
        except Exception:
            return None
    return image.convert('RGBA')


def _vtk_texture(image):
    pixels = np.ascontiguousarray(np.asarray(image, dtype=np.uint8))
    height, width, components = pixels.shape
    vtk_image = vtk.vtkImageData()
    vtk_image.SetDimensions(width, height, 1)
    vtk_image.AllocateScalars(vtk.VTK_UNSIGNED_CHAR, components)
    scalars = numpy_to_vtk(pixels.reshape(-1, components), deep=True, array_type=vtk.VTK_UNSIGNED_CHAR)
    vtk_image.GetPointData().SetScalars(scalars)
    texture = vtk.vtkTexture()
    texture.SetInputData(vtk_image)
    texture.InterpolateOn()
    texture.RepeatOn()
    if hasattr(texture, 'UseSRGBColorSpaceOn'):
        texture.UseSRGBColorSpaceOn()
    return texture


def _polydata_from_mesh(mesh):
    vertices = np.asarray(mesh.vertices, dtype=np.float64)
    faces = np.asarray(mesh.faces, dtype=np.int64)
    points = vtk.vtkPoints()
    points.SetData(numpy_to_vtk(vertices, deep=True))
    packed = np.empty((len(faces), 4), dtype=np.int64)
    packed[:, 0] = 3
    packed[:, 1:] = faces
    cells = vtk.vtkCellArray()
    cells.SetCells(len(faces), numpy_to_vtkIdTypeArray(packed.ravel(), deep=True))
    poly = vtk.vtkPolyData()
    poly.SetPoints(points)
    poly.SetPolys(cells)
    uv = getattr(getattr(mesh, 'visual', None), 'uv', None)
    if uv is not None and len(uv) == len(vertices):
        coords = vtk.vtkFloatArray()
        coords.SetNumberOfComponents(2)
        coords.SetName('TextureCoordinates')
        uv32 = np.ascontiguousarray(np.asarray(uv, dtype=np.float32))
        coords.SetArray(uv32.ravel(), len(vertices) * 2, 1)
        poly.GetPointData().SetTCoords(coords)
    return poly


def _add_mesh(renderer, mesh):
    if not len(mesh.faces):
        return 0
    poly = _polydata_from_mesh(mesh)
    # Keep the original UV coordinates and material mapping intact. Decimation
    # can invalidate texture-coordinate arrays for some glTF/VTK combinations.
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputData(poly)
    mapper.ScalarVisibilityOff()
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    prop = actor.GetProperty()
    prop.SetAmbient(0.30)
    prop.SetDiffuse(0.78)
    prop.SetSpecular(0.16)
    prop.SetSpecularPower(24)
    material = getattr(getattr(mesh, 'visual', None), 'material', None)
    factor = _as_factor(material)
    prop.SetColor(*factor[:3])
    texture_image = _image_for_material(material)
    uv = getattr(getattr(mesh, 'visual', None), 'uv', None)
    if texture_image is not None and uv is not None and len(uv) == len(mesh.vertices):
        actor.SetTexture(_vtk_texture(texture_image))
    else:
        roughness = float(getattr(material, 'roughnessFactor', 0.72) or 0.72) if material is not None else 0.72
        metallic = float(getattr(material, 'metallicFactor', 0.0) or 0.0) if material is not None else 0.0
        prop.SetSpecular(max(0.07, min(0.45, 0.42 * (1.0 - roughness) + 0.10 * metallic)))
    renderer.AddActor(actor)
    return len(mesh.faces)


def _load_world_meshes(path):
    scene = trimesh.load(path, force='scene', process=False)
    meshes = []
    for node in scene.graph.nodes_geometry:
        transform, geometry_name = scene.graph.get(node)
        source = scene.geometry[geometry_name]
        mesh = source.copy()
        mesh.apply_transform(transform)
        vertices = np.asarray(mesh.vertices, dtype=float)
        # Trimesh does not decode KHR_draco_mesh_compression by itself. In that
        # case it can return faces with every vertex at (0, 0, 0), which would
        # silently produce a blank preview. Skip invalid geometry and let the
        # caller keep the already-generated images rather than overwrite them.
        if not len(mesh.faces) or not len(vertices) or not np.isfinite(vertices).all():
            continue
        if float(np.ptp(vertices, axis=0).max()) < 1e-8:
            continue
        meshes.append(mesh)
    if not meshes:
        raise ValueError('No renderable geometry found (model may use Draco compression; decode it before rendering)')
    return meshes


def render_model(path: Path, prefix: str, selected_views=None):
    logging.info('  loading scene')
    meshes = _load_world_meshes(path)
    logging.info('  loaded %d meshes', len(meshes))
    bounds = np.array([mesh.bounds for mesh in meshes], dtype=float)
    minimum = bounds[:, 0, :].min(axis=0)
    maximum = bounds[:, 1, :].max(axis=0)
    center = (minimum + maximum) / 2.0
    extent = maximum - minimum
    max_dim = float(max(extent.max(), 1e-5))

    renderer = vtk.vtkRenderer()
    renderer.SetBackground(0.93, 0.925, 0.90)
    renderer.SetBackground2(0.985, 0.98, 0.96)
    renderer.GradientBackgroundOn()
    renderer.SetAmbient(0.30, 0.30, 0.30)
    triangle_count = 0
    for idx, mesh in enumerate(meshes, 1):
        logging.info('  preparing mesh %d/%d (%d triangles)', idx, len(meshes), len(mesh.faces))
        triangle_count += _add_mesh(renderer, mesh)
    logging.info('  prepared %d triangles', triangle_count)

    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.SetSize(*SIZE)
    window.SetMultiSamples(4)
    window.AddRenderer(renderer)
    if hasattr(window, 'SetAlphaBitPlanes'):
        window.SetAlphaBitPlanes(0)
    capture = vtk.vtkWindowToImageFilter()
    capture.SetInput(window)
    capture.SetInputBufferTypeToRGB()
    capture.ReadFrontBufferOff()

    previews = {}
    camera = renderer.GetActiveCamera()
    for view_name, (direction, up) in (selected_views or VIEWS).items():
        d = np.asarray(direction, dtype=float)
        d /= np.linalg.norm(d)
        camera.SetFocalPoint(*center)
        camera.SetPosition(*(center + d * max_dim * 3.3))
        camera.SetViewUp(*up)
        camera.ParallelProjectionOn()
        camera.SetParallelScale(max_dim * 0.77)
        camera.SetClippingRange(0.001, max_dim * 25 + 10)
        renderer.ResetCameraClippingRange()
        logging.info('  rendering %s', view_name)
        window.Render()
        logging.info('  rendered %s', view_name)
        capture.Modified()
        capture.Update()
        scalars = vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars())
        pixels = scalars.reshape(SIZE[1], SIZE[0], 3)
        # Never replace a previously valid preview with a blank render.
        background = pixels[0, 0].astype(np.int16)
        coverage = np.linalg.norm(pixels.astype(np.int16) - background, axis=2) > 18
        if float(coverage.mean()) < 0.004:
            raise ValueError(f'{view_name} render appears blank; existing preview kept')
        image = Image.fromarray(np.flipud(pixels).copy(), 'RGB')
        output = OUT_DIR / f'{prefix}_{view_name}.png'
        output.parent.mkdir(parents=True, exist_ok=True)
        image.save(output, optimize=True)
        previews[view_name] = '/' + output.relative_to(ROOT / 'app').as_posix()
    window.Finalize()
    return {
        'source': path.relative_to(ROOT).as_posix(),
        'preview_images': previews,
        'geometry_count': len(meshes),
        'triangles': int(triangle_count),
        'status': 'ready',
    }


def main():
    global VIEWS
    parser = argparse.ArgumentParser()
    parser.add_argument('--only', nargs='*', default=None, help='Optional model file stems to render')
    parser.add_argument('--all-views', action='store_true', help='Render all six preview angles (default: three-quarter product image only)')
    args = parser.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    model_paths = {}
    for folder in MODEL_DIRS:
        if folder.exists():
            for path in folder.glob('*.glb'):
                model_paths[str(path.resolve())] = path
    results, failures = {}, {}
    selected_views = VIEWS if args.all_views else {'three_quarter': VIEWS['three_quarter']}
    selected = sorted(model_paths.values())
    if args.only:
        wanted = set(args.only)
        selected = [path for path in selected if path.stem in wanted]
    for path in selected:
        prefix = path.stem
        try:
            logging.info('Rendering %s', path.name)
            results[prefix] = render_model(path, prefix, selected_views=selected_views)
        except Exception as exc:
            failures[prefix] = f'{type(exc).__name__}: {exc}'
            logging.exception('Skipping failed model %s', path.name)
    previous = {}
    if MANIFEST.exists():
        try:
            previous = json.loads(MANIFEST.read_text(encoding='utf-8'))
        except Exception:
            previous = {}
    merged = dict(previous.get('models', {}))
    for stem, result in results.items():
        old_item = merged.get(stem, {})
        combined = dict(old_item)
        combined.update(result)
        combined['preview_images'] = dict(old_item.get('preview_images', {}))
        combined['preview_images'].update(result.get('preview_images', {}))
        merged[stem] = combined
    manifest = {
        'renderer': 'Trimesh GLB embedded base-colour textures/factors + VTK offscreen rasterization; skips topology-changing decimation to preserve UV mapping',
        'size': list(SIZE),
        'views': list(dict.fromkeys(list(previous.get('views', [])) + list(selected_views))),
        'models': merged,
        'failed_models': failures,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    logging.info('Finished: %d models rendered, %d failures, %d models in manifest', len(results), len(failures), len(merged))
    return 1 if failures else 0

if __name__ == '__main__':
    raise SystemExit(main())
