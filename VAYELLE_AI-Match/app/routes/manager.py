from datetime import datetime, timezone
import hashlib
import json
import os
import re
import struct
import tempfile
import uuid
from pathlib import Path

from bson import ObjectId
from flask import (
    Blueprint, render_template, request, redirect, url_for, flash, session,
    current_app, jsonify
)
from werkzeug.utils import secure_filename

from app.db import get_shoes_collection, check_db_connection
from app.auth_utils import manager_required, get_current_user
from app.catalog_utils import enrich_product
from app.cloudinary_service import (
    DEFAULT_MODEL_FOLDER,
    DEFAULT_PREVIEW_FOLDER,
    delete_cloudinary_asset,
    is_cloudinary_configured,
    upload_preset_to_cloudinary,
    upload_shoe_from_url,
    upload_shoe_image,
    upload_shoe_model,
    upload_shoe_model_preview,
    validate_uploaded_image,
)

manager_bp = Blueprint('manager', __name__, url_prefix='/manager')

AUDIENCE_CATEGORIES = {'Men', 'Women', 'Kids', 'Unisex'}
SHOE_CATEGORIES = {
    'Sneakers', 'Formal', 'Casual', 'Loafers', 'Keds', 'Heels', 'Sandals',
    'Boots', 'Oxfords', 'Flats', 'Slides', 'Running', 'Hiking'
}
PREVIEW_KEYS = ('three_quarter', 'side', 'front', 'rear', 'top', 'bottom')
MAX_GLB_BYTES = 50 * 1024 * 1024
MAX_PREVIEW_BYTES = 4 * 1024 * 1024


def _upload_root():
    root = Path(current_app.static_folder) / 'uploads'
    (root / 'models').mkdir(parents=True, exist_ok=True)
    (root / 'previews').mkdir(parents=True, exist_ok=True)
    return root


def validate_glb_bytes(data):
    """Validate a GLB v2 container and confirm it contains a usable mesh primitive."""
    if not data or len(data) < 20:
        return False, 'The GLB file is empty or too small to be valid.'
    try:
        magic, version, declared_length = struct.unpack_from('<4sII', data, 0)
        if magic != b'glTF':
            return False, 'Invalid GLB signature. Upload a binary .glb file.'
        if version != 2:
            return False, 'Only GLB version 2 is supported.'
        if declared_length != len(data):
            return False, 'The GLB file is truncated or has an invalid declared length.'
        offset = 12
        json_chunk = None
        while offset + 8 <= len(data):
            chunk_length, chunk_type = struct.unpack_from('<II', data, offset)
            offset += 8
            if chunk_length < 0 or offset + chunk_length > len(data):
                return False, 'The GLB contains an incomplete data chunk.'
            chunk_data = data[offset:offset + chunk_length]
            offset += chunk_length
            if chunk_type == 0x4E4F534A:
                json_chunk = chunk_data
                break
        if json_chunk is None:
            return False, 'The GLB is missing its JSON scene description.'
        document = json.loads(json_chunk.decode('utf-8').rstrip('\x00 \t\r\n'))
        meshes = document.get('meshes') or []
        if not meshes:
            return False, 'No 3D mesh was found in this model.'
        usable = False
        for mesh in meshes:
            for primitive in mesh.get('primitives') or []:
                attrs = primitive.get('attributes') or {}
                if 'POSITION' in attrs:
                    usable = True
                    break
            if usable:
                break
        if not usable:
            return False, 'The GLB has no usable mesh vertex positions.'
        if not document.get('scenes') and not document.get('nodes'):
            return False, 'The GLB does not contain a loadable scene or node hierarchy.'
        return True, 'GLB v2 model structure is valid.'
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError, struct.error, TypeError) as exc:
        return False, f'Unable to read the GLB model: {exc}'


def _valid_preview_file(file_storage):
    if not file_storage or not file_storage.filename:
        return False, 'One or more of the six GLB preview images are missing.'
    data = file_storage.read(MAX_PREVIEW_BYTES + 1)
    file_storage.stream.seek(0)
    if len(data) > MAX_PREVIEW_BYTES:
        return False, 'A generated preview image exceeds the 4 MB limit.'
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
        return False, 'Generated model previews must be valid PNG images.'
    return True, data


def _safe_remove_upload(path_value):
    """Remove only files located under this app's static/uploads directory."""
    if not path_value:
        return
    value = str(path_value).replace('\\', '/')
    marker = '/static/uploads/'
    if marker not in value:
        return
    relative = value.split(marker, 1)[1]
    target = (Path(current_app.static_folder) / 'uploads' / relative).resolve()
    root = (Path(current_app.static_folder) / 'uploads').resolve()
    try:
        if root in target.parents and target.is_file():
            target.unlink()
    except OSError:
        current_app.logger.warning('Could not remove managed upload: %s', target)


