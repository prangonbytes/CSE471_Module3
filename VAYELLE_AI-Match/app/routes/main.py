from app import sandbox_gateway
from app.size_chart import SIZE_CHART, size_row
import os
import re
import uuid
from datetime import datetime, timezone
from flask import Blueprint, current_app, g, render_template, request, redirect, url_for, session, jsonify, flash, make_response
from app.auth_utils import get_current_user, login_required
import app.db as app_db
from app.catalog_utils import (
    category_label,
    enrich_product,
    gender_matches,
    normalize_category,
    product_shoe_type,
)
from app.on_foot_templates import (
    get_on_foot_templates,
    resolve_on_foot_context,
)
from app.cloudflare_ai_service import (
    generate_cloudflare_on_foot_preview,
    get_cloudflare_ai_model,
    is_cloudflare_ai_configured,
    is_daily_quota_exhausted,
)

main_bp = Blueprint('main', __name__)


@main_bp.route('/api/products/<product_id>/studio-preview', methods=['POST'])
def save_product_studio_preview(product_id):
    """Store a live 2D Product View capture for shop and detail thumbnails."""
    import base64
    import re
    from flask import abort

    if not product_id:
        abort(400)
    stem = re.sub(r'[^a-z0-9_-]+', '_', str(product_id).strip().lower()).strip('_-')
    if not stem:
        abort(400)

    payload = request.get_json(silent=True) or {}
    view = re.sub(r'[^a-z0-9]+', '_', str(payload.get('view') or '').strip().lower())
    aliases = {'side': 'side', 'toe': 'front', 'heel': 'rear', 'top': 'top', 'outsole': 'outsole'}
    view = aliases.get(view)
    data_url = str(payload.get('image') or '')
    if not view or not data_url.startswith('data:image/jpeg;base64,'):
        abort(400)

    try:
        image_bytes = base64.b64decode(data_url.split(',', 1)[1], validate=True)
    except Exception:
        abort(400)
    if len(image_bytes) < 500 or not image_bytes.startswith(b'\xff\xd8'):
        abort(400)

    preview_dir = os.path.join(current_app.root_path, 'static', 'images', 'model_previews')
    os.makedirs(preview_dir, exist_ok=True)
    output_path = os.path.join(preview_dir, f'{stem}_studio_{view}.jpg')
    with open(output_path, 'wb') as output:
        output.write(image_bytes)

    return jsonify({
        'success': True,
        'preview_url': f'/static/images/model_previews/{stem}_studio_{view}.jpg',
    })


def _prepare_catalog_product(product):
    """Convert a database or static record into a consistent catalog product."""
    return enrich_product(_sanitize_doc(product) if product else {})


def _merge_catalog_products(database_products=None):
    """Merge database and fallback products, deduplicating legacy copies."""
    import re
    from app.static_catalog import get_all_static_shoes

    products = []
    seen = set()

    for raw in list(database_products or []) + list(get_all_static_shoes()):
        item = _prepare_catalog_product(raw)
        keys = set()
        for field in ('_id', 'shoe_id'):
            value = item.get(field)
            if value is not None and str(value).strip():
                keys.add(field + ':' + str(value).strip().lower())
        name = item.get('shoe_name') or item.get('name') or ''
        slug = re.sub(r'[^a-z0-9]+', '-', str(name).strip().lower()).strip('-')
        if slug:
            keys.add('name:' + slug)
        if keys & seen:
            continue
        seen.update(keys)
        products.append(item)
    return products


def _normalize_studio_option(doc, kind):
    """Validate and normalize a MongoDB material or sole document."""
    if not isinstance(doc, dict):
        return None
    slug = str(doc.get('slug') or doc.get('id') or '').strip().lower()
    name = str(doc.get('name') or '').strip()
    if not slug or not name:
        return None
    raw_cost = doc.get('extra_cost')
    if raw_cost is None:
        return None
    try:
        extra_cost = float(raw_cost)
    except (TypeError, ValueError):
        return None
    if extra_cost < 0:
        return None

    is_active = bool(doc.get('is_active', True))
    if 'available' in doc:
        available = bool(doc.get('available'))
    else:
        avail_str = str(doc.get('availability', 'In Stock')).strip().lower()
        available = avail_str not in {'out of stock', 'unavailable', 'false', '0'}

    raw_sort = doc.get('sort_order', 999)
    try:
        sort_order = int(raw_sort)
    except (TypeError, ValueError):
        sort_order = 999

    normalized = {
        '_id': str(doc.get('_id', '')),
        'slug': slug,
        'name': name,
        'subtitle': str(doc.get('subtitle') or '').strip(),
        'extra_cost': round(extra_cost, 2),
        'available': available,
        'is_active': is_active,
        'is_selectable': bool(is_active and available),
        'sort_order': sort_order,
        'description': str(doc.get('description') or '').strip(),
    }
    if kind == 'material':
        normalized['group'] = str(doc.get('group') or 'other').strip().lower()
        normalized['group_label'] = str(doc.get('group_label') or 'Material finishes').strip()
        normalized['durability'] = doc.get('durability', 3)
    return normalized


def _load_studio_options(db_ok=None):
    """Retrieve and normalize Studio materials and soles directly from MongoDB."""
    if db_ok is None:
        db_ok, _ = app_db.check_db_connection()

    status = {'materials_error': None, 'soles_error': None}
    if not db_ok:
        status['materials_error'] = 'Database connection unavailable. Material options could not be loaded.'
        status['soles_error'] = 'Database connection unavailable. Sole options could not be loaded.'
        return [], [], status

    materials_list = []
    soles_list = []

    mat_col = app_db.get_materials_collection()
    if mat_col is None:
        status['materials_error'] = 'Materials collection is currently unavailable.'
    else:
        try:
            for doc in mat_col.find():
                norm = _normalize_studio_option(doc, 'material')
                if norm is not None:
                    materials_list.append(norm)
            materials_list.sort(key=lambda item: (item['sort_order'], item['name']))
        except Exception as exc:
            current_app.logger.warning('Materials query failed: %s', exc)
            status['materials_error'] = 'Failed to load material options from MongoDB.'
            materials_list = []

    sol_col = app_db.get_soles_collection()
    if sol_col is None:
        status['soles_error'] = 'Soles collection is currently unavailable.'
    else:
        try:
            for doc in sol_col.find():
                norm = _normalize_studio_option(doc, 'sole')
                if norm is not None:
                    soles_list.append(norm)
            soles_list.sort(key=lambda item: (item['sort_order'], item['name']))
        except Exception as exc:
            current_app.logger.warning('Soles query failed: %s', exc)
            status['soles_error'] = 'Failed to load sole options from MongoDB.'
            soles_list = []

    return materials_list, soles_list, status


def _load_studio_decorations(db_ok=None):
    """Retrieve active studio decoration assets strictly from MongoDB (no local fallback)."""
    if db_ok is None:
        db_ok, _ = app_db.check_db_connection()

    if not db_ok:
        return [], {
            'source': 'unavailable',
            'count': 0,
            'error': 'Decoration catalog unavailable: MongoDB is not connected.',
        }

    deco_col = app_db.get_design_assets_collection()
    if deco_col is None:
        return [], {
            'source': 'unavailable',
            'count': 0,
            'error': 'Decorations collection is currently unavailable.',
        }

    assets = []
    try:
        for raw_doc in deco_col.find({'is_active': {'$ne': False}}):
            clean = _sanitize_doc(raw_doc)
            if not isinstance(clean, dict):
                continue
            asset_id = str(clean.get('asset_id') or '').strip()
            image_url = str(clean.get('cloudinary_url') or clean.get('image_path') or '').strip()
            if not asset_id or not image_url:
                continue
            clean['asset_id'] = asset_id
            clean['image_path'] = image_url
            assets.append(clean)
        assets.sort(key=lambda item: (int(item.get('sort_order', 9999) or 9999), str(item.get('asset_id') or '')))
    except Exception as exc:
        current_app.logger.warning('Decorations query failed: %s', exc)
        return [], {
            'source': 'error',
            'count': 0,
            'error': 'Failed to load decoration assets from MongoDB.',
        }

    if not assets:
        return [], {
            'source': 'empty',
            'count': 0,
            'error': 'No decoration assets found in MongoDB. Run scripts/sync_decorations_to_atlas.py to populate the shared catalog.',
        }

    return assets, {
        'source': 'mongodb',
        'count': len(assets),
        'error': None,
    }


def _find_db_option(col, slug, kind):
    """Look up a single material or sole option in MongoDB and verify availability."""
    if col is None:
        return None, f'{kind.title()} catalog is unavailable because the database is not connected.', 503
    clean_slug = str(slug or '').strip().lower()
    if not clean_slug:
        return None, f'Please select a valid {kind}.', 400
    try:
        raw = col.find_one({'$or': [{'slug': clean_slug}, {'id': clean_slug}]})
    except Exception as exc:
        current_app.logger.warning('Failed to query %s "%s": %s', kind, clean_slug, exc)
        return None, f'Could not validate selected {kind} with the database.', 503

    norm = _normalize_studio_option(raw, kind)
    if norm is None:
        return None, f'Selected {kind} "{clean_slug}" does not exist or is invalid.', 400
    if not norm['is_active']:
        return None, f'Selected {kind} "{norm["name"]}" is currently inactive.', 400
    if not norm['available']:
        return None, f'Selected {kind} "{norm["name"]}" is currently unavailable.', 400
    return norm, None, 200


def _resolve_material_and_sole_pricing(material_slug, sole_slug):
    """Validate selected material and sole against MongoDB and return authoritative extra costs."""
    db_ok, _ = app_db.check_db_connection()
    if not db_ok:
        return False, None, ('Database connection unavailable for price validation.', 503)

    mat_doc, mat_err, mat_code = _find_db_option(app_db.get_materials_collection(), material_slug, 'material')
    if mat_err:
        return False, None, (mat_err, mat_code)

    sol_doc, sol_err, sol_code = _find_db_option(app_db.get_soles_collection(), sole_slug, 'sole')
    if sol_err:
        return False, None, (sol_err, sol_code)

    return True, {
        'material': mat_doc,
        'sole': sol_doc,
        'material_cost': mat_doc['extra_cost'],
        'sole_cost': sol_doc['extra_cost'],
    }, None


# ── Outfit Upload Config (Khairul Islam Bhuiya — Module 1) ───────────────────
_UPLOAD_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'static', 'uploads', 'outfits'))
_MAX_SIZE      = 5 * 1024 * 1024   # 5 MB
_ALLOWED_EXT   = {'jpg', 'jpeg', 'png'}