@manager_bp.route('/dashboard')
@manager_required
def dashboard():
    user = get_current_user()
    db_ok, db_msg = check_db_connection()
    shoes_list = []
    stats = {'total_shoes': 0, 'categories_count': 0, 'in_stock_count': 0}

    if db_ok:
        shoes_col = get_shoes_collection()
        if shoes_col is not None:
            try:
                shoes_list = list(shoes_col.find().sort('created_at', -1))
                stats['total_shoes'] = len(shoes_list)
                stats['categories_count'] = len({s.get('category') for s in shoes_list if s.get('category')})
                stats['in_stock_count'] = sum(
                    1 for s in shoes_list if s.get('availability') in ['In Stock', True, 'true']
                )
            except Exception as exc:
                flash(f'Error fetching inventory: {str(exc)}', 'error')

    shoes_list = [enrich_product(shoe) for shoe in shoes_list]
    return render_template(
        'manager/dashboard.html', user=user, shoes=shoes_list, stats=stats,
        db_connected=db_ok, db_status=db_msg,
        cloudinary_configured=is_cloudinary_configured()
    )


ALLOWED_COMPONENT_CATEGORIES = {
    'upper': 'Upper',
    'sole': 'Sole / Outsole',
    'midsole': 'Midsole',
    'heel': 'Heel',
    'laces': 'Laces',
    'tongue': 'Tongue',
    'straps': 'Straps',
    'other': 'Other Customizable Part',
}


def _parse_component_mapping(raw_json):
    """Sanitize and normalize Manager-assigned 3D component mapping JSON."""
    if not raw_json or not str(raw_json).strip():
        return None
    try:
        parsed = json.loads(raw_json)
    except (ValueError, TypeError):
        return None
    if not isinstance(parsed, dict):
        return None
    raw_cats = parsed.get('categories') or {}
    if not isinstance(raw_cats, dict):
        return None

    categories = {}
    for key, val in raw_cats.items():
        clean_key = str(key).strip().lower()
        if clean_key not in ALLOWED_COMPONENT_CATEGORIES or not isinstance(val, dict):
            continue
        meshes = [str(m).strip() for m in (val.get('meshes') or []) if str(m).strip()]
        materials = [str(m).strip() for m in (val.get('materials') or []) if str(m).strip()]
        if not meshes and not materials:
            continue
        categories[clean_key] = {
            'key': clean_key,
            'label': ALLOWED_COMPONENT_CATEGORIES[clean_key],
            'meshes': list(dict.fromkeys(meshes)),
            'materials': list(dict.fromkeys(materials)),
        }
    if not categories:
        return None
    return {'categories': categories}


def _rollback_cloudinary_uploads(public_ids):
    """Best-effort cleanup for newly uploaded Cloudinary assets on failure."""
    for pid in reversed(public_ids or []):
        delete_cloudinary_asset(pid, resource_type="image")