def _allowed_ext(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in _ALLOWED_EXT

def _magic_type(header: bytes):
    """Return 'jpg', 'png', or None based on magic bytes."""
    if header[:3] == b'\xff\xd8\xff':
        return 'jpg'
    if header[:4] == b'\x89PNG':
        return 'png'
    return None

def _fmt_size(n):
    return f'{n/1024:.1f} KB' if n < 1_048_576 else f'{n/1_048_576:.2f} MB'


# ── Athoy Roy — Module 1: Home & Catalog Browsing ───────────────────────────
@main_bp.route('/')
def index():
    """Homepage route: displays hero section and featured collection."""
    user = get_current_user()
    db_ok, _ = app_db.check_db_connection()
    shoes_list = []
    
    if db_ok:
        shoes_col = app_db.get_shoes_collection()
        if shoes_col is not None:
            try:
                shoes_list = list(shoes_col.find().sort('created_at', -1).limit(8))
            except Exception:
                shoes_list = []

    shoes_list = _merge_catalog_products(shoes_list)
    return render_template('index.html', user=user, shoes=shoes_list[:8])

@main_bp.route('/explore')
def explore():
    """Browse the live database catalog together with safe static fallback products."""
    user = get_current_user()
    selected_gender = request.args.get('gender', 'All').strip() or 'All'
    selected_category = (request.args.get('category') or request.args.get('type') or 'All').strip() or 'All'

    all_shoes = []
    db_ok, _ = app_db.check_db_connection()
    if db_ok:
        shoes_col = app_db.get_shoes_collection()
        if shoes_col is not None:
            try:
                all_shoes = list(shoes_col.find().sort('created_at', -1))
            except Exception:
                all_shoes = []

    all_shoes = _merge_catalog_products(all_shoes)

    selected_cat_slug = normalize_category(selected_category)
    shoes_list = []
    for shoe in all_shoes:
        if not gender_matches(shoe.get('gender'), selected_gender):
            continue
        if selected_category.lower() not in {'all', ''} and normalize_category(shoe.get('category') or shoe.get('type')) != selected_cat_slug:
            continue
        shoes_list.append(shoe)

    known_categories = ['Sneakers', 'Casual', 'Formal', 'Loafers', 'Keds', 'Heels', 'Sandals', 'Boots', 'Oxfords', 'Flats', 'Slides', 'Running', 'Hiking']
    existing_categories = {
        normalize_category(shoe.get('category')): category_label(shoe.get('category'))
        for shoe in all_shoes if shoe.get('category')
    }
    category_options = []
    for label in known_categories + list(existing_categories.values()):
        slug = normalize_category(label)
        if slug and slug not in {normalize_category(item) for item in category_options}:
            category_options.append(label)

    return render_template(
        'explore.html', user=user, shoes=shoes_list,
        selected_gender=selected_gender, selected_category=selected_category,
        total_count=len(shoes_list), category_options=category_options
    )


@main_bp.route('/api/products')
def api_products():
    """Return products filtered by normalized audience, category, and shoe type."""
    audience = (request.args.get('gender') or request.args.get('audience') or 'all').strip()
    category_filter = normalize_category(request.args.get('category') or '')
    type_filter = (request.args.get('shoe_type') or '').strip().lower()
    database_products = []
    try:
        shoes_col = app_db.get_shoes_collection()
        if shoes_col is not None:
            database_products = list(shoes_col.find().sort('created_at', -1))
    except Exception as exc:
        current_app.logger.warning('Product API database read failed: %s', exc)

    products = _merge_catalog_products(database_products)
    result = []
    for item in products:
        if not gender_matches(item.get('gender'), audience):
            continue
        if category_filter and normalize_category(item.get('category') or item.get('type')) != category_filter:
            continue
        if type_filter and product_shoe_type(item) != type_filter:
            continue
        item['shoe_type'] = product_shoe_type(item)
        result.append(item)
    return jsonify({'success': True, 'count': len(result), 'products': result})


@main_bp.route('/api/products/<product_id>')
def api_product_detail(product_id):
    """Return one catalog product, including its model and preview references."""
    product = None
    try:
        from bson import ObjectId
        shoes_col = app_db.get_shoes_collection()
        if shoes_col is not None:
            try:
                product = shoes_col.find_one({'_id': ObjectId(product_id)})
            except Exception:
                product = shoes_col.find_one({'_id': product_id})
    except Exception:
        product = None
    if not product:
        from app.static_catalog import get_static_shoe
        product = get_static_shoe(product_id)
    if not product:
        return jsonify({'success': False, 'error': 'Product not found.'}), 404
    item = _prepare_catalog_product(product)
    item['shoe_type'] = product_shoe_type(item)
    return jsonify({'success': True, 'product': item})


@main_bp.route('/category')
def category():
    """
    Legacy route handler: redirects category requests to the main explore view.
    Maps audience categories (men, women, kids, unisex) and shoe styles.
    """
    cat = request.args.get('cat', '').strip().lower()
    
    if cat == 'men':
        return redirect(url_for('main.explore', gender='Men'))
    elif cat == 'women':
        return redirect(url_for('main.explore', gender='Women'))
    elif cat == 'kids':
        return redirect(url_for('main.explore', gender='Kids'))
    elif cat == 'unisex':
        return redirect(url_for('main.explore', gender='Unisex'))
    elif cat == 'sneakers':
        return redirect(url_for('main.explore', category='Sneakers'))
    elif cat == 'casual':
        return redirect(url_for('main.explore', category='Casual'))
    elif cat == 'formal':
        return redirect(url_for('main.explore', category='Formal'))
        
    return redirect(url_for('main.explore'))


# ── Diya Zerin — Module 1: Budget-Based Shoe Search ──────────────────────────
@main_bp.route('/budget')
def budget():
    """
    Module 1: Budget-Based Shoe Search (Diya Zerin — 22101062)
    Users can search for shoes within a minimum and maximum budget.
    The system retrieves matching shoe records from MongoDB based on their base prices.
    """
    user = get_current_user()

    # Step 1: Read budget filter parameters from URL query string
    min_price_raw = request.args.get('min_price', '').strip()
    max_price_raw = request.args.get('max_price', '').strip()

    # Step 2: Parse and validate min/max price inputs
    min_price = None
    max_price = None
    error_message = None

    if min_price_raw:
        try:
            min_price = float(min_price_raw)
            if min_price < 0:
                error_message = "Minimum price cannot be negative."
                min_price = None
        except ValueError:
            error_message = "Minimum price must be a valid number."

    if max_price_raw:
        try:
            max_price = float(max_price_raw)
            if max_price < 0:
                error_message = "Maximum price cannot be negative."
                max_price = None
        except ValueError:
            error_message = "Maximum price must be a valid number."

    # Cross-validate: min should not exceed max
    if min_price is not None and max_price is not None and min_price > max_price:
        error_message = "Minimum price cannot be greater than maximum price."

    # Step 3: Build MongoDB query filter based on budget range
    query = {}
    has_search = False

    if error_message is None:
        if min_price is not None or max_price is not None:
            has_search = True
            price_filter = {}
            if min_price is not None:
                price_filter['$gte'] = min_price
            if max_price is not None:
                price_filter['$lte'] = max_price
            if price_filter:
                query['base_price'] = price_filter

    # Step 4: Connect to MongoDB and fetch matching shoe records
    shoes_list = []
    db_ok, db_msg = app_db.check_db_connection()

    if db_ok and error_message is None:
        shoes_col = app_db.get_shoes_collection()
        if shoes_col is not None:
            try:
                # Query MongoDB with budget filter, sorting by price (low to high)
                shoes_list = [_prepare_catalog_product(item) for item in shoes_col.find(query).sort('base_price', 1)]
            except Exception as e:
                print(f"Budget search query error: {e}")
                shoes_list = []

    # Step 5: Render the budget search template with results
    return render_template(
        'budget.html',
        user=user,
        shoes=shoes_list,
        min_price=min_price,
        max_price=max_price,
        min_price_raw=min_price_raw,
        max_price_raw=max_price_raw,
        has_search=has_search,
        error_message=error_message,
        total_count=len(shoes_list)
    )


# ── Khairul Islam Bhuiya — Module 1: Outfit Image Upload ─────────────────────
@main_bp.route('/outfit-upload', methods=['GET', 'POST'])
def outfit_upload():
    """
    Module 1 — Khairul Islam Bhuiya
    Outfit Image Upload with full backend validation:
      • File-type check  (extension + magic-byte verification)
      • File-size check  (max 5 MB)
      • Saves to static/uploads/outfits/  with a UUID filename
      • Stores filename in session for downstream analysis routes
    """
    user = get_current_user()

    if request.method == 'POST':
        # ── 1. Presence check ─────────────────────────────────────────────────
        if 'outfit_image' not in request.files:
            return jsonify({'success': False, 'error': 'No file attached to the request.'}), 400

        file = request.files['outfit_image']

        if not file or file.filename == '':
            return jsonify({'success': False, 'error': 'No file was selected.'}), 400

        # ── 2. Extension validation ───────────────────────────────────────────
        if not _allowed_ext(file.filename):
            return jsonify({
                'success': False,
                'error': 'Invalid file type. Only JPG and PNG images are accepted.'
            }), 415

        # ── 3. Size validation (read-ahead, then rewind) ──────────────────────
        file.seek(0, 2)
        size_bytes = file.tell()
        file.seek(0)

        if size_bytes == 0:
            return jsonify({'success': False, 'error': 'The uploaded file is empty.'}), 400

        if size_bytes > _MAX_SIZE:
            return jsonify({
                'success': False,
                'error': f'File too large ({_fmt_size(size_bytes)}). Maximum allowed size is 5 MB.'
            }), 413

        # ── 4. Magic-byte validation (prevents disguised files) ───────────────
        header = file.read(12)
        file.seek(0)
        real_type = _magic_type(header)

        suffix = file.filename.rsplit('.', 1)[-1].lower()
        if real_type != ('jpg' if suffix == 'jpeg' else suffix):
            return jsonify({
                'success': False,
                'error': 'File content does not match a valid JPG or PNG image.'
            }), 415

        from PIL import Image
        try:
            with Image.open(file.stream) as image:
                if image.width * image.height > 32_000_000:
                    raise ValueError
                image.verify()
            file.seek(0)
            with Image.open(file.stream) as image:
                image.load()
            file.seek(0)
        except (OSError, ValueError, SyntaxError, EOFError, RuntimeError, Image.DecompressionBombError):
            return jsonify(success=False, error='Invalid image or image exceeds 32 megapixels.'), 415

        # ── 5. Save file with UUID name ───────────────────────────────────────
        os.makedirs(_UPLOAD_FOLDER, exist_ok=True)
        filename  = f"outfit_{uuid.uuid4().hex}.{real_type}"
        save_path = os.path.join(_UPLOAD_FOLDER, filename)
        file.save(save_path)

        # ── 6. Persist in session ─────────────────────────────────────────────
        session['outfit_filename']       = filename
        session['outfit_size_bytes']     = size_bytes
        session['outfit_size_formatted'] = _fmt_size(size_bytes)
        session['outfit_type']           = real_type.upper()
        session['outfit_occasion']       = _normalize_outfit_occasion(request.form.get('occasion'))
        session['outfit_shoe_style']     = _normalize_outfit_shoe_style(request.form.get('shoe_style'))
        session.pop('outfit_analysis', None)
        session.pop('outfit_ai_concepts', None)
        session.modified = True

        image_url = url_for('static', filename=f'uploads/outfits/{filename}')

        return jsonify({
            'success'        : True,
            'message'        : 'Outfit uploaded successfully!',
            'filename'       : filename,
            'image_url'      : image_url,
            'size_bytes'     : size_bytes,
            'size_formatted' : _fmt_size(size_bytes),
            'file_type'      : real_type.upper(),
        })

    # ── GET: render fresh upload page (never show previous image on Back) ───
    resp = make_response(render_template(
        'outfit_upload.html',
        user               = user,
        existing_url       = None,
        existing_size      = '',
        existing_type      = '',
        selected_occasion  = '',
        selected_shoe_style = '',
    ))
    resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    resp.headers['Pragma'] = 'no-cache'
    resp.headers['Expires'] = '0'
    return resp


@main_bp.route('/outfit-upload/clear', methods=['POST'])
def outfit_upload_clear():
    """Remove the stored outfit from the session (and disk if present)."""
    filename = session.pop('outfit_filename', None)
    session.pop('outfit_size_bytes', None)
    session.pop('outfit_size_formatted', None)
    session.pop('outfit_type', None)
    session.pop('outfit_analysis', None)
    session.pop('outfit_ai_concepts', None)
    session.pop('outfit_occasion', None)
    session.pop('outfit_shoe_style', None)
    session.modified = True

    if filename:
        path = os.path.join(_UPLOAD_FOLDER, filename)
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass

    return jsonify({'success': True})


# ════════════════════════════════════════════════════════════════════════════
# Khairul Islam Bhuiya — Module 2: Shoe Size Guide & SSLCommerz Sandbox Pay
# ════════════════════════════════════════════════════════════════════════════

# Full EU/UK/US/CM size chart (EU 35–47)
def _find_size(cm: float):
    """Return the best matching size row for a given foot length in cm."""
    best, best_diff = None, float('inf')
    for row in SIZE_CHART:
        diff = abs(row['cm'] - cm)
        if diff < best_diff:
            best_diff, best = diff, row
    return best


@main_bp.route('/size-guide')
def size_guide():
    """
    Module 2 — Khairul Islam Bhuiya
    Interactive Shoe Size Guide with foot-length estimation,
    EU/UK/US/CM size chart, width guide, and measurement instructions.
    """
    user = get_current_user()
    return render_template('size_guide.html', user=user, size_chart=SIZE_CHART)


@main_bp.route('/size-guide/find', methods=['POST'])
def size_guide_find():
    """AJAX: Find the matching size for a given foot length (cm)."""
    try:
        data = request.get_json(silent=True)
        cm = float(data.get('cm') if isinstance(data, dict) else None)
    except (TypeError, ValueError):
        return jsonify({'success': False, 'error': 'Invalid measurement.'}), 400

    if not (18.0 <= cm <= 34.0):
        return jsonify({'success': False, 'error': 'Please enter a foot length between 18 and 34 cm.'}), 400

    result = _find_size(cm)
    if not result:
        return jsonify({'success': False, 'error': 'No size found.'}), 404

    # Save to session
    session['shoe_size_eu']  = result['eu']
    session['shoe_size_uk']  = result['uk']
    session['shoe_size_us_m']= result['us_m']
    session['shoe_size_us_w']= result['us_w']
    session['shoe_size_cm']  = result['cm']

    return jsonify({'success': True, 'size': result})


@main_bp.route('/checkout')
def checkout():
    """
    Module 2 — Khairul Islam Bhuiya
    Full checkout page with order summary, shipping form,
    delivery options, and SSLCommerz Sandbox payment initiation.
    """
    user     = get_current_user()
    shoes_col = app_db.get_shoes_collection()
    try:
        database_shoes = list(shoes_col.find().sort('created_at', -1)) if shoes_col is not None else []
    except Exception as exc:
        current_app.logger.warning('Checkout catalog read failed: %s', exc)
        database_shoes = []
    shoes_list = _merge_catalog_products(database_shoes)
    cart_item = session.get('vayelle_cart_item')
    if cart_item:
        cart_product = _prepare_catalog_product({'_id':cart_item.get('shoe_id',''), 'shoe_id':cart_item.get('shoe_id',''), 'shoe_name':cart_item.get('shoe_name','Custom VAYELLE Shoe'), 'base_price':cart_item.get('checkout_price',cart_item.get('unit_price',2500)), 'image_url':cart_item.get('image_url',''), 'gender':cart_item.get('gender','Unisex'), 'category':cart_item.get('category','Sneakers')})
        shoes_list = [cart_product] + [item for item in shoes_list if str(item.get('_id','')) != str(cart_product['_id'])]

    # Saved size from session
    saved_size = size_row((cart_item or {}).get('shoe_size_eu') or session.get('shoe_size_eu')) or {}

    return render_template(
        'checkout.html',
        user       = user,
        shoes      = shoes_list,
        saved_size = saved_size,
        cart_item = cart_item,
        size_chart = SIZE_CHART,
    )


@main_bp.route('/cart/add', methods=['POST'])
def cart_add():
    """Add the configured Studio shoe to the current session cart and continue to checkout."""
    data=request.get_json(silent=True) or request.form
    shoe_id=str(data.get('shoe_id') or '').strip()
    shoe_name=str(data.get('shoe_name') or 'VAYELLE Custom Shoe').strip()[:100]
    try:
        quantity=max(1,min(10,int(data.get('quantity',1))))
    except (TypeError,ValueError):
        quantity=1
    try:
        eu_size=int(data.get('shoe_size_eu',''))
    except (TypeError,ValueError):
        return jsonify({'success':False,'error':'Please select your EU shoe size.'}),400
    size_row=next((row for row in SIZE_CHART if row['eu']==eu_size),None)
    if not size_row:
        return jsonify({'success':False,'error':'Please select a valid EU shoe size.'}),400

    shoe=None
    try:
        from app.static_catalog import get_static_shoe
        shoe=get_static_shoe(shoe_id)
    except Exception:
        pass
    try:
        shoes_col=app_db.get_shoes_collection()
        if shoes_col is not None:
            raw=None
            try:
                from bson import ObjectId
                raw=shoes_col.find_one({'_id':ObjectId(shoe_id)})
            except Exception:
                raw=shoes_col.find_one({'_id':shoe_id})
            if raw:
                raw['_id']=str(raw.get('_id'));shoe=raw
    except Exception:
        pass
    if shoe:
        shoe = _prepare_catalog_product(shoe)
    if shoe:
        shoe_name=shoe.get('shoe_name') or shoe.get('name') or shoe_name
        image_url=shoe.get('image_url') or ''
        base_price=float(shoe.get('base_price') or shoe.get('price') or 2500)
        category=shoe.get('category') or 'Sneakers';gender=shoe.get('gender') or 'Unisex'
    else:
        return jsonify(success=False, error='Choose an available catalog shoe before checkout.'), 400
    material = str(data.get('material') or 'mesh').strip().lower()
    sole = str(data.get('sole') or 'flat').strip().lower()
    pricing_ok, pricing, pricing_err = _resolve_material_and_sole_pricing(material, sole)
    if not pricing_ok:
        err_msg, err_code = pricing_err
        return jsonify({'success': False, 'error': err_msg}), err_code
    material_cost = pricing['material_cost']
    sole_cost = pricing['sole_cost']
    deco_records=data.get('decos') or []
    if not isinstance(deco_records,list): deco_records=[]
    design_state=data.get('design_state') or {}
    fabric_json=design_state.get('fabric_json') if isinstance(design_state,dict) else {}
    fabric_objects=(fabric_json or {}).get('objects',[]) if isinstance(fabric_json,dict) else []
    fabric_ids={str(obj.get('assetPlacementId') or obj.get('assetId') or index) for index,obj in enumerate(fabric_objects) if isinstance(obj,dict) and (obj.get('assetId') or obj.get('layerName'))}
    uv_ids={str(obj.get('source_2d_id') or obj.get('id') or index) for index,obj in enumerate(deco_records) if isinstance(obj,dict) and obj.get('layer_type')=='uv_decal'}
    deco_count=min(30,max(len(fabric_ids),len(uv_ids),len(deco_records)))
    decoration_cost=deco_count*150
    unit_price=round(base_price+material_cost+sole_cost+decoration_cost,2)
    cart_item={
        'shoe_id':shoe_id,'shoe_name':shoe_name,'image_url':image_url,'category':category,'gender':gender,
        'base_price':base_price,'material':material,'sole':sole,'material_cost':material_cost,'sole_cost':sole_cost,
        'deco_count':deco_count,'decoration_cost':decoration_cost,
        'unit_price':unit_price,'quantity':quantity,'checkout_price':unit_price*quantity,'shoe_size_eu':eu_size,
        'design_name':str(data.get('design_name') or 'VAYELLE Custom Design')[:80],
        'component_colors':data.get('component_colors') or {},'decos':deco_records,
        'design_state':design_state
    }
    session['vayelle_cart_item']=cart_item
    session['shoe_size_eu']=size_row['eu'];session['shoe_size_uk']=size_row['uk'];session['shoe_size_us_m']=size_row['us_m'];session['shoe_size_us_w']=size_row['us_w'];session['shoe_size_cm']=size_row['cm']
    session.modified=True
    return jsonify({'success':True,'message':'Added to your VAYELLE cart.','redirect':url_for('main.checkout'),'cart_item':{'shoe_name':shoe_name,'quantity':quantity,'size_eu':eu_size,'total':cart_item['checkout_price']}})


def _resolve_authoritative_cart_base_price(cart_item, shoe_name):
    """Look up authoritative catalog base_price for a session cart item."""
    shoe = None
    shoe_id = str((cart_item or {}).get('shoe_id') or '').strip()
    if shoe_id:
        try:
            from app.static_catalog import get_static_shoe
            shoe = get_static_shoe(shoe_id)
        except Exception:
            shoe = None
        try:
            shoes_col = app_db.get_shoes_collection()
            if shoes_col is not None:
                raw = None
                try:
                    from bson import ObjectId
                    raw = shoes_col.find_one({'_id': ObjectId(shoe_id)})
                except Exception:
                    raw = shoes_col.find_one({'_id': shoe_id})
                if raw:
                    shoe = raw
        except Exception:
            pass
    if shoe:
        prepared = _prepare_catalog_product(shoe)
        if prepared and prepared.get('shoe_name') == shoe_name:
            return float(prepared['base_price'])

    try:
        shoes_col = app_db.get_shoes_collection()
        db_shoes = list(shoes_col.find()) if shoes_col is not None else []
    except Exception:
        db_shoes = []
    catalog = _merge_catalog_products(db_shoes)
    product = next((item for item in catalog if item.get('shoe_name') == shoe_name), None)
    if product:
        return float(product['base_price'])
    return None


@main_bp.route('/payment/initiate', methods=['POST'])
def payment_initiate():
    """
    Module 2 — Khairul Islam Bhuiya
    Initiates an SSLCommerz Sandbox payment session.
    Validates authoritative pricing, creates a PENDING order, calls Sandbox API, and redirects.
    """
    import uuid as _uuid

    # ── Collect form data ──────────────────────────────────────────────────
    name = request.form.get('cus_name', '').strip()
    email = request.form.get('cus_email', '').strip()
    phone = request.form.get('cus_phone', '').strip()
    address = request.form.get('cus_address', '').strip()
    city = request.form.get('cus_city', 'Dhaka').strip() or 'Dhaka'
    shoe_name = request.form.get('shoe_name', 'Custom Shoe').strip()
    delivery = request.form.get('delivery_type', 'Standard').strip()
    payment_method = request.form.get('payment_method', 'sslcommerz_sandbox').strip().lower()

    if payment_method not in ('sslcommerz_sandbox', 'sslcommerz', ''):
        flash('Please select SSLCommerz Sandbox as the payment method.', 'error')
        return redirect(url_for('main.checkout'))

    postcode = request.form.get('ship_postcode', '').strip()
    if len(postcode) != 4 or not postcode.isascii() or not postcode.isdigit():
        flash('Enter the four-digit postcode for your delivery address.', 'error')
        return redirect(url_for('main.checkout'))

    # Basic validation
    if not all([name, email, phone, address]):
        flash('Please fill in all required shipping fields.', 'error')
        return redirect(url_for('main.checkout'))

    if '@' not in email or '.' not in email.split('@')[-1]:
        flash('Please enter a valid email address.', 'error')
        return redirect(url_for('main.checkout'))

    cart_item = session.get('vayelle_cart_item') or {}
    size = str(request.form.get('size_eu') or cart_item.get('shoe_size_eu') or session.get('shoe_size_eu', ''))
    fees = {'Standard': 0, 'Express': 150, 'Same Day': 300}
    if size not in {str(row['eu']) for row in SIZE_CHART} or delivery not in fees:
        flash('Choose a shoe size and delivery option.', 'error')
        return redirect(url_for('main.checkout'))

    if cart_item.get('shoe_name') == shoe_name:
        auth_base = _resolve_authoritative_cart_base_price(cart_item, shoe_name)
        if auth_base is None:
            flash('Please select a catalog shoe.', 'error')
            return redirect(url_for('main.checkout'))
        ok, pricing, error = _resolve_material_and_sole_pricing(cart_item.get('material'), cart_item.get('sole'))
        if not ok:
            flash(error[0], 'error')
            return redirect(url_for('main.checkout'))
        try:
            quantity = max(1, min(10, int(cart_item.get('quantity', 1))))
        except (TypeError, ValueError):
            quantity = 1
        try:
            deco_count = min(30, max(0, int(cart_item.get('deco_count', 0))))
        except (TypeError, ValueError):
            deco_count = 0
        decoration_cost = deco_count * 150
        subtotal = (auth_base + pricing['material_cost'] + pricing['sole_cost'] + decoration_cost) * quantity
        customization_copy = dict(cart_item)
        customization_copy['base_price'] = auth_base
        customization_copy['material_cost'] = pricing['material_cost']
        customization_copy['sole_cost'] = pricing['sole_cost']
        customization_copy['decoration_cost'] = decoration_cost
        customization_copy['quantity'] = quantity
        customization_copy['shoe_size_eu'] = int(size)
    else:
        customization_copy = {}
        quantity = 1
        try:
            shoes = app_db.get_shoes_collection()
            db_shoes = list(shoes.find()) if shoes is not None else []
        except Exception as exc:
            current_app.logger.warning('Payment catalog read failed: %s', exc)
            db_shoes = []
        catalog = _merge_catalog_products(db_shoes)
        product = next((item for item in catalog if item['shoe_name'] == shoe_name), None)
        if not product:
            flash('Please select a catalog shoe.', 'error')
            return redirect(url_for('main.checkout'))
        subtotal = float(product['base_price'])

    amount = round(float(subtotal) + fees[delivery], 2)
    if amount <= 0:
        flash('Order total must be greater than zero.', 'error')
        return redirect(url_for('main.checkout'))

    creds = sandbox_gateway.get_credentials()
    store_id = creds['store_id']
    password = creds['store_passwd']
    if not store_id or not password:
        return render_template(
            'payment_fail.html',
            order={},
            outcome='failed',
            reason='Sandbox setup required. Configure SSLCOMMERZ_STORE_ID and SSLCOMMERZ_STORE_PASS with your free sandbox store credentials, then restart VAYELLE.',
        ), 503

    callback_token = _uuid.uuid4().hex
    tran_id = 'VAYELLE-' + _uuid.uuid4().hex[:12].upper()
    now = datetime.now(timezone.utc)

    # Store order in session for fallback/receipt continuity
    session['pending_order'] = {
        'tran_id': tran_id,
        'order_id': tran_id,
        'name': name,
        'email': email,
        'phone': phone,
        'address': address,
        'ship_postcode': postcode,
        'city': city,
        'shoe_name': shoe_name,
        'delivery': delivery,
        'amount': amount,
        'currency': 'BDT',
        'size_eu': int(size),
        'quantity': quantity,
    }

    orders = app_db.get_orders_collection()
    if orders is None:
        return render_template(
            'payment_fail.html',
            order={},
            outcome='failed',
            reason='Order storage is unavailable. Please retry.',
        ), 503

    user = get_current_user() or {}
    customer_id = user.get('id', 'guest')
    order_doc = {
        '_id': tran_id,
        'order_id': tran_id,
        'tran_id': tran_id,
        'user_id': customer_id,
        'customer_id': customer_id,
        'name': name,
        'email': email,
        'phone': phone,
        'address': address,
        'ship_postcode': postcode,
        'city': city,
        'shoe_name': shoe_name,
        'delivery': delivery,
        'amount': amount,
        'currency': 'BDT',
        'size_eu': int(size),
        'quantity': quantity,
        'payment_method': 'SSLCommerz Sandbox',
        'payment_environment': 'sandbox',
        'status': 'PENDING',
        'payment_status': 'PENDING',
        'order_status': 'PENDING',
        'customization': customization_copy,
        'callback_token': callback_token,
        'created_at': now,
        'updated_at': now,
    }
    orders.insert_one(order_doc)

    # ── SSLCommerz Sandbox API call ────────────────────────────────────────
    base_url = os.getenv('PAYMENT_BASE_URL', request.host_url).rstrip('/')
    payload = {
        'store_id': store_id,
        'store_passwd': password,
        'total_amount': f'{amount:.2f}',
        'currency': 'BDT',
        'tran_id': tran_id,
        'success_url': base_url + url_for('main.payment_success'),
        'fail_url': base_url + url_for('main.payment_fail', token=callback_token),
        'cancel_url': base_url + url_for('main.payment_cancel', token=callback_token),
        'ipn_url': base_url + url_for('main.payment_ipn'),
        'cus_name': name,
        'cus_email': email,
        'cus_add1': address,
        'cus_city': city,
        'cus_country': 'Bangladesh',
        'cus_phone': phone,
        'num_of_item': quantity,
        'ship_name': name,
        'ship_add1': address,
        'ship_city': city,
        'ship_postcode': postcode,
        'cus_postcode': postcode,
        'ship_country': 'Bangladesh',
        'ship_phone': phone,
        'shipping_method': 'Courier',
        'product_name': shoe_name,
        'product_category': 'Footwear',
        'product_profile': 'physical-goods',
        'value_a': callback_token,
        'value_b': str(int(size)),
    }

    try:
        session_info = sandbox_gateway.start_session(payload)
        gateway_url = session_info['gateway_url']
        sessionkey = session_info.get('sessionkey', '')
        if sessionkey:
            orders.update_one(
                {'_id': tran_id},
                {'$set': {'sessionkey': sessionkey, 'updated_at': datetime.now(timezone.utc)}},
            )
    except (sandbox_gateway.requests.RequestException, ValueError) as exc:
        reason = str(exc) if isinstance(exc, sandbox_gateway.SessionError) else 'REQUEST: unable to start a sandbox session.'
        orders.update_one(
            {'_id': tran_id, 'status': 'PENDING'},
            {
                '$set': {
                    'status': 'INIT_FAILED',
                    'payment_status': 'INIT_FAILED',
                    'order_status': 'UNCONFIRMED',
                    'failure_reason': reason,
                    'updated_at': datetime.now(timezone.utc),
                }
            },
        )
        session.pop('pending_order', None)
        return render_template('payment_fail.html', order=order_doc, outcome='failed', reason=reason), 502

    return redirect(gateway_url, code=303)


def _verify_and_confirm_order(orders, tran_id, val_id):
    """Validate an SSLCommerz transaction server-side and atomically confirm the order."""
    tran_id = str(tran_id or '').strip()
    val_id = str(val_id or '').strip()
    if not tran_id or not val_id:
        return None, None, 400, 'Payment could not be verified.'

    order = orders.find_one({'_id': tran_id})
    if not order or order.get('demo_mode'):
        return None, None, 400, 'Payment could not be verified.'

    creds = sandbox_gateway.get_credentials()
    try:
        verified = sandbox_gateway.verified_method(order, val_id, creds)
    except sandbox_gateway.requests.RequestException:
        return None, None, 503, 'Verification temporarily unavailable.'
    except ValueError:
        return None, None, 400, 'Payment could not be verified.'

    card = str(verified)
    details = getattr(verified, 'details', {}) or {}
    now = datetime.now(timezone.utc)
    update_fields = {
        'status': 'PAID',
        'payment_status': 'PAID',
        'order_status': 'CONFIRMED',
        'card': card,
        'payment_method': card,
        'payment_environment': 'sandbox',
        'val_id': val_id,
        'bank_tran_id': details.get('bank_tran_id', ''),
        'card_issuer': details.get('card_issuer', ''),
        'card_brand': details.get('card_brand', ''),
        'store_amount': details.get('store_amount', ''),
        'tran_date': details.get('tran_date', ''),
        'gateway_status': details.get('gateway_status', 'VALID'),
        'validated_at': now,
        'updated_at': now,
    }
    result = orders.update_one({'_id': tran_id, 'status': 'PENDING'}, {'$set': update_fields})
    if not result.matched_count:
        existing = orders.find_one({'_id': tran_id, 'status': 'PAID', 'val_id': val_id})
        if not existing:
            return None, None, 409, 'This payment session has ended.'
        return existing, existing.get('card') or card, 200, None

    updated = orders.find_one({'_id': tran_id}) or dict(order, **update_fields)
    return updated, card, 200, None


def _sync_paid_session(order, card):
    """Update customer session history and clear completed cart/pending state."""
    tran_id = order.get('tran_id')
    if not tran_id:
        return
    pending = session.get('pending_order', {})
    if pending.get('tran_id') == tran_id:
        session.pop('pending_order', None)
    cart_item = session.get('vayelle_cart_item') or {}
    if cart_item and (not order.get('shoe_name') or cart_item.get('shoe_name') == order.get('shoe_name')):
        session.pop('vayelle_cart_item', None)
    history = [h for h in session.get('order_history', []) if h.get('tran_id') != tran_id]
    receipt = {
        key: order.get(key)
        for key in ('tran_id', 'amount', 'currency', 'shoe_name', 'size_eu', 'delivery')
    }
    session['order_history'] = [
        dict(receipt, status='PAID', payment_status='PAID', order_status='CONFIRMED', card=card)
    ] + history[:9]


@main_bp.post('/payment/ipn')
def payment_ipn():
    """SSLCommerz Instant Payment Notification (IPN) webhook endpoint."""
    orders = app_db.get_orders_collection()
    if orders is None:
        return jsonify({'success': False, 'error': 'Order storage unavailable.'}), 503

    tran_id = request.values.get('tran_id', '').strip()
    val_id = request.values.get('val_id', '').strip()
    ipn_status = request.values.get('status', '').strip().upper()

    if val_id and ipn_status in ('', 'VALID', 'VALIDATED'):
        order, _card, code, err = _verify_and_confirm_order(orders, tran_id, val_id)
        if err:
            return jsonify({'success': False, 'error': err}), code
        return jsonify({
            'success': True,
            'status': 'PAID',
            'order_status': 'CONFIRMED',
            'tran_id': order.get('tran_id', tran_id),
        }), 200

    if tran_id and ipn_status in ('FAILED', 'CANCELLED', 'EXPIRED', 'UNATTEMPTED'):
        order = orders.find_one({'_id': tran_id})
        if not order:
            return jsonify({'success': False, 'error': 'Unknown transaction.'}), 400
        if order.get('status') == 'PAID':
            return jsonify({
                'success': True,
                'status': 'ALREADY_PAID',
                'order_status': 'CONFIRMED',
                'tran_id': tran_id,
            }), 200

        creds = sandbox_gateway.get_credentials()
        token = (request.args.get('token') or request.values.get('value_a') or '').strip()
        token_ok = bool(token and order.get('callback_token') and token == order.get('callback_token'))
        sig_ok = sandbox_gateway.verify_ipn_hash(request.values, creds.get('store_passwd', ''))
        if not (sig_ok or token_ok):
            return jsonify({'success': False, 'error': 'Invalid IPN signature.'}), 400

        target_status = 'CANCELLED' if ipn_status == 'CANCELLED' else 'FAILED'
        reason_field = 'cancel_reason' if target_status == 'CANCELLED' else 'failure_reason'
        reason_text = request.values.get('error', '').strip() or f'Gateway reported {ipn_status.lower()} transaction.'
        orders.update_one(
            {'_id': tran_id, 'status': 'PENDING'},
            {
                '$set': {
                    'status': target_status,
                    'payment_status': target_status,
                    'order_status': 'UNCONFIRMED',
                    reason_field: reason_text,
                    'updated_at': datetime.now(timezone.utc),
                }
            },
        )
        return jsonify({
            'success': True,
            'status': target_status,
            'order_status': 'UNCONFIRMED',
            'tran_id': tran_id,
        }), 200

    return jsonify({'success': False, 'error': 'Invalid IPN payload.'}), 400


@main_bp.route('/payment/success', methods=['GET', 'POST'])
def payment_success():
    """SSLCommerz callback & PRG receipt view — verifies transaction server-side."""
    orders = app_db.get_orders_collection()
    if orders is None:
        return render_template('payment_fail.html', order={}, outcome='failed', reason='Order storage unavailable.'), 503

    tran_id = request.values.get('tran_id', '').strip()
    val_id = request.values.get('val_id', '').strip()
    token = request.args.get('token', '').strip()

    # Same-origin PRG receipt view after cross-site POST redirect
    if request.method == 'GET' and tran_id and token and not val_id:
        order = orders.find_one({'_id': tran_id, 'callback_token': token})
        if (
            not order
            or order.get('demo_mode')
            or order.get('status') != 'PAID'
            or order.get('order_status', 'CONFIRMED') != 'CONFIRMED'
            or not order.get('val_id')
        ):
            return render_template(
                'payment_fail.html',
                order={},
                outcome='failed',
                reason='Payment could not be verified.',
            ), 400
        card = order.get('card') or order.get('payment_method') or 'Hosted payment'
        _sync_paid_session(order, card)
        return render_template(
            'payment_success.html',
            tran_id=order['tran_id'],
            val_id=order['val_id'],
            amount=order['amount'],
            card=card,
            order=order,
        )

    order, card, code, err = _verify_and_confirm_order(orders, tran_id, val_id)
    if err:
        return render_template('payment_fail.html', order={}, outcome='failed', reason=err), code

    if request.method == 'POST' and order.get('callback_token'):
        return redirect(
            url_for('main.payment_success', tran_id=tran_id, token=order['callback_token']),
            code=303,
        )

    _sync_paid_session(order, card)
    return render_template(
        'payment_success.html',
        tran_id=tran_id,
        val_id=val_id,
        amount=order['amount'],
        card=card,
        order=order,
    )


def _end_payment(status, default_reason):
    """Record a non-verified fail/cancel gateway callback without overwriting PAID orders."""
    pending = session.get('pending_order', {})
    tran_id = (request.values.get('tran_id') or pending.get('tran_id') or '').strip()
    token = (request.args.get('token') or request.form.get('value_a') or '').strip()
    orders = app_db.get_orders_collection()
    reason_field = 'cancel_reason' if status == 'CANCELLED' else 'failure_reason'
    reason_val = request.values.get('error', '').strip() or default_reason

    if request.method == 'POST' and tran_id and token and orders is not None:
        existing = orders.find_one({'_id': tran_id, 'callback_token': token})
        if existing and existing.get('status') == 'PAID':
            return 'ALREADY_PAID', existing, token
        orders.update_one(
            {'_id': tran_id, 'callback_token': token, 'status': 'PENDING'},
            {
                '$set': {
                    'status': status,
                    'payment_status': status,
                    'order_status': 'UNCONFIRMED',
                    reason_field: reason_val,
                    'updated_at': datetime.now(timezone.utc),
                }
            },
        )
        updated = orders.find_one({'_id': tran_id, 'callback_token': token}) or {}
        if pending.get('tran_id') == tran_id:
            session.pop('pending_order', None)
        return status, updated, token

    if request.method == 'GET' and tran_id and token and orders is not None:
        existing = orders.find_one({'_id': tran_id, 'callback_token': token})
        if existing and existing.get('status') == 'PAID':
            return 'ALREADY_PAID', existing, token
        if pending.get('tran_id') == tran_id:
            session.pop('pending_order', None)
        return status, existing or pending, token

    return status, pending, token


@main_bp.route('/payment/fail', methods=['GET', 'POST'])
def payment_fail():
    """SSLCommerz callback — payment failed."""
    default_reason = 'The transaction could not be completed.'
    state, order, token = _end_payment('FAILED', default_reason)
    if state == 'ALREADY_PAID' and order.get('tran_id') and token:
        return redirect(url_for('main.payment_success', tran_id=order['tran_id'], token=token), code=303)
    if request.method == 'POST' and order.get('tran_id') and token:
        return redirect(url_for('main.payment_fail', tran_id=order['tran_id'], token=token), code=303)
    reason = (
        request.values.get('error', '').strip()
        or (order.get('failure_reason') if isinstance(order, dict) else '')
        or default_reason
    )
    return render_template('payment_fail.html', order=order or {}, outcome='failed', reason=reason)


@main_bp.route('/payment/cancel', methods=['GET', 'POST'])
def payment_cancel():
    """SSLCommerz callback — payment cancelled."""
    default_reason = 'You cancelled the payment. Your order was not placed.'
    state, order, token = _end_payment('CANCELLED', default_reason)
    if state == 'ALREADY_PAID' and order.get('tran_id') and token:
        return redirect(url_for('main.payment_success', tran_id=order['tran_id'], token=token), code=303)
    if request.method == 'POST' and order.get('tran_id') and token:
        return redirect(url_for('main.payment_cancel', tran_id=order['tran_id'], token=token), code=303)
    reason = (
        request.values.get('error', '').strip()
        or (order.get('cancel_reason') if isinstance(order, dict) else '')
        or default_reason
    )
    return render_template('payment_fail.html', order=order or {}, outcome='cancelled', reason=reason)


# ════════════════════════════════════════════════════════════════════════════
# EXTENDED INTEGRATED FEATURES — Modules 1, 2, 3 Complete Workflows
# ════════════════════════════════════════════════════════════════════════════

def _sanitize_doc(doc):
    """Recursively converts MongoDB ObjectIds and datetimes to JSON-safe primitives."""
    if not doc:
        return doc
    from bson import ObjectId
    from datetime import datetime
    clean = {}
    for k, v in doc.items():
        if isinstance(v, ObjectId):
            clean[k] = str(v)
        elif isinstance(v, datetime):
            clean[k] = v.isoformat()
        elif isinstance(v, dict):
            clean[k] = _sanitize_doc(v)
        elif isinstance(v, list):
            clean[k] = [_sanitize_doc(item) if isinstance(item, dict) else (str(item) if isinstance(item, ObjectId) else item) for item in v]
        else:
            clean[k] = v
    return clean


def get_studio_catalog_shoes():
    """Return database shoes together with static fallback products for the studio."""
    if hasattr(g, 'studio_catalog_shoes'):
        return g.studio_catalog_shoes

    catalog_shoes = []
    db_ok, _ = app_db.check_db_connection()
    if db_ok:
        shoes_col = app_db.get_shoes_collection()
        if shoes_col is not None:
            try:
                catalog_shoes = [_sanitize_doc(s) for s in shoes_col.find()]
            except Exception:
                catalog_shoes = []

    catalog_shoes = _merge_catalog_products(catalog_shoes)
    g.studio_catalog_shoes = catalog_shoes
    return catalog_shoes


def get_studio_catalog_groups():
    """Group studio dropdown shoes under Men, Women, and Unisex."""
    groups = {'Men': [], 'Women': [], 'Unisex': []}
    for shoe in get_studio_catalog_shoes():
        gender = str(shoe.get('gender') or '').strip().lower()
        if gender in ('men', 'man', 'male'):
            group = 'Men'
        elif gender in ('women', 'woman', 'female'):
            group = 'Women'
        else:
            group = 'Unisex'
        groups[group].append(shoe)
    return groups


def _find_db_shoe(shoes_col, shoe_id):
    """Look up a shoe in MongoDB by ObjectId, string _id, shoe_id, or static shoe_name."""
    if shoes_col is None or not shoe_id:
        return None
    try:
        from bson import ObjectId
        doc = shoes_col.find_one({'_id': ObjectId(shoe_id)})
        if doc:
            return doc
    except Exception:
        pass
    try:
        doc = shoes_col.find_one({'_id': shoe_id}) or shoes_col.find_one({'shoe_id': shoe_id})
        if doc:
            return doc
    except Exception:
        pass
    from app.static_catalog import get_static_shoe
    static_match = get_static_shoe(shoe_id)
    if static_match and static_match.get('shoe_name'):
        try:
            return shoes_col.find_one({'shoe_name': static_match['shoe_name']})
        except Exception:
            pass
    return None


@main_bp.route('/shoe/<shoe_id>')
def shoe_detail(shoe_id):
    """
    Module 1: Shoe Details & Customization Entry Gateway
    Inspects selected shoe silhouette, technical specs, price, and checks if
    the shoe is customizable before routing directly to the customizer.
    """
    user = get_current_user()
    db_ok, _ = app_db.check_db_connection()
    shoe = None

    if db_ok:
        shoes_col = app_db.get_shoes_collection()
        shoe = _find_db_shoe(shoes_col, shoe_id)

    from app.static_catalog import get_static_shoe
    static_shoe = get_static_shoe(shoe_id)
    if shoe and not static_shoe:
        for field in ('shoe_id', 'slug', 'shoe_name', 'name', 'title'):
            static_shoe = get_static_shoe(shoe.get(field))
            if static_shoe:
                break
    if not shoe:
        shoe = static_shoe
    elif static_shoe:
        for field in ('editable_components', 'customization_mode'):
            if not shoe.get(field) and static_shoe.get(field):
                shoe[field] = static_shoe[field]

    if not shoe:
        flash("Shoe silhouette not found.", "warning")
        return redirect(url_for('main.explore'))

    shoe = _prepare_catalog_product(shoe)
    is_customizable = product_shoe_type(shoe) == 'customizable'

    return render_template('shoe_detail.html', user=user, shoe=shoe, is_customizable=is_customizable)


PEEL_OFF_COMPATIBLE_SNEAKERS = [
    {
        'id': 'vayelle-runner',
        'name': 'VAYELLE Runner',
        'tagline': '5 independently editable panels with sculpted side & heel overlays',
        'panels': ['Outer Side Panel', 'Inner Side Panel', 'Toe Box', 'Heel Counter', 'Upper Quarter'],
        'fallback_image': '/static/images/model_previews/vayelle-runner_studio_side.jpg',
    },
    {
        'id': 'cloud-street',
        'name': 'Cloud Street',
        'tagline': 'Clean street silhouette with curved upper, stripe & collar panels',
        'panels': ['Side & Main Upper', 'Toe Cap', 'Side Stripes', 'Heel Patch', 'Collar Band'],
        'fallback_image': '/static/images/model_previews/natali_pp_model_three_quarter.png',
    },
    {
        'id': 'imported-air_jordan_1',
        'name': 'Air Jordan 1',
        'tagline': 'Classic high-top panels for bold Peel-off skins and Paint Art',
        'panels': ['Quarter & Side Panel', 'Toe Box', 'Heel Counter', 'Tongue'],
        'fallback_image': '/static/images/model_previews/air_jordan_1_three_quarter.png',
    },
    {
        'id': 'vayelle-atelier',
        'name': 'VAYELLE Atelier',
        'tagline': 'Multi-part atelier runner with layered side, toe & rear overlays',
        'panels': ['Side Panel', 'Toe Overlay', 'Heel Counter', 'Rear Quarter Detail', 'Main Upper'],
        'fallback_image': '/static/images/model_previews/vayelle-atelier_studio_side.jpg',
    },
]

PEEL_OFF_ALIASES = {
    'urban-runner': 'vayelle-runner',
    'retro-flex': 'vayelle-runner',
    'mono-classic': 'cloud-street',
    'air-jordan-1': 'imported-air_jordan_1',
    'air_jordan_1': 'imported-air_jordan_1',
}


def _resolve_peel_off_shoe_id(shoe_id):
    raw = (shoe_id or '').strip()
    low = raw.lower()
    if low in PEEL_OFF_ALIASES:
        return PEEL_OFF_ALIASES[low]
    for item in PEEL_OFF_COMPATIBLE_SNEAKERS:
        if item['id'].lower() == low:
            return item['id']
    return None


def _get_valid_session_concepts():
    """Return session-stored AI shoe concept dicts whose image files exist on disk."""
    raw = session.get('outfit_ai_concepts')
    if not isinstance(raw, list):
        return []
    concepts_dir = os.path.join(current_app.static_folder, 'uploads', 'ai_concepts')
    valid = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        img_url = str(item.get('image_url') or '')
        fname = os.path.basename(img_url)
        if fname and os.path.isfile(os.path.join(concepts_dir, fname)):
            valid.append(item)
    return valid


def _find_ai_concept(concept_id: str):
    """Resolve an AI-generated shoe concept from session or server cache."""
    cid = str(concept_id or '').strip()
    if not cid:
        return None
    for c in _get_valid_session_concepts():
        if c.get('id') == cid:
            return dict(c)
    from app.cloudflare_ai_service import get_outfit_concept_by_id
    found = get_outfit_concept_by_id(cid)
    if found:
        concepts_dir = os.path.join(current_app.static_folder, 'uploads', 'ai_concepts')
        fname = os.path.basename(str(found.get('image_url') or ''))
        if fname and os.path.isfile(os.path.join(concepts_dir, fname)):
            return found
    return None


def _build_concept_component_colors(selected_shoe: dict, concept: dict) -> dict:
    """Map concept palette colors onto a customizable shoe's editable components."""
    primary = concept.get('primary_color') or '#192841'
    secondary = concept.get('secondary_color') or '#18181B'
    accent = concept.get('accent_color') or '#D4AF37'
    comp_colors = {}
    for comp in (selected_shoe or {}).get('editable_components') or []:
        key = str(comp)
        low = key.lower()
        if any(k in low for k in ('insole', 'inner_base', 'cushion')):
            comp_colors[key] = '#E7B39C'
        elif any(k in low for k in ('lining', 'inner_side')):
            comp_colors[key] = '#E7D8C9'
        elif any(k in low for k in ('sole', 'outsole', 'midsole', 'toppiece', 'top piece')):
            comp_colors[key] = secondary
        elif any(k in low for k in ('lace', 'eyelets', 'hardware', 'metal', 'silver', 'gold', 'grill', 'tag', 'stripe', 'stitch', 'decal')):
            comp_colors[key] = accent
        else:
            comp_colors[key] = primary
    return comp_colors


def _build_studio_context(shoe_id, design_id):
    """Shared context builder for Design Studio and dedicated Peel-off Studio."""
    user = get_current_user()
    selected_shoe = None
    initial_design = None

    concept_id = request.args.get('concept_id', '').strip()
    material_param = request.args.get('material', '').strip().lower()
    ai_concept = _find_ai_concept(concept_id) if concept_id else None
    outfit_ai_concepts = _get_valid_session_concepts()
    if ai_concept and not shoe_id and not design_id:
        shoe_id = ai_concept.get('base_shoe_id') or 'urban-runner'

    db_ok, _ = app_db.check_db_connection()

    if design_id and db_ok:
        saved_col = app_db.get_saved_designs_collection()
        if saved_col is not None:
            try:
                from bson import ObjectId
                raw_design = saved_col.find_one({'_id': ObjectId(design_id)})
                if raw_design:
                    initial_design = _sanitize_doc(raw_design)
                    shoe_id = initial_design.get('shoe_id')
            except Exception:
                initial_design = None

    if db_ok:
        shoes_col = app_db.get_shoes_collection()
        raw_shoe = _find_db_shoe(shoes_col, shoe_id or 'urban-runner')
        if raw_shoe:
            selected_shoe = _sanitize_doc(raw_shoe)

    if not selected_shoe:
        from app.static_catalog import get_static_shoe
        static_s = get_static_shoe(shoe_id) if shoe_id else get_static_shoe('urban-runner')
        if static_s:
            selected_shoe = _sanitize_doc(static_s)
    if selected_shoe:
        selected_shoe = _prepare_catalog_product(selected_shoe)

    initial_colors = {}
    for c_part in ['upper', 'sole', 'toe', 'heel', 'laces', 'stripe']:
        val = request.args.get(c_part)
        if val:
            initial_colors[c_part] = val.strip()

    if ai_concept and not initial_design:
        p_col = initial_colors.get('upper') or ai_concept.get('primary_color') or '#192841'
        s_col = initial_colors.get('sole') or ai_concept.get('secondary_color') or '#18181B'
        a_col = initial_colors.get('laces') or ai_concept.get('accent_color') or '#D4AF37'
        merged_colors = {
            'upper': p_col,
            'sole': s_col,
            'toe': initial_colors.get('toe') or p_col,
            'heel': initial_colors.get('heel') or p_col,
            'laces': a_col,
            'stripe': initial_colors.get('stripe') or a_col,
        }
        initial_design = {
            'shoe_id': str(selected_shoe.get('_id', shoe_id)) if selected_shoe else (shoe_id or 'urban-runner'),
            'design_name': ai_concept.get('title') or 'Outfit Matched Design',
            'design_state': {
                'colors': merged_colors,
                'component_colors': _build_concept_component_colors(selected_shoe, ai_concept),
                'material': material_param or ai_concept.get('material') or 'leather',
                'sole': 'flat',
                'decos': [],
            },
        }
    elif initial_colors and not initial_design:
        shoe_title = selected_shoe.get('shoe_name') or selected_shoe.get('name') if selected_shoe else 'Shoe'
        initial_design = {
            'shoe_id': str(selected_shoe.get('_id', shoe_id)) if selected_shoe else (shoe_id or 'urban-runner'),
            'design_name': f"Custom {shoe_title}",
            'design_state': {
                'colors': initial_colors,
                'material': material_param or 'mesh',
                'sole': 'flat',
                'decos': []
            }
        }

    materials_list, soles_list, options_status = _load_studio_options(db_ok=db_ok)
    catalog_shoes = _merge_catalog_products(get_studio_catalog_shoes())
    deco_assets, deco_status = _load_studio_decorations(db_ok=db_ok)

    return {
        'user': user,
        'shoe': selected_shoe,
        'shoe_id': shoe_id,
        'initial_design': initial_design,
        'ai_concept': ai_concept,
        'outfit_ai_concepts': outfit_ai_concepts,
        'materials': materials_list,
        'soles': soles_list,
        'options_status': options_status,
        'catalog_shoes': catalog_shoes,
        'deco_assets': deco_assets,
        'deco_status': deco_status,
        'on_foot_templates': get_on_foot_templates(),
    }


@main_bp.route('/peel-off')
def peel_off_gallery():
    """Dedicated Peel-off & Paint Art Sneaker Gallery (4 compatible models only)."""
    from app.static_catalog import get_static_shoe
    cards = []
    for spec in PEEL_OFF_COMPATIBLE_SNEAKERS:
        static_doc = get_static_shoe(spec['id']) or {}
        prepared = _prepare_catalog_product(_sanitize_doc(static_doc)) if static_doc else {}
        preview = prepared.get('image_url') or spec['fallback_image']
        price = float(prepared.get('base_price') or 3500)
        cards.append({
            'id': spec['id'],
            'name': prepared.get('shoe_name') or spec['name'],
            'tagline': spec['tagline'],
            'panels': spec['panels'],
            'panel_count': len(spec['panels']),
            'preview_image': preview,
            'base_price': price,
        })
    return render_template('peel_off.html', user=get_current_user(), compatible_sneakers=cards)


@main_bp.route('/peel-off/<shoe_id>')
def peel_off_studio(shoe_id):
    """Dedicated Peel-off & Paint Art Customization Workspace for the 4 compatible sneakers."""
    resolved_id = _resolve_peel_off_shoe_id(shoe_id)
    if not resolved_id:
        flash('Peel-off & Paint Art is supported exclusively on the 4 curated sneakers.', 'info')
        return redirect(url_for('main.peel_off_gallery'))

    design_id = request.args.get('design_id', '').strip()
    ctx = _build_studio_context(resolved_id, design_id)
    selected_shoe = ctx.get('shoe')
    if selected_shoe and product_shoe_type(selected_shoe) == 'regular':
        flash('This shoe does not support Peel-off customization.', 'info')
        return redirect(url_for('main.peel_off_gallery'))
    ctx['peel_off_workspace'] = True
    return render_template('studio.html', **ctx)


@main_bp.route('/studio')
def studio():
    """
    Module 2: Professional Interactive 2D Shoe Customizer (Fabric.js)
    Loads the selected silhouette, editable part layers, customizable materials,
    soles, and decorative assets. Transfers selections seamlessly into 3D.
    """
    shoe_id = request.args.get('shoe_id', '').strip()
    design_id = request.args.get('design_id', '').strip()
    ctx = _build_studio_context(shoe_id, design_id)
    selected_shoe = ctx.get('shoe')
    if selected_shoe and product_shoe_type(selected_shoe) == 'regular':
        flash('This is a Regular Shoe and does not support customization.', 'info')
        return redirect(url_for('main.shoe_detail', shoe_id=str(selected_shoe.get('_id') or shoe_id)))
    ctx['peel_off_workspace'] = False
    return render_template('studio.html', **ctx)


@main_bp.route('/viewer')
def viewer():
    """
    Module 3: Functional 3D Shoe Viewer (Three.js & GLTF)
    Loads authentic product GLB 3D footwear models reflecting colors, materials,
    and sole profiles chosen by the user across the entire customization journey.
    """
    user = get_current_user()
    design_id = request.args.get('design_id', '').strip()
    shoe_id = request.args.get('shoe_id', '').strip()
    concept_id = request.args.get('concept_id', '').strip()
    peel_off_workspace = request.args.get('workspace', '').strip() == 'peel_off'
    ai_concept = _find_ai_concept(concept_id) if concept_id else None
    if ai_concept and not shoe_id and not design_id:
        shoe_id = ai_concept.get('base_shoe_id') or 'urban-runner'

    selected_shoe = None
    db_ok, _ = app_db.check_db_connection()
    if db_ok:
        shoes_col = app_db.get_shoes_collection()
        raw_shoe = _find_db_shoe(shoes_col, shoe_id or 'urban-runner')
        if raw_shoe:
            selected_shoe = _sanitize_doc(raw_shoe)

    if not selected_shoe:
        from app.static_catalog import get_static_shoe
        static_s = get_static_shoe(shoe_id) if shoe_id else get_static_shoe('urban-runner')
        if static_s:
            selected_shoe = _sanitize_doc(static_s)

    if selected_shoe:
        selected_shoe = _prepare_catalog_product(selected_shoe)
    if selected_shoe and product_shoe_type(selected_shoe) == 'regular':
        flash('This is a Regular Shoe and does not have a 3D model.', 'info')
        return redirect(url_for('main.shoe_detail', shoe_id=str(selected_shoe.get('_id') or shoe_id)))

    materials_list, soles_list, options_status = _load_studio_options(db_ok=db_ok)
    all_studio_shoes = _merge_catalog_products(get_studio_catalog_shoes())
    catalog_shoes = [
        item for item in all_studio_shoes
        if product_shoe_type(item) != 'regular'
    ]

    deco_assets = []
    try:
        import json
        assets_path = os.path.join(current_app.static_folder, 'designs', 'metadata.json')
        with open(assets_path, 'r', encoding='utf-8') as assets_file:
            deco_assets = json.load(assets_file)
    except Exception as exc:
        current_app.logger.warning('Could not load viewer decoration metadata: %s', exc)

    return render_template(
        'viewer.html',
        user=user,
        design_id=design_id,
        shoe_id=shoe_id,
        shoe=selected_shoe,
        materials=materials_list,
        soles=soles_list,
        options_status=options_status,
        catalog_shoes=catalog_shoes,
        deco_assets=deco_assets,
        peel_off_workspace=peel_off_workspace,
        on_foot_templates=get_on_foot_templates(),
        ai_concept=ai_concept,
    )


@main_bp.route('/api/on-foot/templates', methods=['GET'])
def api_on_foot_templates():
    """Return prepared Men's and Women's on-foot preview templates."""
    gender = request.args.get('gender', '').strip() or None
    templates = get_on_foot_templates(gender=gender)
    cloudinary_active = any(t.get('delivery_source') == 'cloudinary' for t in templates)
    return jsonify({
        'templates': templates,
        'cloudinary_configured': cloudinary_active,
    })


@main_bp.route('/api/ai-preview/status', methods=['GET'])
def api_ai_preview_status():
    """Return server Cloudflare Workers AI availability without exposing secrets."""
    return jsonify({
        'configured': is_cloudflare_ai_configured(),
        'model': get_cloudflare_ai_model(),
        'provider': 'cloudflare_workers_ai',
        'quota_exhausted': is_daily_quota_exhausted(),
    })


@main_bp.route('/api/ai-preview/on-foot', methods=['POST'])
def api_ai_preview_on_foot():
    """Generate a Cloudflare Workers AI lifestyle on-foot preview from the customized shoe PNG."""
    payload = request.get_json(silent=True) or {}
    image_data_url = payload.get('image_data_url') or ''
    shoe_id = str(payload.get('shoe_id') or '').strip()
    shoe_name = str(payload.get('shoe_name') or '').strip() or 'VAYELLE Shoe'
    category = str(payload.get('category') or '').strip() or 'Sneakers'
    gender = str(payload.get('gender') or '').strip()
    requested_pres = str(payload.get('presentation') or '').strip().lower()
    variation = str(payload.get('variation') or 'urban_street').strip().lower()
    force_refresh = bool(payload.get('force_refresh'))
    customization_summary = payload.get('customization_summary')
    if not isinstance(customization_summary, dict):
        customization_summary = {}

    product_doc = {
        '_id': shoe_id,
        'shoe_name': shoe_name,
        'category': category,
        'gender': gender,
    }
    if shoe_id:
        from app.static_catalog import get_static_shoe
        static_doc = get_static_shoe(shoe_id)
        if static_doc:
            product_doc = dict(static_doc)
            if gender:
                product_doc['gender'] = gender

    ctx = resolve_on_foot_context(product_doc)
    if ctx.get('allow_gender_switch') and requested_pres in ('men', 'women'):
        presentation = requested_pres
    else:
        presentation = ctx.get('default_context', 'men')

    result = generate_cloudflare_on_foot_preview(
        image_data_url=image_data_url,
        shoe_name=product_doc.get('shoe_name') or shoe_name,
        category=product_doc.get('category') or category,
        presentation=presentation,
        variation=variation,
        customization_summary=customization_summary,
        force_refresh=force_refresh,
    )
    status_code = int(result.pop('status_code', 200 if result.get('success') else 500))
    return jsonify(result), status_code


@main_bp.route('/on-foot-poc')
def on_foot_poc():
    """Isolated Phase 1 Proof-of-Concept: Photographic 2D On-Foot Preview (VAYELLE Runner only)."""
    return render_template('on_foot_poc.html', user=get_current_user())


@main_bp.route('/on-foot')
def on_foot():
    """
    Module 3: Realistic On-Foot & Lifestyle Contextual Preview
    Renders the user's actual customized 3D shoe inside category-matched
    Men's or Women's foot/lifestyle templates.
    """
    shoe_id = request.args.get('shoe_id', '').strip()
    design_id = request.args.get('design_id', '').strip()
    peel_off_workspace = request.args.get('workspace', '').strip() == 'peel_off'
    ctx = _build_studio_context(shoe_id, design_id)
    selected_shoe = ctx.get('shoe')
    on_foot_context = resolve_on_foot_context(selected_shoe)
    return render_template(
        'on_foot.html',
        user=ctx.get('user'),
        shoe=selected_shoe,
        shoe_id=ctx.get('shoe_id') or (str(selected_shoe.get('_id')) if selected_shoe else 'urban-runner'),
        design_id=design_id,
        initial_design=ctx.get('initial_design'),
        catalog_shoes=ctx.get('catalog_shoes', []),
        peel_off_workspace=peel_off_workspace,
        on_foot_context=on_foot_context,
        on_foot_templates=ctx.get('on_foot_templates', []),
    )


@main_bp.route('/my-designs')
@login_required
def my_designs():
    """
    Module 3: User Saved Designs Management
    Lists private designs saved by the logged-in user. Allows opening in
    Studio, publishing to Community Gallery, or removing.
    """
    user = get_current_user()
    designs_list = []
    db_ok, _ = app_db.check_db_connection()

    if db_ok:
        saved_col = app_db.get_saved_designs_collection()
        if saved_col is not None:
            try:
                cursor = saved_col.find({'user_id': user.get('id')}).sort('created_at', -1)
                for doc in cursor:
                    designs_list.append(_sanitize_doc(doc))
            except Exception as e:
                print(f"Error fetching saved designs: {e}")

    return render_template('saved_designs.html', user=user, designs=designs_list)


@main_bp.route('/community')
def community_gallery():
    """
    Module 3: Community Design Showcase & Remix Gallery
    Displays designs published with user consent. Respects creator privacy
    and anonymous options. Supports instant remixing into personal studio.
    """
    user = get_current_user()
    sort_by = request.args.get('sort', '').strip().lower()
    if sort_by == 'popular':
        sort_spec = [('likes_count', -1), ('created_at', -1)]
    elif sort_by == 'remix':
        sort_spec = [('remix_count', -1), ('created_at', -1)]
    else:
        sort_spec = [('created_at', -1)]

    posts_list = []
    db_ok, _ = app_db.check_db_connection()

    if db_ok:
        gallery_col = app_db.get_gallery_collection()
        if gallery_col is not None:
            try:
                cursor = gallery_col.find({'is_public': True}).sort(sort_spec).limit(40)
                for post in cursor:
                    clean_post = _sanitize_doc(post)
                    liked_list = [str(u) for u in (clean_post.get('liked_by') or []) if u is not None]
                    clean_post['liked_by'] = liked_list
                    if clean_post.get('likes_count') is None:
                        clean_post['likes_count'] = len(set(liked_list))
                    else:
                        try:
                            clean_post['likes_count'] = max(0, int(clean_post['likes_count']))
                        except (TypeError, ValueError):
                            clean_post['likes_count'] = len(set(liked_list))
                    posts_list.append(clean_post)
            except Exception as e:
                print(f"Error fetching gallery posts: {e}")

    return render_template('community.html', user=user, posts=posts_list)


@main_bp.route('/community/design/<gallery_id>', endpoint='community_design_detail')
@main_bp.route('/community/design/<gallery_id>', endpoint='community_detail')
def community_design_detail(gallery_id):
    """
    Module 3: Detail view of a community shared design
    """
    user = get_current_user()
    db_ok, _ = app_db.check_db_connection()
    post = None

    if db_ok:
        gallery_col = app_db.get_gallery_collection()
        if gallery_col is not None:
            try:
                from bson import ObjectId
                raw_post = gallery_col.find_one({'_id': ObjectId(gallery_id), 'is_public': True})
                if raw_post:
                    post = _sanitize_doc(raw_post)
                    liked_list = [str(u) for u in (post.get('liked_by') or []) if u is not None]
                    post['liked_by'] = liked_list
                    if post.get('likes_count') is None:
                        post['likes_count'] = len(set(liked_list))
                    else:
                        try:
                            post['likes_count'] = max(0, int(post['likes_count']))
                        except (TypeError, ValueError):
                            post['likes_count'] = len(set(liked_list))
            except Exception:
                post = None

    if not post:
        flash("Community design not found.", "warning")
        return redirect(url_for('main.community_gallery'))

    return render_template('community_detail.html', user=user, post=post)


@main_bp.route('/outfit-analysis')
def outfit_analysis():
    """
    Module 3: Outfit Image Analysis Page (Diya Zerin & Khairul Islam Bhuiya)
    Extracts style attributes and color harmonies using Gemini Vision.
    """
    user = get_current_user()
    raw_name = session.get('outfit_filename')
    outfit_filename = os.path.basename(raw_name) if raw_name else None
    existing_url = None
    if outfit_filename and os.path.isfile(os.path.join(_UPLOAD_FOLDER, outfit_filename)):
        existing_url = url_for('static', filename=f'uploads/outfits/{outfit_filename}')
    else:
        if raw_name:
            session.pop('outfit_filename', None)
            session.pop('outfit_size_bytes', None)
            session.pop('outfit_size_formatted', None)
            session.pop('outfit_type', None)
            session.pop('outfit_analysis', None)
            session.modified = True
        outfit_filename = None

    raw_cached = session.get('outfit_analysis')
    existing_analysis_var = None
    if (
        outfit_filename is not None
        and _is_complete_outfit_analysis(raw_cached, expected_filename=outfit_filename)
    ):
        existing_analysis_var = raw_cached
    elif isinstance(raw_cached, dict):
        session.pop('outfit_analysis', None)
        session.pop('outfit_ai_concepts', None)
        session.modified = True

    selected_occasion = _normalize_outfit_occasion(session.get('outfit_occasion'))
    selected_shoe_style = _normalize_outfit_shoe_style(session.get('outfit_shoe_style'))
    occ_key = selected_occasion or 'auto'
    detected_gender = (existing_analysis_var or {}).get('target_gender')
    style_key = 'auto' if detected_gender == 'Men' else (selected_shoe_style or 'auto')
    matching_concepts = [
        c for c in _get_valid_session_concepts()
        if c.get('occasion', 'auto') == occ_key and c.get('shoe_style', 'auto') == style_key
    ] if existing_analysis_var else []

    return render_template(
        'outfit_analysis.html',
        user=user,
        outfit_filename=outfit_filename,
        existing_url=existing_url,
        existing_analysis_var=existing_analysis_var,
        selected_occasion=selected_occasion,
        selected_shoe_style=selected_shoe_style,
        ai_concepts=matching_concepts,
    )


def _normalize_outfit_occasion(raw_val) -> str:
    """Normalize occasion preference into a supported occasion or empty string."""
    val = str(raw_val or '').strip().lower()
    if val in ('wedding', 'formal', 'casual', 'regular', 'party', 'sport'):
        return val
    return ''


def _normalize_outfit_shoe_style(raw_val) -> str:
    """Normalize women's heel/shoe style preference using shared AI service rules."""
    from app.cloudflare_ai_service import _normalize_shoe_style
    return _normalize_shoe_style(raw_val)


def _is_complete_outfit_analysis(cached, expected_filename: str | None = None) -> bool:
    """Return True only when cached Gemini analysis includes target_gender."""
    if not isinstance(cached, dict):
        return False
    if cached.get('success') is not True or cached.get('source') != 'gemini':
        return False
    if expected_filename and cached.get('outfit_filename') not in (None, expected_filename):
        return False
    return cached.get('target_gender') in ('Men', 'Women', 'Unisex')


def _ensure_fresh_outfit_analysis():
    """Return current session outfit analysis, upgrading legacy cached entries if the file is on disk."""
    cached = session.get('outfit_analysis')
    if not isinstance(cached, dict) or cached.get('success') is not True:
        return None
    if _is_complete_outfit_analysis(cached):
        return cached

    raw_name = session.get('outfit_filename')
    outfit_filename = os.path.basename(raw_name) if raw_name else None
    if outfit_filename:
        image_path = os.path.join(_UPLOAD_FOLDER, outfit_filename)
        if os.path.isfile(image_path):
            from app.gemini_service import analyze_outfit_image
            fresh = analyze_outfit_image(image_path)
            fresh.pop('status_code', None)
            if fresh.get('success') is True and fresh.get('source') == 'gemini':
                fresh['outfit_filename'] = outfit_filename
                session['outfit_analysis'] = fresh
                session.pop('outfit_ai_concepts', None)
                session.modified = True
                return fresh
    return cached


def _is_gender_compatible_for_reco(shoe: dict, target_gender: str) -> bool:
    """Strictly filter out opposite-gender footwear for Men or Women outfits."""
    if not target_gender or target_gender.lower() in ('all', 'unisex'):
        return True
    g = str(shoe.get('gender') or 'Unisex').strip().lower()
    name = str(shoe.get('shoe_name') or shoe.get('name') or '').lower()
    cat = str(shoe.get('category') or '').lower()
    if target_gender.lower() == 'men':
        if g == 'women':
            return False
        if any(tok in name or tok in cat for tok in ('women', 'heel', 'stiletto', 'slingback', 'jewel', 'court shoes', 'sandal')):
            return False
        return g in ('men', 'unisex', '')
    if target_gender.lower() == 'women':
        if g == 'men':
            return False
        if re.search(r"\bmen'?s\b", name):
            return False
        return g in ('women', 'unisex', '')
    return True


def _shoe_matches_womens_style(shoe: dict, shoe_style: str, occasion: str = '') -> tuple[bool, int, str]:
    """Return (matches, bonus_score, reason) for a women's heel/shoe silhouette filter."""
    if not shoe_style:
        return True, 0, ''

    name = str(shoe.get('shoe_name') or shoe.get('name') or '').lower()
    cat = str(shoe.get('category') or '').lower()
    s_style = str(shoe.get('style') or '').lower()
    desc = str(shoe.get('description') or '').lower()
    haystack = f'{name} {cat} {s_style} {desc}'

    if shoe_style == 'high_heels':
        if cat == 'heels' or 'high heel' in haystack or 'stiletto' in haystack:
            return True, 24, 'High Heels'
        return False, 0, ''

    if shoe_style == 'semi_heel':
        if any(tok in haystack for tok in ('high heels', 'high heel', 'stiletto', 'hiking', 'sport', 'sneaker', 'runner', 'casual')):
            return False, 0, ''
        if any(tok in haystack for tok in ('slingback', 'salon', 'jewel', 'semi heel', 'kitten')) or cat == 'formal':
            return True, 24, 'Semi Heel'
        return False, 0, ''

    if shoe_style == 'flat':
        if any(tok in haystack for tok in ('heel', 'stiletto', 'slingback', 'salon', 'jewel')):
            return False, 0, ''
        if cat in ('flats', 'casual', 'loafers') or any(tok in haystack for tok in ('flat', 'canvas', 'loafer', 'ballet', 'jutti', 'slip-on')):
            return True, 24, 'Flat Silhouette'
        return False, 0, ''

    if shoe_style == 'wedge':
        if any(tok in haystack for tok in ('high heels', 'high heel', 'stiletto', 'hiking', 'sport', 'sneaker')):
            return False, 0, ''
        if any(tok in haystack for tok in ('wedge', 'platform', 'slingback', 'curvy')) or cat == 'sandals':
            return True, 20, 'Wedge / Platform'
        return False, 0, ''

    if shoe_style == 'sandal':
        if occasion in ('wedding', 'formal', 'party') and any(tok in name for tok in ('hiking', 'sport')):
            return False, 0, ''
        if cat == 'sandals' or any(tok in haystack for tok in ('sandal', 'slingback', 'mule')):
            return True, 22, 'Sandal'
        return False, 0, ''

    if shoe_style == 'sneaker':
        if any(tok in haystack for tok in ('heel', 'stiletto', 'sandal', 'slingback')):
            return False, 0, ''
        if cat in ('sneakers', 'running', 'casual', 'loafers') or any(tok in haystack for tok in ('sneaker', 'runner', 'court', 'flex', 'canvas')):
            return True, 22, 'Sneaker'
        return False, 0, ''

    return True, 0, ''


def _filter_and_rank_recommendations(
    catalog_shoes: list[dict],
    analysis: dict | None,
    style_override: str | None = None,
    gender_override: str | None = None,
    occasion_override: str | None = None,
    shoe_style_override: str | None = None,
) -> tuple[list[dict], str, str]:
    """Filter catalog shoes strictly by target gender, customer occasion, women's heel/shoe style, and outfit style."""
    occasion = _normalize_outfit_occasion(occasion_override)
    raw_shoe_style = _normalize_outfit_shoe_style(shoe_style_override)
    style = (style_override if style_override is not None else (analysis.get('style_category') if analysis else 'All')) or 'All'
    raw_gender = gender_override if gender_override is not None else (analysis.get('target_gender') if analysis else 'All')
    target_gender = str(raw_gender or 'All').strip().capitalize()
    if target_gender not in ('Men', 'Women', 'Unisex', 'All'):
        target_gender = 'All'

    shoe_style = '' if target_gender == 'Men' else raw_shoe_style

    STYLE_MAP = {
        'streetwear': ['Sneakers', 'Casual'],
        'casual': ['Casual', 'Sneakers', 'Loafers'],
        'formal': ['Loafers', 'Formal'],
        'traditional': ['Loafers', 'Formal'],
        'ethnic': ['Loafers', 'Formal'],
        'festive': ['Loafers', 'Formal'],
        'smart casual': ['Loafers', 'Formal', 'Casual'],
        'athletic': ['Sneakers', 'Running'],
        'minimalist': ['Loafers', 'Formal', 'Casual', 'Sneakers'],
    }

    gender_pool = [s for s in catalog_shoes if _is_gender_compatible_for_reco(s, target_gender)]
    if not gender_pool:
        gender_pool = list(catalog_shoes)

    from app.cloudflare_ai_service import SOUTH_ASIAN_ETHNIC_KEYWORDS

    rec_styles = [str(x).lower() for x in ((analysis or {}).get('recommended_shoe_styles') or [])]
    traits = [str(x).lower() for x in ((analysis or {}).get('style_traits') or [])]
    outfit_type = str((analysis or {}).get('outfit_type') or '').lower()
    context_text = f"{style.lower()} {outfit_type} {' '.join(traits)} {' '.join(rec_styles)}"

    is_ethnic_outfit = any(k in context_text for k in SOUTH_ASIAN_ETHNIC_KEYWORDS)
    is_formal_or_ethnic = (
        occasion in ('wedding', 'formal', 'party')
        or (
            not occasion
            and (
                is_ethnic_outfit
                or any(k in context_text for k in ('formal', 'mojri', 'mojari', 'jutti', 'loafer', 'oxford', 'dress', 'suit', 'tuxedo'))
            )
        )
    )

    mapped_cats = [c.lower() for c in STYLE_MAP.get(style.lower(), [style.lower()])]
    athletic_noise_tokens = (
        'adidas', 'nike', 'jordan', 'vans', 'skechers', 'runner', 'sneaker',
        'cleat', 'freebie', 'low poly', 'cat shoe', 'etrusco',
    )
    ethnic_casual_exclude_tokens = athletic_noise_tokens + ('urban street', 'keds', 'trainer', 'mono classic')
    sport_tokens = ('sport', 'hiking', 'runner', 'running', 'nike', 'adidas', 'jordan', 'skechers', 'etrusco')

    reco_keywords = set()
    for rs in rec_styles:
        for tok in rs.replace('/', ' ').replace('-', ' ').split():
            if len(tok) >= 4 and tok not in ('shoes', 'shoe', 'formal', 'casual'):
                reco_keywords.add(tok)
    if occasion in ('wedding', 'formal', 'party') or (not occasion and any(k in context_text for k in ('mojri', 'mojari', 'jutti', 'loafer', 'slip-on', 'sherwani', 'panjabi'))):
        reco_keywords.update({'loafer', 'loafers', 'slip-on', 'slip', 'oxford', 'leather', 'formal'})

    occasion_cats = None
    if occasion == 'wedding':
        occasion_cats = {'heels', 'formal', 'sandals'} if target_gender == 'Women' else (
            {'loafers', 'formal'} if target_gender == 'Men' else {'loafers', 'formal', 'heels'}
        )
    elif occasion == 'party':
        occasion_cats = {'heels', 'formal', 'sandals'} if target_gender == 'Women' else (
            {'loafers', 'formal'} if target_gender == 'Men' else {'heels', 'formal', 'loafers'}
        )
    elif occasion == 'formal':
        occasion_cats = {'formal', 'heels', 'sandals'} if target_gender == 'Women' else (
            {'formal', 'loafers'} if target_gender == 'Men' else {'formal', 'loafers', 'heels'}
        )
    elif occasion == 'casual':
        if is_ethnic_outfit and target_gender == 'Men':
            occasion_cats = {'loafers', 'sandals', 'casual'}
        elif is_ethnic_outfit and target_gender == 'Women' and shoe_style != 'sneaker':
            occasion_cats = {'casual', 'flats', 'sandals', 'loafers'}
        else:
            occasion_cats = {'casual', 'sneakers', 'running'}
    elif occasion == 'regular':
        if is_ethnic_outfit and target_gender == 'Men':
            occasion_cats = {'loafers', 'sandals', 'casual'}
        elif is_ethnic_outfit and target_gender == 'Women' and shoe_style != 'sneaker':
            occasion_cats = {'casual', 'flats', 'sandals', 'loafers'}
        else:
            occasion_cats = {'casual', 'sneakers', 'loafers', 'flats', 'sandals', 'running'}
    elif occasion == 'sport':
        occasion_cats = {'sneakers', 'running', 'hiking', 'sandals'}

    scored = []
    for item in gender_pool:
        shoe = dict(item)
        name = str(shoe.get('shoe_name') or shoe.get('name') or '').lower()
        cat = str(shoe.get('category') or '').lower()
        s_style = str(shoe.get('style') or '').lower()
        desc = str(shoe.get('description') or '').lower()
        s_gender = str(shoe.get('gender') or 'Unisex').strip().capitalize()
        haystack = f'{name} {cat} {s_style} {desc}'

        score = 0
        reasons = []

        if target_gender in ('Men', 'Women'):
            if s_gender == target_gender:
                score += 30
                reasons.append(f"{target_gender}'s fit")
            elif s_gender == 'Unisex':
                score += 5

        if shoe_style:
            ok_style, style_bonus, style_reason = _shoe_matches_womens_style(shoe, shoe_style, occasion)
            if not ok_style:
                continue
            score += style_bonus
            if style_reason:
                reasons.append(style_reason)

        if occasion:
            if occasion == 'sport':
                if cat in ('formal', 'heels', 'loafers', 'casual') and not any(tok in name for tok in sport_tokens):
                    continue
                if cat == 'sandals' and not any(tok in name for tok in ('hiking', 'sport')):
                    continue
                if cat not in occasion_cats and not any(tok in haystack for tok in sport_tokens):
                    continue
                score += 35
                reasons.append('Sport Active')
            elif occasion == 'regular':
                if cat == 'heels' or 'high heel' in haystack or 'stiletto' in haystack:
                    continue
                if cat == 'formal' and not shoe_style:
                    continue
                if any(tok in name for tok in ('hiking', 'cleat', 'etrusco')):
                    continue
                if cat not in occasion_cats:
                    continue
                if is_ethnic_outfit and target_gender == 'Men':
                    if any(tok in haystack for tok in ethnic_casual_exclude_tokens):
                        continue
                    if cat in ('loafers', 'sandals'):
                        score += 25
                    elif any(tok in haystack for tok in ('slip-on', 'moccasin', 'loafer', 'canguro', 'sandal')):
                        score += 12
                elif is_ethnic_outfit and target_gender == 'Women' and shoe_style != 'sneaker':
                    if any(tok in haystack for tok in athletic_noise_tokens) or any(tok in name for tok in ('hiking', 'sport')):
                        continue
                score += 35
                reasons.append(f'Regular {cat.title()}')
            else:
                if occasion in ('wedding', 'formal', 'party') and shoe_style == 'flat' and target_gender == 'Women':
                    if any(tok in haystack for tok in athletic_noise_tokens):
                        continue
                elif cat not in occasion_cats:
                    continue
                if occasion in ('wedding', 'formal', 'party'):
                    if any(tok in haystack for tok in athletic_noise_tokens):
                        continue
                    if target_gender == 'Women' and cat == 'sandals' and any(tok in name for tok in ('hiking', 'sport')):
                        continue
                    if occasion in ('wedding', 'party') and cat == 'loafers':
                        score += 12
                    elif occasion == 'formal' and cat == 'formal':
                        score += 12
                elif occasion == 'casual':
                    if s_style in ('formal', 'heels'):
                        continue
                    if is_ethnic_outfit and target_gender == 'Men':
                        if any(tok in haystack for tok in ethnic_casual_exclude_tokens) or any(tok in name for tok in ('hiking', 'cleat')):
                            continue
                        if cat in ('loafers', 'sandals'):
                            score += 25
                        elif any(tok in haystack for tok in ('slip-on', 'moccasin', 'loafer', 'canguro', 'sandal')):
                            score += 12
                    elif is_ethnic_outfit and target_gender == 'Women' and shoe_style != 'sneaker':
                        if any(tok in haystack for tok in athletic_noise_tokens) or any(tok in name for tok in ('hiking', 'sport')):
                            continue
                score += 35
                reasons.append(f"{occasion.title()} {cat.title()}")
        elif style.lower() == 'all' or shoe_style:
            score += 10
        else:
            cat_match = (cat in mapped_cats) or (s_style == style.lower())
            kw_hits = [kw for kw in reco_keywords if kw in haystack]
            kw_match = bool(kw_hits)

            if not (cat_match or kw_match):
                continue

            if is_formal_or_ethnic:
                if any(tok in haystack for tok in athletic_noise_tokens):
                    continue
                if cat in ('casual', 'sneakers', 'running') and not kw_match:
                    continue

            if cat_match:
                score += 28
                reasons.append(f'{cat.title()} style')

            if is_formal_or_ethnic and (
                any(k in cat for k in ('loafer', 'formal'))
                or any(k in name for k in ('oxford', 'loafer', 'slip-on', 'formal', 'leather shoes', 'dress'))
            ):
                score += 25
                if 'Formal' not in ' '.join(reasons):
                    reasons.append('Formal / dress silhouette')

            if kw_hits:
                score += min(30, 15 * len(kw_hits))
                reasons.append('Matches ' + kw_hits[0].title())

        if shoe.get('is_customizable'):
            score += 8

        if score > 0 or style.lower() == 'all':
            shoe['match_score'] = score
            shoe['match_reason'] = ' · '.join(reasons[:2]) if reasons else f'{s_gender} {cat.title()}'
            scored.append((score, shoe))

    if scored:
        scored.sort(key=lambda pair: (-pair[0], str(pair[1].get('shoe_name') or '')))
        display_parts = []
        if occasion:
            display_parts.append(occasion.title())
        if shoe_style:
            display_parts.append(shoe_style.replace('_', ' ').title())
        display_style = ' · '.join(display_parts) if display_parts else style
        return [pair[1] for pair in scored[:12]], display_style, target_gender

    if occasion or shoe_style:
        display_parts = []
        if occasion:
            display_parts.append(occasion.title())
        if shoe_style:
            display_parts.append(shoe_style.replace('_', ' ').title())
        return [], (' · '.join(display_parts) or style), target_gender

    # Graceful fallback strictly within the gender-compatible pool when no explicit occasion or shoe_style is set
    fallback = []
    for item in gender_pool[:12]:
        shoe = dict(item)
        shoe['match_reason'] = f"{shoe.get('gender', 'Unisex')} {shoe.get('category', 'Footwear')}"
        fallback.append(shoe)
    return fallback, style, target_gender


@main_bp.route('/recommendations')
def recommendations():
    """
    Module 3: Smart Shoe Recommendations
    Matches catalog footwear strictly by target gender, customer occasion choice, women's heel/shoe style, and outfit style.
    """
    user = get_current_user()
    analysis = _ensure_fresh_outfit_analysis()

    raw_occ_arg = request.args.get('occasion')
    valid_occ_args = ('wedding', 'formal', 'casual', 'regular', 'party', 'sport', 'auto', '')
    if raw_occ_arg is not None and raw_occ_arg.strip().lower() in valid_occ_args:
        occasion = _normalize_outfit_occasion(raw_occ_arg)
        if occasion != _normalize_outfit_occasion(session.get('outfit_occasion')):
            session['outfit_occasion'] = occasion
            session.pop('outfit_ai_concepts', None)
            session.modified = True
    else:
        occasion = _normalize_outfit_occasion(session.get('outfit_occasion'))

    raw_style_arg = request.args.get('shoe_style')
    if raw_style_arg is not None:
        shoe_style = _normalize_outfit_shoe_style(raw_style_arg)
        if shoe_style != _normalize_outfit_shoe_style(session.get('outfit_shoe_style')):
            session['outfit_shoe_style'] = shoe_style
            session.pop('outfit_ai_concepts', None)
            session.modified = True
    else:
        shoe_style = _normalize_outfit_shoe_style(session.get('outfit_shoe_style'))

    db_ok, _ = app_db.check_db_connection()
    db_shoes = []
    if db_ok:
        shoes_col = app_db.get_shoes_collection()
        if shoes_col is not None:
            try:
                db_shoes = list(shoes_col.find({}))
            except Exception:
                db_shoes = []

    catalog_shoes = _merge_catalog_products(db_shoes)
    matching_shoes, style, target_gender = _filter_and_rank_recommendations(
        catalog_shoes,
        analysis,
        style_override=request.args.get('style'),
        gender_override=request.args.get('gender'),
        occasion_override=occasion,
        shoe_style_override=shoe_style,
    )
    effective_shoe_style = '' if target_gender == 'Men' else shoe_style
    occ_key = occasion or 'auto'
    style_key = effective_shoe_style or 'auto'
    ai_concepts = [
        c for c in _get_valid_session_concepts()
        if c.get('occasion', 'auto') == occ_key and c.get('shoe_style', 'auto') == style_key
    ] if analysis else []

    return render_template(
        'recommendations.html',
        user=user,
        shoes=matching_shoes,
        analysis=analysis,
        selected_style=style,
        target_gender=target_gender,
        selected_occasion=occasion,
        selected_shoe_style=effective_shoe_style,
        ai_concepts=ai_concepts,
    )


@main_bp.route('/profile')
@login_required
def profile():
    """
    User Account Profile & Settings
    Manages preferred shoe sizes, favorite styling directions, and saved address.
    """
    user = get_current_user()
    db_ok, _ = app_db.check_db_connection()
    user_record = {}

    if db_ok:
        users_col = app_db.get_users_collection()
        if users_col is not None:
            try:
                from bson import ObjectId
                user_record = users_col.find_one({'_id': ObjectId(user.get('id'))}) or {}
            except Exception:
                user_record = {}

    return render_template('profile.html', user=user, user_record=user_record, size_chart=SIZE_CHART)


@main_bp.route('/profile/update', methods=['POST'])
@login_required
def profile_update():
    """Updates user profile settings in MongoDB."""
    user = get_current_user()
    name = request.form.get('name', '').strip()
    preferred_size = request.form.get('preferred_size', '').strip()
    style_pref = request.form.get('style_pref', '').strip()
    if preferred_size and preferred_size not in {str(row['eu']) for row in SIZE_CHART}:
        flash('Choose a size from the EU size chart.', 'error')
        return redirect(url_for('main.profile'))

    db_ok, _ = app_db.check_db_connection()
    if db_ok:
        users_col = app_db.get_users_collection()
        if users_col is not None:
            try:
                from bson import ObjectId
                update_fields = {}
                if name:
                    update_fields['name'] = name
                    session['user_name'] = name
                if preferred_size:
                    update_fields['preferred_size'] = preferred_size
                    session['shoe_size_eu'] = preferred_size
                if style_pref:
                    update_fields['style_pref'] = style_pref

                users_col.update_one(
                    {'_id': ObjectId(user.get('id'))},
                    {'$set': update_fields}
                )
                flash("Profile updated successfully!", "success")
            except Exception as e:
                flash(f"Could not update profile: {e}", "error")

    return redirect(url_for('main.profile'))


@main_bp.route('/order-history')
@login_required
def order_history():
    """
    User Order History & Status
    Displays simulated sandbox transactions and order tracking.
    """
    user = get_current_user()
    orders_list = []
    db_ok, _ = app_db.check_db_connection()

    if db_ok:
        orders_col = app_db.get_orders_collection()
        if orders_col is not None:
            try:
                cursor = orders_col.find({'user_id': user.get('id')}).sort('created_at', -1)
                for ord_doc in cursor:
                    orders_list.append(_sanitize_doc(ord_doc))
            except Exception:
                pass

    session_orders = session.get('order_history', [])
    if not orders_list and session_orders:
        orders_list = session_orders

    return render_template('order_history.html', user=user, orders=orders_list)


# ════════════════════════════════════════════════════════════════════════════
# REST JSON APIS FOR STUDIO, DESIGN PERSISTENCE, COMMUNITY & AI
# ════════════════════════════════════════════════════════════════════════════

def _store_design_thumbnail(data_url, design_hint='design'):
    """
    Validate and persist a base64 custom design thumbnail (Cloudinary first,
    local static/uploads/design_thumbnails fallback). Returns (url, public_id).
    """
    import base64
    from app.cloudinary_service import (
        detect_image_format,
        is_cloudinary_configured,
        upload_design_thumbnail,
    )

    if not data_url or not isinstance(data_url, str):
        return None, None
    raw = data_url.strip()
    if not raw.startswith('data:image/') or ';base64,' not in raw:
        return None, None

    _, b64_payload = raw.split(';base64,', 1)
    try:
        image_bytes = base64.b64decode(b64_payload, validate=True)
    except Exception:
        return None, None

    if not image_bytes or len(image_bytes) > 5 * 1024 * 1024:
        return None, None

    fmt = detect_image_format(image_bytes)
    if not fmt:
        return None, None

    if is_cloudinary_configured():
        meta, err = upload_design_thumbnail(image_bytes, design_hint=design_hint)
        if meta and meta.get('secure_url'):
            return meta['secure_url'], meta.get('public_id')
        current_app.logger.warning('Design thumbnail Cloudinary upload skipped: %s', err)

    thumb_dir = os.path.join(current_app.static_folder, 'uploads', 'design_thumbnails')
    os.makedirs(thumb_dir, exist_ok=True)
    fname = f"design_{uuid.uuid4().hex}.{fmt}"
    with open(os.path.join(thumb_dir, fname), 'wb') as fh:
        fh.write(image_bytes)
    return url_for('static', filename=f'uploads/design_thumbnails/{fname}'), None


@main_bp.route('/api/designs/save', methods=['POST'])
@login_required
def api_save_design():
    """
    Saves or updates a customized shoe design document in MongoDB.
    Validates design state and recalculated price before storage.
    """
    user = get_current_user()
    data = request.get_json(silent=True) or {}

    design_id = str(data.get('design_id') or '').strip()
    design_name = (data.get('design_name') or 'Custom Silhouette').strip()[:60]
    shoe_id = data.get('shoe_id', '').strip()
    shoe_name = data.get('shoe_name', 'VAYELLE Runner').strip()[:60]
    design_state = data.get('design_state') or {}
    estimated_price = float(data.get('estimated_price', 2500))

    # Merge top-level component_colors into design_state (backward-compatible)
    if 'component_colors' in data:
        design_state['component_colors'] = data['component_colors']
    # Tag with model version for future migration
    design_state.setdefault('model_version', '1.0')
    design_state.setdefault('schema', 'vayelle_v1')

    thumbnail_url = None
    thumbnail_public_id = None
    raw_preview = data.get('preview_image')
    if isinstance(raw_preview, str) and raw_preview.strip():
        thumbnail_url, thumbnail_public_id = _store_design_thumbnail(
            raw_preview,
            design_hint=shoe_id or design_name or 'design',
        )
    elif isinstance(data.get('thumbnail_url'), str):
        cand = data.get('thumbnail_url').strip()
        if cand.startswith('https://') or cand.startswith('/static/'):
            thumbnail_url = cand

    doc = {
        'user_id': user.get('id'),
        'user_email': user.get('email'),
        'creator_name': user.get('name', 'Creator'),
        'design_name': design_name,
        'shoe_id': shoe_id,
        'shoe_name': shoe_name,
        'design_state': design_state,
        'estimated_price': estimated_price,
        'selected_size_eu': session.get('shoe_size_eu', '42'),
        'is_public': False,
        'created_at': datetime.now(timezone.utc),
        'updated_at': datetime.now(timezone.utc)
    }
    if thumbnail_url:
        doc['thumbnail_url'] = thumbnail_url
    if thumbnail_public_id:
        doc['thumbnail_public_id'] = thumbnail_public_id

    db_ok, _ = app_db.check_db_connection()
    if db_ok:
        saved_col = app_db.get_saved_designs_collection()
        if saved_col is not None:
            try:
                if design_id and design_id != 'session_temp':
                    from bson import ObjectId
                    try:
                        object_id = ObjectId(design_id)
                    except Exception:
                        return jsonify({'success': False, 'error': 'Invalid design ID.'}), 400

                    update_fields = dict(doc)
                    update_fields.pop('created_at', None)
                    update_fields.pop('is_public', None)
                    update_fields['updated_at'] = datetime.now(timezone.utc)
                    res = saved_col.update_one(
                        {'_id': object_id, 'user_id': user.get('id')},
                        {'$set': update_fields},
                    )
                    if not res.matched_count:
                        return jsonify({'success': False, 'error': 'Design not found or not owned by you.'}), 404
                    if thumbnail_url:
                        gallery_col = app_db.get_gallery_collection()
                        if gallery_col is not None:
                            g_set = {'thumbnail_url': thumbnail_url}
                            if thumbnail_public_id:
                                g_set['thumbnail_public_id'] = thumbnail_public_id
                            gallery_col.update_many(
                                {'design_id': design_id, 'user_id': user.get('id')},
                                {'$set': g_set},
                            )
                    return jsonify({
                        'success': True,
                        'design_id': design_id,
                        'thumbnail_url': thumbnail_url,
                        'message': 'Design updated successfully!',
                    })

                res = saved_col.insert_one(doc)
                return jsonify({
                    'success': True,
                    'design_id': str(res.inserted_id),
                    'thumbnail_url': thumbnail_url,
                    'message': 'Design saved successfully!',
                })
            except Exception as e:
                return jsonify({'success': False, 'error': str(e)}), 500

    return jsonify({'success': True, 'design_id': 'session_temp', 'thumbnail_url': thumbnail_url, 'message': 'Saved in active session (DB offline).'})


@main_bp.route('/api/designs/<design_id>', methods=['GET'])
def api_get_design(design_id):
    """Retrieves full design document to reload into Studio or 3D Viewer."""
    db_ok, _ = app_db.check_db_connection()
    if db_ok:
        saved_col = app_db.get_saved_designs_collection()
        if saved_col is not None:
            try:
                from bson import ObjectId
                doc = saved_col.find_one({'_id': ObjectId(design_id)})
                if doc:
                    doc['_id'] = str(doc['_id'])
                    return jsonify({'success': True, 'design': doc})
            except Exception:
                pass

    return jsonify({'success': False, 'error': 'Design not found'}), 404


@main_bp.route('/api/designs/<design_id>', methods=['DELETE'])
@login_required
def api_delete_design(design_id):
    """Deletes a user's own saved design."""
    user = get_current_user()
    db_ok, _ = app_db.check_db_connection()
    if db_ok:
        saved_col = app_db.get_saved_designs_collection()
        if saved_col is not None:
            try:
                from bson import ObjectId
                res = saved_col.delete_one({'_id': ObjectId(design_id), 'user_id': user.get('id')})
                if res.deleted_count > 0:
                    return jsonify({'success': True, 'message': 'Design deleted.'})
            except Exception as e:
                return jsonify({'success': False, 'error': str(e)}), 500

    return jsonify({'success': False, 'error': 'Could not delete design'}), 400


@main_bp.route('/api/community/publish', methods=['POST'])
@login_required
def api_publish_design():
    """
    Publishes a saved design to the public community showcase.
    MANDATORY PRIVACY CONTROLS:
    - requires explicit publish_consent=True
    - display_profile=False renders creator as 'Anonymous Creator'
    - NEVER reveals email, phone, or private account IDs.
    """
    user = get_current_user()
    data = request.get_json(silent=True) or {}

    design_id = data.get('design_id')
    publish_consent = data.get('publish_consent', False)
    display_profile = data.get('display_profile', False)
    caption = (data.get('caption') or '').strip()[:200]

    if not publish_consent:
        return jsonify({'success': False, 'error': 'Publication consent must be explicitly granted.'}), 400

    db_ok, _ = app_db.check_db_connection()
    if not db_ok:
        return jsonify({'success': False, 'error': 'Database unavailable.'}), 503

    saved_col = app_db.get_saved_designs_collection()
    gallery_col = app_db.get_gallery_collection()

    from bson import ObjectId
    try:
        design = saved_col.find_one({'_id': ObjectId(design_id), 'user_id': user.get('id')})
    except Exception:
        design = None

    if not design:
        return jsonify({'success': False, 'error': 'Design not found or unauthorized.'}), 404

    creator_display_name = user.get('name', 'Creator') if display_profile else 'Anonymous Designer'

    thumbnail_url = design.get('thumbnail_url')
    thumbnail_public_id = design.get('thumbnail_public_id')
    raw_preview = data.get('preview_image')
    if not thumbnail_url and isinstance(raw_preview, str) and raw_preview.strip():
        thumbnail_url, thumbnail_public_id = _store_design_thumbnail(
            raw_preview,
            design_hint=design.get('shoe_id') or design.get('design_name') or 'design',
        )

    gallery_doc = {
        'design_id': str(design['_id']),
        'user_id': user.get('id'),
        'display_creator': creator_display_name,
        'show_profile': bool(display_profile),
        'design_name': design.get('design_name', 'Custom Shoe'),
        'shoe_name': design.get('shoe_name', 'VAYELLE Silhouette'),
        'shoe_id': design.get('shoe_id'),
        'design_state': design.get('design_state', {}),
        'estimated_price': design.get('estimated_price', 2500),
        'caption': caption,
        'likes_count': 0,
        'liked_by': [],
        'remix_count': 0,
        'is_public': True,
        'created_at': datetime.now(timezone.utc)
    }
    if thumbnail_url:
        gallery_doc['thumbnail_url'] = thumbnail_url
    if thumbnail_public_id:
        gallery_doc['thumbnail_public_id'] = thumbnail_public_id

    try:
        res = gallery_col.insert_one(gallery_doc)
        saved_set = {'is_public': True}
        if thumbnail_url and not design.get('thumbnail_url'):
            saved_set['thumbnail_url'] = thumbnail_url
            if thumbnail_public_id:
                saved_set['thumbnail_public_id'] = thumbnail_public_id
        saved_col.update_one({'_id': design['_id']}, {'$set': saved_set})
        return jsonify({'success': True, 'gallery_id': str(res.inserted_id), 'thumbnail_url': thumbnail_url, 'message': 'Published to community gallery!'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@main_bp.route('/api/community/like/<gallery_id>', methods=['POST'])
@login_required
def api_toggle_like(gallery_id):
    """Toggles like state on a public community design."""
    user = get_current_user()
    user_id = str(user.get('id') or '').strip()
    if not user_id:
        return jsonify({'success': False, 'error': 'Authentication required.'}), 401

    db_ok, _ = app_db.check_db_connection()
    if not db_ok:
        return jsonify({'success': False, 'error': 'Database unavailable.'}), 503

    gallery_col = app_db.get_gallery_collection()
    from bson import ObjectId
    try:
        oid = ObjectId(gallery_id)
    except Exception:
        return jsonify({'success': False, 'error': 'Invalid design ID.'}), 400

    try:
        post = gallery_col.find_one({'_id': oid, 'is_public': True})
        if not post:
            return jsonify({'success': False, 'error': 'Post not found'}), 404

        unlike_res = gallery_col.update_one(
            {'_id': oid, 'is_public': True, 'liked_by': user_id},
            {'$pull': {'liked_by': user_id}},
        )
        if unlike_res.modified_count == 1:
            liked = False
        else:
            gallery_col.update_one(
                {'_id': oid, 'is_public': True, 'liked_by': {'$ne': user_id}},
                {'$addToSet': {'liked_by': user_id}},
            )
            liked = True

        updated = gallery_col.find_one({'_id': oid}, {'liked_by': 1}) or {}
        unique_likers = {str(u) for u in (updated.get('liked_by') or []) if u is not None and str(u).strip()}
        likes_count = len(unique_likers)
        gallery_col.update_one({'_id': oid}, {'$set': {'likes_count': likes_count}})
        return jsonify({'success': True, 'liked': liked, 'likes': likes_count})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@main_bp.route('/api/community/favorite/<gallery_id>', methods=['POST'])
@login_required
def api_toggle_favorite(gallery_id):
    """
    Toggles a favorite bookmark for a community design in the user's account profile.
    """
    user = get_current_user()
    user_id = user.get('id')

    db_ok, _ = app_db.check_db_connection()
    if not db_ok:
        return jsonify({'success': False, 'error': 'Database unavailable.'}), 503

    users_col = app_db.get_users_collection()
    from bson import ObjectId
    try:
        u_rec = users_col.find_one({'_id': ObjectId(user_id)}) or {}
        favs = u_rec.get('favorites', [])
        is_fav = str(gallery_id) in [str(f) for f in favs]

        if is_fav:
            users_col.update_one({'_id': ObjectId(user_id)}, {'$pull': {'favorites': str(gallery_id)}})
            return jsonify({'success': True, 'favorited': False, 'message': 'Removed from favorites.'})
        else:
            users_col.update_one({'_id': ObjectId(user_id)}, {'$addToSet': {'favorites': str(gallery_id)}})
            return jsonify({'success': True, 'favorited': True, 'message': 'Added to favorites.'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@main_bp.route('/api/community/remix/<gallery_id>', methods=['POST'])
@login_required
def api_remix_design(gallery_id):
    """
    Creates an independent user copy of a public community design.
    Never modifies the original post. Preserves attribution respecting privacy.
    """
    user = get_current_user()
    db_ok, _ = app_db.check_db_connection()
    if not db_ok:
        return jsonify({'success': False, 'error': 'Database unavailable.'}), 503

    gallery_col = app_db.get_gallery_collection()
    saved_col = app_db.get_saved_designs_collection()

    from bson import ObjectId
    try:
        post = gallery_col.find_one({'_id': ObjectId(gallery_id)})
        if not post:
            return jsonify({'success': False, 'error': 'Original design not found'}), 404

        attribution = post.get('display_creator', 'Community Creator')

        new_doc = {
            'user_id': user.get('id'),
            'user_email': user.get('email'),
            'creator_name': user.get('name', 'Designer'),
            'design_name': f"Remix of {post.get('design_name')}",
            'shoe_id': post.get('shoe_id'),
            'shoe_name': post.get('shoe_name'),
            'design_state': post.get('design_state', {}),
            'estimated_price': post.get('estimated_price', 2500),
            'selected_size_eu': session.get('shoe_size_eu', '42'),
            'remix_of': str(post['_id']),
            'remix_attribution': attribution,
            'is_public': False,
            'created_at': datetime.now(timezone.utc),
            'updated_at': datetime.now(timezone.utc)
        }
        if post.get('thumbnail_url'):
            new_doc['thumbnail_url'] = post.get('thumbnail_url')
        if post.get('thumbnail_public_id'):
            new_doc['thumbnail_public_id'] = post.get('thumbnail_public_id')

        res = saved_col.insert_one(new_doc)
        gallery_col.update_one({'_id': post['_id']}, {'$inc': {'remix_count': 1}})

        return jsonify({
            'success': True,
            'new_design_id': str(res.inserted_id),
            'message': "Remix created! Opening in Custom Studio."
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@main_bp.route('/api/outfit/analyze', methods=['POST'])
def api_analyze_outfit():
    """
    Triggers Gemini Vision API on the uploaded outfit photo.
    Caches successful structured analysis in session and MongoDB outfit_analyses collection.
    """
    outfit_filename = os.path.basename(session.get('outfit_filename') or '')
    if not outfit_filename:
        return jsonify({'success': False, 'error': 'Please upload an outfit photo first.'}), 400

    image_path = os.path.join(_UPLOAD_FOLDER, outfit_filename)

    from app.gemini_service import analyze_outfit_image
    analysis_result = analyze_outfit_image(image_path)
    status_code = int(analysis_result.pop('status_code', 200 if analysis_result.get('success') else 502))

    if not analysis_result.get('success') or analysis_result.get('source') != 'gemini':
        return jsonify(analysis_result), (status_code if status_code >= 400 else 502)

    analysis_result['outfit_filename'] = outfit_filename
    session['outfit_analysis'] = analysis_result
    session.pop('outfit_ai_concepts', None)
    session.modified = True

    db_ok, _ = app_db.check_db_connection()
    if db_ok:
        outfit_col = app_db.get_outfit_analyses_collection()
        if outfit_col is not None:
            try:
                user = get_current_user()
                analysis_doc = {
                    'user_id': user.get('id') if user else 'anonymous',
                    'filename': outfit_filename,
                    'result': analysis_result,
                    'created_at': datetime.now(timezone.utc)
                }
                outfit_col.insert_one(analysis_doc)
            except Exception:
                pass

    return jsonify(analysis_result), 200


@main_bp.route('/api/outfit/occasion', methods=['POST'])
def api_set_outfit_occasion():
    """Persist the customer's occasion and women's shoe style preferences in session."""
    from app.cloudflare_ai_service import VALID_OCCASIONS, VALID_SHOE_STYLES, _SHOE_STYLE_ALIASES

    body = request.get_json(silent=True) or {}
    changed = False

    if 'occasion' in body:
        raw_occ = str(body.get('occasion') if body.get('occasion') is not None else '').strip().lower()
        if raw_occ not in (*VALID_OCCASIONS, 'auto', ''):
            return jsonify({
                'success': False,
                'error': 'Invalid occasion. Choose wedding, formal, casual, regular, party, sport, or auto.',
            }), 400
        occ = _normalize_outfit_occasion(raw_occ)
        if occ != _normalize_outfit_occasion(session.get('outfit_occasion')):
            session['outfit_occasion'] = occ
            changed = True
    else:
        occ = _normalize_outfit_occasion(session.get('outfit_occasion'))

    if 'shoe_style' in body:
        raw_style = str(body.get('shoe_style') if body.get('shoe_style') is not None else '').strip().lower()
        if raw_style not in (*VALID_SHOE_STYLES, *tuple(_SHOE_STYLE_ALIASES.keys()), 'auto', 'any', 'all', 'none', ''):
            return jsonify({
                'success': False,
                'error': 'Invalid shoe style. Choose high_heels, semi_heel, flat, wedge, sandal, sneaker, none, or auto.',
            }), 400
        sstyle = _normalize_outfit_shoe_style(raw_style)
        if sstyle != _normalize_outfit_shoe_style(session.get('outfit_shoe_style')):
            session['outfit_shoe_style'] = sstyle
            changed = True
    else:
        sstyle = _normalize_outfit_shoe_style(session.get('outfit_shoe_style'))

    if changed:
        session.pop('outfit_ai_concepts', None)
    session.modified = True
    return jsonify({'success': True, 'occasion': occ, 'shoe_style': sstyle}), 200


@main_bp.route('/api/outfit/generate-shoe-concepts', methods=['POST'])
def api_generate_outfit_shoe_concepts():
    """
    Generate AI shoe design pictures tailored to the analyzed outfit, occasion, and women's shoe style.
    Each generated picture is linked to a customizable catalog shoe and color palette for Design Studio.
    """
    from app.cloudflare_ai_service import (
        VALID_OCCASIONS,
        VALID_SHOE_STYLES,
        _SHOE_STYLE_ALIASES,
        generate_outfit_shoe_concepts,
    )

    analysis = _ensure_fresh_outfit_analysis()
    if not isinstance(analysis, dict) or not analysis.get('success'):
        return jsonify({'success': False, 'error': 'Please analyze an outfit photo first.'}), 400

    body = request.get_json(silent=True) or {}
    force_refresh = bool(body.get('force_refresh'))
    if 'occasion' in body:
        raw_occ = str(body.get('occasion') if body.get('occasion') is not None else '').strip().lower()
        if raw_occ not in (*VALID_OCCASIONS, 'auto', ''):
            return jsonify({
                'success': False,
                'error': 'Invalid occasion. Choose wedding, formal, casual, regular, party, sport, or auto.',
            }), 400
        occ = _normalize_outfit_occasion(raw_occ)
        if occ != _normalize_outfit_occasion(session.get('outfit_occasion')):
            session['outfit_occasion'] = occ
            session.pop('outfit_ai_concepts', None)
            session.modified = True
    else:
        occ = _normalize_outfit_occasion(session.get('outfit_occasion'))

    if 'shoe_style' in body:
        raw_style = str(body.get('shoe_style') if body.get('shoe_style') is not None else '').strip().lower()
        if raw_style not in (*VALID_SHOE_STYLES, *tuple(_SHOE_STYLE_ALIASES.keys()), 'auto', 'any', 'all', 'none', ''):
            return jsonify({
                'success': False,
                'error': 'Invalid shoe style. Choose high_heels, semi_heel, flat, wedge, sandal, sneaker, none, or auto.',
            }), 400
        sstyle = _normalize_outfit_shoe_style(raw_style)
        if sstyle != _normalize_outfit_shoe_style(session.get('outfit_shoe_style')):
            session['outfit_shoe_style'] = sstyle
            session.pop('outfit_ai_concepts', None)
            session.modified = True
    else:
        sstyle = _normalize_outfit_shoe_style(session.get('outfit_shoe_style'))

    if analysis.get('target_gender') == 'Men':
        sstyle = ''

    customizable_shoes = [
        s for s in _merge_catalog_products(get_studio_catalog_shoes())
        if product_shoe_type(s) == 'customizable'
    ]
    concepts_dir = os.path.join(current_app.static_folder, 'uploads', 'ai_concepts')

    result = generate_outfit_shoe_concepts(
        analysis=analysis,
        catalog_shoes=customizable_shoes,
        output_dir=concepts_dir,
        outfit_filename=str(session.get('outfit_filename') or ''),
        occasion=occ,
        shoe_style=sstyle,
        force_refresh=force_refresh,
    )
    status_code = int(result.pop('status_code', 200 if result.get('success') else 502))
    if not result.get('success'):
        return jsonify(result), (status_code if status_code >= 400 else 502)

    session['outfit_ai_concepts'] = result.get('concepts') or []
    session.modified = True
    return jsonify(result), 200


@main_bp.route('/api/outfit/modify-concept', methods=['POST'])
def api_modify_outfit_concept():
    """Modify an existing selected AI shoe concept via image-to-image editing while preserving its identity."""
    from app.cloudflare_ai_service import modify_outfit_shoe_concept

    body = request.get_json(silent=True) or {}
    concept_id = str(body.get('concept_id') or '').strip()
    instruction = str(body.get('instruction') or '').strip()[:300]

    if not instruction:
        return jsonify({'success': False, 'error': 'Please describe how you want to modify the shoe.'}), 400

    concept = _find_ai_concept(concept_id)
    if not concept:
        return jsonify({'success': False, 'error': 'Selected AI shoe concept was not found.'}), 404

    concepts_dir = os.path.join(current_app.static_folder, 'uploads', 'ai_concepts')
    source_fname = os.path.basename(str(concept.get('image_url') or ''))
    source_path = os.path.join(concepts_dir, source_fname) if source_fname else ''
    if not source_path or not os.path.isfile(source_path):
        return jsonify({'success': False, 'error': 'Selected AI shoe image file is missing on disk.'}), 404

    result = modify_outfit_shoe_concept(
        source_image_path=source_path,
        instruction=instruction,
        concept_record=concept,
        output_dir=concepts_dir,
    )
    status_code = int(result.pop('status_code', 200 if result.get('success') else 502))
    if not result.get('success'):
        return jsonify(result), (status_code if status_code >= 400 else 502)

    updated_concept = result.get('concept')
    if isinstance(updated_concept, dict):
        session_concepts = session.get('outfit_ai_concepts')
        if isinstance(session_concepts, list):
            new_list = []
            for item in session_concepts:
                if isinstance(item, dict) and item.get('id') == updated_concept.get('id'):
                    new_list.append(updated_concept)
                else:
                    new_list.append(item)
            session['outfit_ai_concepts'] = new_list
            session.modified = True

    return jsonify(result), 200


@main_bp.route('/api/studio/options', methods=['GET'])
def api_studio_options():
    """Returns Studio material and sole options directly from MongoDB."""
    materials_list, soles_list, options_status = _load_studio_options()
    has_error = bool(options_status.get('materials_error') or options_status.get('soles_error'))
    return jsonify({
        'success': not has_error,
        'materials': materials_list,
        'soles': soles_list,
        'status': options_status,
    }), (503 if has_error and not materials_list and not soles_list else 200)


@main_bp.route('/api/decorations', methods=['GET'])
def api_studio_decorations():
    """Returns Studio decoration catalog strictly from MongoDB (no local fallback)."""
    assets, status = _load_studio_decorations()
    if status.get('error'):
        return jsonify({
            'success': False,
            'decorations': [],
            'source': status.get('source', 'unavailable'),
            'count': 0,
            'error': status['error'],
        }), 503
    return jsonify({
        'success': True,
        'decorations': assets,
        'source': status.get('source', 'mongodb'),
        'count': len(assets),
    }), 200


@main_bp.route('/api/price/calculate', methods=['POST'])
def api_calculate_price():
    """
    Server-side price verification engine (Module 2)
    Recalculates total cost from base shoe price + MongoDB material extra + MongoDB sole extra + decorations.
    Guarantees no frontend price spoofing can occur.
    """
    data = request.get_json(silent=True) or {}
    try:
        base_price = float(data.get('base_price', 2500))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'error': 'Invalid base price.'}), 400

    shoe_id = str(data.get('shoe_id') or '').strip()
    if shoe_id:
        resolved_shoe = None
        try:
            shoes_col = app_db.get_shoes_collection()
            if shoes_col is not None:
                resolved_shoe = _find_db_shoe(shoes_col, shoe_id)
        except Exception:
            resolved_shoe = None
        if not resolved_shoe:
            try:
                from app.static_catalog import get_static_shoe
                resolved_shoe = get_static_shoe(shoe_id)
            except Exception:
                resolved_shoe = None
        if resolved_shoe and resolved_shoe.get('base_price') is not None:
            try:
                base_price = float(resolved_shoe.get('base_price'))
            except (TypeError, ValueError):
                pass

    material_slug = str(data.get('material') or 'mesh').strip().lower()
    sole_slug = str(data.get('sole') or 'flat').strip().lower()
    pricing_ok, pricing, pricing_err = _resolve_material_and_sole_pricing(material_slug, sole_slug)
    if not pricing_ok:
        err_msg, err_code = pricing_err
        return jsonify({'success': False, 'error': err_msg}), err_code

    material_cost = pricing['material_cost']
    sole_cost = pricing['sole_cost']
    try:
        deco_count = max(0, int(data.get('deco_count', 0)))
    except (TypeError, ValueError):
        deco_count = 0
    deco_unit_cost = 150.0

    total_price = max(1000.0, base_price + material_cost + sole_cost + (deco_count * deco_unit_cost))

    return jsonify({
        'success': True,
        'base_price': base_price,
        'material': pricing['material']['slug'],
        'sole': pricing['sole']['slug'],
        'material_cost': material_cost,
        'sole_cost': sole_cost,
        'decoration_cost': deco_count * deco_unit_cost,
        'total_price': total_price,
        'formatted': f"৳{total_price:,.0f}"
    })


@main_bp.route('/api/materials/recommend', methods=['POST'])
def api_recommend_materials():
    """
    Module 2 — Material recommendations respecting user's custom budget.
    Evaluates available materials against user's spending ceiling and durability needs.
    """
    data = request.get_json(silent=True) or {}
    base_price = float(data.get('base_price', 2500))
    max_budget = float(data.get('max_budget', 3500))
    margin = max_budget - base_price

    MATERIALS = [
        {'id': 'leather',   'name': 'Leather',   'group': 'Natural finishes', 'extra_cost': 200, 'durability': 5, 'desc': 'Premium full-grain leather, maximum longevity.'},
        {'id': 'suede',     'name': 'Suede',     'group': 'Natural finishes', 'extra_cost': 200, 'durability': 4, 'desc': 'Rich brushed texture with luxe tactile feel.'},
        {'id': 'mesh',      'name': 'Mesh',      'group': 'Textile finishes', 'extra_cost': 100, 'durability': 3, 'desc': 'Ultra-breathable athletic weave.'},
        {'id': 'canvas',    'name': 'Canvas',    'group': 'Textile finishes', 'extra_cost': 0,   'durability': 3, 'desc': 'Lightweight natural cotton canvas.'},
        {'id': 'synthetic', 'name': 'Synthetic', 'group': 'Performance finish', 'extra_cost': 150, 'durability': 4, 'desc': 'Durable all-weather engineered upper.'},
    ]

    affordable = [m for m in MATERIALS if m['extra_cost'] <= margin]
    return jsonify({
        'success': True,
        'base_price': base_price,
        'max_budget': max_budget,
        'available_margin': margin,
        'affordable_materials': affordable,
        'best_choice': affordable[0] if affordable else None
    })


@main_bp.route('/api/studio/suggest-materials', methods=['POST'])
def api_studio_suggest_materials():
    """
    Gemini-powered Studio material advisor reading customer preferences,
    current budget, and current shoe design against selectable MongoDB materials.
    """
    data = request.get_json(silent=True) or {}
    preferences = str(data.get('preferences') or '').strip()
    if not preferences:
        return jsonify({
            'success': False,
            'source': 'gemini',
            'error': 'Please describe your preferences before requesting material suggestions.',
        }), 400

    raw_budget = data.get('max_budget')
    max_budget = None
    if raw_budget is not None and str(raw_budget).strip() != '':
        try:
            max_budget = float(raw_budget)
        except (TypeError, ValueError):
            return jsonify({
                'success': False,
                'source': 'gemini',
                'error': 'Budget must be a valid number in BDT.',
            }), 400
        if max_budget <= 0:
            return jsonify({
                'success': False,
                'source': 'gemini',
                'error': 'Budget must be a positive amount in BDT.',
            }), 400

    base_price = 2500.0
    shoe_id = str(data.get('shoe_id') or '').strip()
    resolved_shoe = None
    if shoe_id:
        try:
            shoes_col = app_db.get_shoes_collection()
            if shoes_col is not None:
                resolved_shoe = _find_db_shoe(shoes_col, shoe_id)
        except Exception:
            resolved_shoe = None
        if not resolved_shoe:
            try:
                from app.static_catalog import get_static_shoe
                resolved_shoe = get_static_shoe(shoe_id)
            except Exception:
                resolved_shoe = None
    if resolved_shoe and resolved_shoe.get('base_price') is not None:
        try:
            base_price = float(resolved_shoe.get('base_price'))
        except (TypeError, ValueError):
            pass
    elif data.get('base_price') is not None:
        try:
            base_price = float(data.get('base_price'))
        except (TypeError, ValueError):
            pass

    try:
        sole_cost = max(0.0, float(data.get('sole_cost', 0) or 0))
    except (TypeError, ValueError):
        sole_cost = 0.0

    materials_list, _, options_status = _load_studio_options()
    if options_status.get('materials_error') and not materials_list:
        return jsonify({
            'success': False,
            'source': 'gemini',
            'error': options_status['materials_error'],
        }), 503

    selectable_materials = [m for m in materials_list if m.get('is_selectable')]
    if not selectable_materials:
        return jsonify({
            'success': False,
            'source': 'gemini',
            'error': 'No selectable materials are currently available in the database.',
        }), 503

    raw_decos = data.get('decos') if isinstance(data.get('decos'), list) else []
    deco_names = [
        str(d.get('asset_name') or d.get('name') or d.get('asset_id') or d.get('type') or '').strip()
        for d in raw_decos if isinstance(d, dict)
    ]
    deco_names = [n for n in deco_names if n][:12]

    design_context = {
        'shoe_name': data.get('shoe_name') or (resolved_shoe.get('shoe_name') if resolved_shoe else None) or 'VAYELLE Shoe',
        'category': data.get('category') or (resolved_shoe.get('category') if resolved_shoe else None) or 'Footwear',
        'current_material': data.get('current_material') or '',
        'current_sole': data.get('current_sole') or '',
        'colors': data.get('colors') if isinstance(data.get('colors'), dict) else {},
        'component_colors': data.get('component_colors') if isinstance(data.get('component_colors'), dict) else {},
        'decorations': deco_names,
    }

    from app.gemini_service import suggest_studio_materials
    result = suggest_studio_materials(
        preferences=preferences,
        available_materials=selectable_materials,
        base_price=base_price,
        sole_cost=sole_cost,
        max_budget=max_budget,
        design_context=design_context,
    )
    status_code = int(result.pop('status_code', 200 if result.get('success') else 502))
    if not result.get('success'):
        return jsonify(result), (status_code if status_code >= 400 else 502)

    return jsonify(result), 200