@manager_bp.route('/shoes/add', methods=['POST'])
@manager_required
def add_shoe():
    shoe_name = request.form.get('shoe_name', '').strip()
    category = request.form.get('category', '').strip()
    gender = request.form.get('gender', '').strip()
    description = request.form.get('description', '').strip()
    base_price_raw = request.form.get('base_price', '').strip()
    availability = request.form.get('availability', 'In Stock').strip()
    shoe_type = request.form.get('shoe_type', 'regular').strip().lower()

    if not shoe_name or not category or not gender or not base_price_raw:
        flash('Shoe name, category, audience category, and base price are required.', 'error')
        return redirect(url_for('manager.dashboard'))
    if gender not in AUDIENCE_CATEGORIES:
        flash('Choose Men, Women, Kids, or Unisex as the audience category.', 'error')
        return redirect(url_for('manager.dashboard'))
    if category not in SHOE_CATEGORIES:
        flash('Choose a valid shoe category.', 'error')
        return redirect(url_for('manager.dashboard'))
    if shoe_type not in {'customizable', 'regular'}:
        flash('Choose either 3D Customizable Shoe or Regular Shoe.', 'error')
        return redirect(url_for('manager.dashboard'))
    try:
        base_price = float(base_price_raw)
        if not (0 <= base_price <= 1000000):
            raise ValueError()
    except ValueError:
        flash('Base price must be a valid non-negative amount.', 'error')
        return redirect(url_for('manager.dashboard'))

    shoe_file = request.files.get('shoe_image')
    image_url_input = request.form.get('image_url', '').strip()
    if not (shoe_file and shoe_file.filename) and not image_url_input:
        flash('Please provide at least one product image.', 'error')
        return redirect(url_for('manager.dashboard'))

    # Validate the model and all generated previews before sending any asset to Cloudinary.
    glb_data = None
    glb_sha256 = None
    preview_data = {}
    component_mapping = None
    if shoe_type == 'customizable':
        model_file = request.files.get('shoe_model')
        if not model_file or not model_file.filename:
            flash('A GLB model is required for a 3D Customizable Shoe.', 'error')
            return redirect(url_for('manager.dashboard'))
        if not model_file.filename.lower().endswith('.glb'):
            flash('Invalid model extension. Only .glb files are supported.', 'error')
            return redirect(url_for('manager.dashboard'))
        glb_data = model_file.read(MAX_GLB_BYTES + 1)
        if len(glb_data) > MAX_GLB_BYTES:
            flash('The GLB file exceeds the 50 MB upload limit.', 'error')
            return redirect(url_for('manager.dashboard'))
        valid, message = validate_glb_bytes(glb_data)
        if not valid:
            flash(message, 'error')
            return redirect(url_for('manager.dashboard'))
        glb_sha256 = hashlib.sha256(glb_data).hexdigest()

        for key in PREVIEW_KEYS:
            ok, result = _valid_preview_file(request.files.get(f'preview_{key}'))
            if not ok:
                flash(result, 'error')
                return redirect(url_for('manager.dashboard'))
            preview_data[key] = result

        component_mapping = _parse_component_mapping(request.form.get('component_mapping_json', ''))

    # Duplicate product / GLB check before uploading to Cloudinary
    shoes_col = get_shoes_collection()
    if shoes_col is not None:
        try:
            dup_query = [{'shoe_name': {'$regex': f'^{re.escape(shoe_name)}$', '$options': 'i'}}]
            if glb_sha256:
                dup_query.append({'cloudinary_model.sha256': glb_sha256})
            existing_dup = shoes_col.find_one({'$or': dup_query})
            if existing_dup:
                if glb_sha256 and (existing_dup.get('cloudinary_model') or {}).get('sha256') == glb_sha256:
                    flash(f'This 3D GLB model is already uploaded for "{existing_dup.get("shoe_name", "another shoe")}". Duplicate model uploads are blocked.', 'error')
                else:
                    flash(f'A product named "{shoe_name}" already exists in inventory.', 'error')
                return redirect(url_for('manager.dashboard'))
        except Exception:
            pass

    is_testing = current_app.config.get('TESTING', False) and not current_app.config.get('STRICT_CLOUDINARY_TEST', False)
    if not is_testing and not is_cloudinary_configured():
        flash('Cloudinary credentials are not configured. Set CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, and CLOUDINARY_API_SECRET in your .env file.', 'error')
        return redirect(url_for('manager.dashboard'))

    # Track newly created Cloudinary public_ids for rollback if any step fails
    newly_uploaded_public_ids = []

    # Preserve the current Cloudinary image workflow (direct upload or URL/preset).
    cloudinary_url = None
    upload_error = None
    if shoe_file and shoe_file.filename:
        is_valid, val_err, _ = validate_uploaded_image(shoe_file)
        if not is_valid:
            flash(f'Image upload validation failed: {val_err}', 'error')
            return redirect(url_for('manager.dashboard'))
        if is_testing:
            cloudinary_url = f"https://res.cloudinary.com/test-cloud/image/upload/c_limit,f_auto,h_800,q_auto,w_800/v1/vayelle/shoes/{secure_filename(shoe_file.filename)}"
        else:
            cloudinary_url, upload_error = upload_shoe_image(shoe_file)
    elif image_url_input:
        if is_testing:
            cloudinary_url = f"https://res.cloudinary.com/test-cloud/image/upload/c_limit,f_auto,h_800,q_auto,w_800/v1/vayelle/shoes/{secure_filename(os.path.basename(image_url_input))}"
        elif image_url_input.startswith('/static/images/') or image_url_input.startswith('static/images/'):
            cloudinary_url, upload_error = upload_preset_to_cloudinary(image_url_input, app_root=current_app.root_path)
        else:
            cloudinary_url, upload_error = upload_shoe_from_url(image_url_input)

    if upload_error or not cloudinary_url:
        flash(f'Image processing failed: {upload_error or "Could not create an image URL."}', 'error')
        return redirect(url_for('manager.dashboard'))

    product_id = uuid.uuid4().hex
    model_slug = re.sub(r'[^a-z0-9_-]+', '-', shoe_name.lower()).strip('-') or f'manager-{product_id[:8]}'
    model_url = None
    cloudinary_model_meta = None
    preview_urls = {}
    cloudinary_previews_meta = {}

    if shoe_type == 'customizable':
        orig_filename = secure_filename(request.files['shoe_model'].filename) or f'{model_slug}.glb'
        if is_testing:
            pid = f"{DEFAULT_MODEL_FOLDER}/{model_slug}_{glb_sha256[:12]}"
            model_url = f"https://res.cloudinary.com/test-cloud/image/upload/v1/{pid}.glb"
            cloudinary_model_meta = {
                'provider': 'cloudinary',
                'resource_type': 'image',
                'format': 'glb',
                'public_id': pid,
                'asset_id': f'test_asset_{product_id[:8]}',
                'secure_url': model_url,
                'version': 1,
                'bytes': len(glb_data),
                'sha256': glb_sha256,
                'original_filename': orig_filename,
            }
            for key, data in preview_data.items():
                p_pid = f"{DEFAULT_PREVIEW_FOLDER}/{model_slug}_{product_id[:8]}_{key}"
                p_url = f"https://res.cloudinary.com/test-cloud/image/upload/v1/{p_pid}.png"
                preview_urls[key] = p_url
                cloudinary_previews_meta[key] = {
                    'public_id': p_pid,
                    'secure_url': p_url,
                    'bytes': len(data),
                    'format': 'png',
                }
        else:
            tmp_path = None
            try:
                with tempfile.NamedTemporaryFile(suffix='.glb', delete=False) as tmp_f:
                    tmp_f.write(glb_data)
                    tmp_path = tmp_f.name
                model_meta, model_err = upload_shoe_model(
                    tmp_path,
                    model_slug,
                    folder=DEFAULT_MODEL_FOLDER,
                )
            finally:
                if tmp_path and os.path.isfile(tmp_path):
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass

            if model_err or not model_meta:
                flash(f'3D GLB Cloudinary upload failed: {model_err or "Unknown error"}', 'error')
                return redirect(url_for('manager.dashboard'))

            if not model_meta.get('reused') and model_meta.get('public_id'):
                newly_uploaded_public_ids.append(model_meta['public_id'])

            model_url = model_meta['secure_url']
            cloudinary_model_meta = {
                'provider': 'cloudinary',
                'resource_type': model_meta['resource_type'],
                'format': model_meta['format'],
                'public_id': model_meta['public_id'],
                'asset_id': model_meta['asset_id'],
                'secure_url': model_meta['secure_url'],
                'version': model_meta['version'],
                'bytes': model_meta['bytes'],
                'sha256': model_meta['sha256'],
                'original_filename': orig_filename,
            }

            preview_prefix = f"{model_slug}_{product_id[:8]}"
            for key, data in preview_data.items():
                p_meta, p_err = upload_shoe_model_preview(data, preview_prefix, key, folder=DEFAULT_PREVIEW_FOLDER)
                if p_err or not p_meta:
                    _rollback_cloudinary_uploads(newly_uploaded_public_ids)
                    flash(f'3D preview Cloudinary upload failed: {p_err or "Unknown error"}', 'error')
                    return redirect(url_for('manager.dashboard'))
                if not p_meta.get('reused') and p_meta.get('public_id'):
                    newly_uploaded_public_ids.append(p_meta['public_id'])
                preview_urls[key] = p_meta['secure_url']
                cloudinary_previews_meta[key] = {
                    'public_id': p_meta['public_id'],
                    'asset_id': p_meta.get('asset_id'),
                    'secure_url': p_meta['secure_url'],
                    'version': p_meta.get('version'),
                    'bytes': p_meta.get('bytes'),
                    'format': p_meta.get('format', 'png'),
                }

    editable_components = (
        [cat['label'] for cat in component_mapping['categories'].values()]
        if component_mapping and component_mapping.get('categories')
        else []
    )

    shoe_doc = {
        'shoe_name': shoe_name,
        'name': shoe_name,
        'category': category,
        'gender': gender,
        'audience_category': gender,
        'description': description,
        'base_price': base_price,
        'price': base_price,
        'image_url': cloudinary_url,
        'images': [cloudinary_url],
        'availability': availability,
        'shoe_type': shoe_type,
        'is_customizable': shoe_type == 'customizable',
        'has_3d_model': shoe_type == 'customizable',
        'model_url': model_url,
        'cloudinary_model': cloudinary_model_meta,
        'model': None,
        'model_path': None,
        'preview_images': preview_urls,
        'cloudinary_previews': cloudinary_previews_meta if cloudinary_previews_meta else None,
        'component_mapping': component_mapping,
        'editable_components': editable_components,
        'status': 'ready',
        'created_at': datetime.now(timezone.utc),
        'created_by': session.get('user_email', 'manager'),
        'product_upload_id': product_id,
    }

    try:
        if shoes_col is None:
            raise RuntimeError('Shoes collection unavailable.')
        shoes_col.insert_one(shoe_doc)
        flash(f'Success! Shoe "{shoe_name}" has been added to MongoDB inventory as a {shoe_type.replace("_", " ")} product.', 'success')
    except Exception as exc:
        _rollback_cloudinary_uploads(newly_uploaded_public_ids)
        flash(f'Failed to insert shoe record: {str(exc)}', 'error')

    return redirect(url_for('manager.dashboard'))


@manager_bp.route('/inventory')
@manager_required
def inventory():
    user = get_current_user()
    db_ok, db_msg = check_db_connection()
    shoes_list = []
    if db_ok:
        shoes_col = get_shoes_collection()
        if shoes_col is not None:
            try:
                shoes_list = list(shoes_col.find().sort('created_at', -1))
            except Exception as exc:
                flash(f'Error reading inventory: {str(exc)}', 'error')
    shoes_list = [enrich_product(shoe) for shoe in shoes_list]
    return render_template('manager/inventory.html', user=user, shoes=shoes_list, db_connected=db_ok, db_status=db_msg)


@manager_bp.route('/shoes/<shoe_id>/delete', methods=['POST'])
@manager_required
def delete_shoe(shoe_id):
    db_ok, _ = check_db_connection()
    if not db_ok:
        flash('Database error: cannot delete record.', 'error')
        return redirect(url_for('manager.dashboard'))
    shoes_col = get_shoes_collection()
    if shoes_col is not None:
        try:
            try:
                query = {'_id': ObjectId(shoe_id)}
            except Exception:
                query = {'_id': shoe_id}
            shoe = shoes_col.find_one(query)
            res = shoes_col.delete_one(query)
            if res.deleted_count > 0:
                if shoe:
                    model = shoe.get('model') or {}
                    _safe_remove_upload(model.get('path') or shoe.get('model_path'))
                    for path in (shoe.get('preview_images') or {}).values():
                        _safe_remove_upload(path)
                flash('Shoe record deleted from inventory.', 'default')
            else:
                flash('Shoe record not found.', 'warning')
        except Exception as exc:
            flash(f'Delete failed: {str(exc)}', 'error')
    return redirect(url_for('manager.dashboard'))


@manager_bp.route('/api/products/<product_id>', methods=['PATCH'])
@manager_required
def update_product_api(product_id):
    """Manager-only metadata update endpoint. Upload replacement uses the form workflow."""
    data = request.get_json(silent=True) or {}
    allowed = {'shoe_name', 'description', 'category', 'gender', 'base_price', 'availability'}
    updates = {key: data[key] for key in allowed if key in data}
    if 'gender' in updates and updates['gender'] not in AUDIENCE_CATEGORIES:
        return jsonify({'success': False, 'error': 'Invalid audience category.'}), 400
    if 'category' in updates and updates['category'] not in SHOE_CATEGORIES:
        return jsonify({'success': False, 'error': 'Invalid shoe category.'}), 400
    if 'base_price' in updates:
        try:
            updates['base_price'] = float(updates['base_price'])
            if updates['base_price'] < 0:
                raise ValueError()
        except (TypeError, ValueError):
            return jsonify({'success': False, 'error': 'Price must be non-negative.'}), 400
        updates['price'] = updates['base_price']
    if 'shoe_name' in updates:
        updates['name'] = str(updates['shoe_name']).strip()
        updates['shoe_name'] = updates['name']
    if 'gender' in updates:
        updates['audience_category'] = updates['gender']
    if not updates:
        return jsonify({'success': False, 'error': 'No supported fields were supplied.'}), 400
    try:
        query = {'_id': ObjectId(product_id)}
    except Exception:
        query = {'_id': product_id}
    col = get_shoes_collection()
    result = col.update_one(query, {'$set': updates}) if col is not None else None
    if not result or not result.matched_count:
        return jsonify({'success': False, 'error': 'Product not found.'}), 404
    return jsonify({'success': True, 'message': 'Product information updated.'})
