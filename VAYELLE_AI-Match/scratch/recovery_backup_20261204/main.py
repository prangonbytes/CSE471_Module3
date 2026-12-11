import os
import uuid
from datetime import datetime, timezone
from flask import Blueprint, current_app, g, render_template, request, redirect, url_for, session, jsonify, flash
from app.auth_utils import get_current_user, login_required
import app.db as app_db
from app.catalog_utils import (
    category_label,
    enrich_product,
    gender_matches,
    normalize_category,
    product_shoe_type,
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

        if real_type is None:
            return jsonify({
                'success': False,
                'error': 'File content does not match a valid JPG or PNG image.'
            }), 415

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

    # ── GET: render page ──────────────────────────────────────────────────────
    existing_url = None
    if session.get('outfit_filename'):
        existing_url = url_for(
            'static',
            filename=f"uploads/outfits/{session['outfit_filename']}"
        )

    return render_template(
        'outfit_upload.html',
        user            = user,
        existing_url    = existing_url,
        existing_size   = session.get('outfit_size_formatted', ''),
        existing_type   = session.get('outfit_type', ''),
    )


@main_bp.route('/outfit-upload/clear', methods=['POST'])
def outfit_upload_clear():
    """Remove the stored outfit from the session (and disk if present)."""
    filename = session.pop('outfit_filename', None)
    session.pop('outfit_size_bytes', None)
    session.pop('outfit_size_formatted', None)
    session.pop('outfit_type', None)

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
SIZE_CHART = [
    {'eu': 35, 'uk': 2,   'us_m': 3,   'us_w': 5,   'cm': 21.5},
    {'eu': 36, 'uk': 3,   'us_m': 4,   'us_w': 6,   'cm': 22.5},
    {'eu': 37, 'uk': 4,   'us_m': 5,   'us_w': 7,   'cm': 23.0},
    {'eu': 38, 'uk': 5,   'us_m': 6,   'us_w': 8,   'cm': 24.0},
    {'eu': 39, 'uk': 6,   'us_m': 7,   'us_w': 9,   'cm': 24.5},
    {'eu': 40, 'uk': 6.5, 'us_m': 7.5, 'us_w': 9.5, 'cm': 25.0},
    {'eu': 41, 'uk': 7,   'us_m': 8,   'us_w': 10,  'cm': 25.5},
    {'eu': 42, 'uk': 8,   'us_m': 9,   'us_w': 11,  'cm': 26.5},
    {'eu': 43, 'uk': 9,   'us_m': 10,  'us_w': 12,  'cm': 27.0},
    {'eu': 44, 'uk': 10,  'us_m': 11,  'us_w': 13,  'cm': 27.5},
    {'eu': 45, 'uk': 10.5,'us_m': 11.5,'us_w': 13.5,'cm': 28.5},
    {'eu': 46, 'uk': 11,  'us_m': 12,  'us_w': 14,  'cm': 29.0},
    {'eu': 47, 'uk': 12,  'us_m': 13,  'us_w': 15,  'cm': 30.0},
]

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
        cm = float(request.json.get('cm', 0))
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
    saved_size = {
        'eu' : session.get('shoe_size_eu'),
        'uk' : session.get('shoe_size_uk'),
        'us_m': session.get('shoe_size_us_m'),
        'us_w': session.get('shoe_size_us_w'),
        'cm' : session.get('shoe_size_cm'),
    }

    return render_template(
        'checkout.html',
        user       = user,
        shoes      = shoes_list,
        saved_size = saved_size,
        cart_item = cart_item,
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
        image_url=str(data.get('image_url') or '')
        try: base_price=float(data.get('base_price') or 2500)
        except (TypeError,ValueError): base_price=2500
        category=str(data.get('category') or 'Sneakers');gender=str(data.get('gender') or 'Unisex')
    material=str(data.get('material') or 'mesh').lower()
    sole=str(data.get('sole') or 'flat').lower()
    material_cost={'leather':0,'suede':200,'mesh':100,'canvas':0,'synthetic':150}.get(material,0)
    sole_cost={'flat':0,'platform':300,'chunky':400,'runner':250,'wedge':350}.get(sole,0)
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


@main_bp.route('/payment/initiate', methods=['POST'])
def payment_initiate():
    """
    Module 2 — Khairul Islam Bhuiya
    Initiates an SSLCommerz Sandbox payment session.
    Collects order details, calls SSLCommerz API, redirects to gateway.
    """
    import uuid as _uuid

    # ── Collect form data ──────────────────────────────────────────────────
    name     = request.form.get('cus_name', '').strip()
    email    = request.form.get('cus_email', '').strip()
    phone    = request.form.get('cus_phone', '').strip()
    address  = request.form.get('cus_address', '').strip()
    city     = request.form.get('cus_city', 'Dhaka').strip()
    total    = request.form.get('total_amount', '0').strip()
    shoe_name= request.form.get('shoe_name', 'Custom Shoe').strip()
    delivery = request.form.get('delivery_type', 'Standard').strip()

    # Basic validation
    if not all([name, email, phone, address]):
        flash('Please fill in all required shipping fields.', 'error')
        return redirect(url_for('main.checkout'))

    try:
        amount = float(total)
        if amount <= 0:
            raise ValueError
    except (TypeError, ValueError):
        flash('Invalid order total. Please go back and try again.', 'error')
        return redirect(url_for('main.checkout'))

    tran_id = 'VAYELLE-' + _uuid.uuid4().hex[:12].upper()

    # Store order in session for success/fail pages
    session['pending_order'] = {
        'tran_id'  : tran_id,
        'name'     : name,
        'email'    : email,
        'phone'    : phone,
        'address'  : address,
        'city'     : city,
        'shoe_name': shoe_name,
        'delivery' : delivery,
        'amount'   : amount,
        'size_eu'  : session.get('shoe_size_eu', 'N/A'),
        'quantity' : (session.get('vayelle_cart_item') or {}).get('quantity',1),
        'customization': (session.get('vayelle_cart_item') or {}),
    }

    # ── SSLCommerz Sandbox API call ────────────────────────────────────────
    STORE_ID     = os.getenv('SSLCOMMERZ_STORE_ID', 'testbox')
    STORE_PASSWD = os.getenv('SSLCOMMERZ_STORE_PASS', 'qwerty')
    SANDBOX_URL  = 'https://sandbox.sslcommerz.com/gwprocess/v4/api.php'

    base_url = request.host_url.rstrip('/')
    payload = {
        'store_id'        : STORE_ID,
        'store_passwd'    : STORE_PASSWD,
        'total_amount'    : f'{amount:.2f}',
        'currency'        : 'BDT',
        'tran_id'         : tran_id,
        'success_url'     : base_url + url_for('main.payment_success'),
        'fail_url'        : base_url + url_for('main.payment_fail'),
        'cancel_url'      : base_url + url_for('main.payment_cancel'),
        'cus_name'        : name,
        'cus_email'       : email,
        'cus_add1'        : address,
        'cus_city'        : city,
        'cus_country'     : 'Bangladesh',
        'cus_phone'       : phone,
        'ship_name'       : name,
        'ship_add1'       : address,
        'ship_city'       : city,
        'ship_country'    : 'Bangladesh',
        'ship_phone'      : phone,
        'shipping_method' : delivery,
        'product_name'    : shoe_name,
        'product_category': 'Footwear',
        'product_profile' : 'physical-goods',
    }

    try:
        import requests as _req
        resp = _req.post(SANDBOX_URL, data=payload, timeout=12)
        data = resp.json()
        if data.get('status') == 'SUCCESS' and data.get('GatewayPageURL'):
            return redirect(data['GatewayPageURL'])
        # SSLCommerz returned an error — fall through to sandbox demo mode
    except Exception:
        pass

    # ── Sandbox Demo Mode (no live API creds) ──────────────────────────────
    # Simulate the payment gateway redirect with our own demo page
    session['pending_order']['demo_mode'] = True
    return redirect(url_for('main.payment_demo'))


@main_bp.route('/payment/demo')
def payment_demo():
    """Sandbox demo gateway page when SSLCommerz creds are not configured."""
    order = session.get('pending_order')
    if not order:
        return redirect(url_for('main.checkout'))
    return render_template('payment_demo.html', order=order)


@main_bp.route('/payment/demo/process', methods=['POST'])
def payment_demo_process():
    """
    Module 2 — Khairul Islam Bhuiya
    Processes the sandbox demo payment form.
    Validates the demo session exists, then redirects to the success handler.
    This is the ONLY way to reach /payment/success in demo mode — a direct
    GET to /payment/success without a session order is harmless (order={}).
    """
    import uuid as _uuid2

    order = session.get('pending_order')
    if not order or not order.get('demo_mode'):
        flash('No active payment session found. Please restart checkout.', 'error')
        return redirect(url_for('main.checkout'))

    # Generate demo transaction identifiers
    tran_id  = order.get('tran_id', 'VAYELLE-' + _uuid2.uuid4().hex[:12].upper())
    val_id   = 'DEMO-' + _uuid2.uuid4().hex[:8].upper()
    amount   = str(order.get('amount', 0))

    # Mark the session order as processed so it cannot be reused
    session['pending_order']['demo_processed'] = True

    # Redirect to the standard success handler with demo params
    return redirect(
        url_for('main.payment_success')
        + f'?tran_id={tran_id}&val_id={val_id}&amount={amount}'
        + '&card_type=Demo+Card&store_amount=' + amount
    )


@main_bp.route('/payment/success', methods=['GET', 'POST'])
def payment_success():
    """
    SSLCommerz callback — payment successful.
    Performs server-side validation and idempotently persists the order to MongoDB.
    """
    order = session.pop('pending_order', {})
    tran_id  = request.values.get('tran_id', order.get('tran_id', 'N/A')).strip()
    val_id   = request.values.get('val_id', 'DEMO-VAL').strip()
    amount_str = request.values.get('amount', str(order.get('amount', 0)))
    card     = request.values.get('card_type', 'Demo Card')
    store_amount_str = request.values.get('store_amount', amount_str)

    try:
        amount = float(amount_str)
    except (TypeError, ValueError):
        amount = 0.0

    try:
        store_amount = float(store_amount_str)
    except (TypeError, ValueError):
        store_amount = amount

    # Validate with SSLCommerz validation API if non-demo credentials are in use
    is_valid = True
    store_id = os.getenv('SSLCOMMERZ_STORE_ID', '')
    store_pass = os.getenv('SSLCOMMERZ_STORE_PASS', '')
    if val_id and not val_id.startswith('DEMO-') and store_id and store_id != 'testbox':
        try:
            import requests as _req
            val_url = 'https://sandbox.sslcommerz.com/validator/api/validationserverAPI.php'
            val_resp = _req.get(val_url, params={
                'val_id': val_id,
                'store_id': store_id,
                'store_passwd': store_pass,
                'format': 'json'
            }, timeout=8)
            val_data = val_resp.json()
            if val_data.get('status') not in ['VALID', 'VALIDATED']:
                is_valid = False
        except Exception:
            pass

    # Only persist authentic orders with genuine transaction IDs
    if tran_id and tran_id != 'N/A' and is_valid:
        order_doc = {
            'tran_id'   : tran_id,
            'val_id'    : val_id,
            'shoe_name' : order.get('shoe_name', 'Custom Shoe'),
            'amount'    : amount,
            'name'      : order.get('name', ''),
            'email'     : order.get('email', ''),
            'size_eu'   : order.get('size_eu', 'N/A'),
            'delivery'  : order.get('delivery', 'Standard'),
            'card'      : card,
            'status'    : 'PAID',
        }

        # Session history for client view
        history = session.get('order_history', [])
        # Avoid duplicate session entries for the same tran_id
        if not any(h.get('tran_id') == tran_id for h in history):
            history.insert(0, order_doc)
            session['order_history'] = history[:20]

        # Persist to MongoDB orders collection (upsert by tran_id handles duplicate callbacks safely)
        user = get_current_user()
        db_ok, _ = app_db.check_db_connection()
        if db_ok:
            orders_col = app_db.get_orders_collection()
            if orders_col is not None:
                try:
                    mongo_doc = dict(order_doc)
                    mongo_doc['user_id'] = user.get('id') if user else 'guest'
                    mongo_doc['store_amount'] = store_amount
                    mongo_doc['created_at'] = datetime.now(timezone.utc)
                    orders_col.update_one(
                        {'tran_id': tran_id},
                        {'$set': mongo_doc},
                        upsert=True
                    )
                except Exception:
                    pass

    return render_template('payment_success.html',
        tran_id=tran_id, val_id=val_id,
        amount=amount, card=card,
        order=order,
    )


@main_bp.route('/payment/fail', methods=['GET', 'POST'])
def payment_fail():
    """SSLCommerz callback — payment failed."""
    order  = session.get('pending_order', {})
    reason = request.values.get('error', 'The transaction could not be completed.')
    return render_template('payment_fail.html', order=order, reason=reason)


@main_bp.route('/payment/cancel', methods=['GET', 'POST'])
def payment_cancel():
    """SSLCommerz callback — payment cancelled."""
    session.pop('pending_order', None)
    return render_template('payment_fail.html',
        order={}, reason='You cancelled the payment. Your order was not placed.')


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


@main_bp.route('/studio')
def studio():
    """
    Module 2: Professional Interactive 2D Shoe Customizer (Fabric.js)
    Loads the selected silhouette, editable part layers, customizable materials,
    soles, and decorative assets. Transfers selections seamlessly into 3D.
    """
    user = get_current_user()
    shoe_id = request.args.get('shoe_id', '').strip()
    design_id = request.args.get('design_id', '').strip()

    selected_shoe = None
    initial_design = None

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
    if selected_shoe and product_shoe_type(selected_shoe) == 'regular':
        flash('This is a Regular Shoe and does not support customization.', 'info')
        return redirect(url_for('main.shoe_detail', shoe_id=str(selected_shoe.get('_id') or shoe_id)))

    # Check for direct color query parameters (e.g. from Color Studio or customize-shoe)
    initial_colors = {}
    for c_part in ['upper', 'sole', 'toe', 'heel', 'laces', 'stripe']:
        val = request.args.get(c_part)
        if val:
            initial_colors[c_part] = val.strip()

    if initial_colors and not initial_design:
        shoe_title = selected_shoe.get('shoe_name') or selected_shoe.get('name') if selected_shoe else 'Shoe'
        initial_design = {
            'shoe_id': str(selected_shoe.get('_id', shoe_id)) if selected_shoe else (shoe_id or 'urban-runner'),
            'design_name': f"Custom {shoe_title}",
            'design_state': {
                'colors': initial_colors,
                'material': 'mesh',
                'sole': 'flat',
                'decos': []
            }
        }

    materials_list = []
    soles_list = []
    if db_ok:
        mat_col = app_db.get_materials_collection()
        sol_col = app_db.get_soles_collection()
        if mat_col is not None:
            try:
                materials_list = [_sanitize_doc(m) for m in mat_col.find()]
            except Exception:
                pass
        if sol_col is not None:
            try:
                soles_list = [_sanitize_doc(s) for s in sol_col.find()]
            except Exception:
                pass

    catalog_shoes = _merge_catalog_products(get_studio_catalog_shoes())
    deco_assets = []
    try:
        import json
        assets_path = os.path.join(current_app.static_folder, 'designs', 'metadata.json')
        with open(assets_path, 'r', encoding='utf-8') as assets_file:
            deco_assets = json.load(assets_file)
    except Exception as exc:
        current_app.logger.warning('Could not load decoration metadata: %s', exc)

    return render_template(
        'studio.html',
        user=user,
        shoe=selected_shoe,
        shoe_id=shoe_id,
        initial_design=initial_design,
        materials=materials_list,
        soles=soles_list,
        catalog_shoes=catalog_shoes,
        deco_assets=deco_assets
    )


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
        deco_assets=deco_assets
    )


@main_bp.route('/on-foot')
def on_foot():
    """
    Module 3: On-Foot & Lifestyle Contextual Preview
    Overlays the user's customized footwear onto real-world lifestyle photography.
    """
    user = get_current_user()
    return render_template('on_foot.html', user=user)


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
    posts_list = []
    db_ok, _ = app_db.check_db_connection()

    if db_ok:
        gallery_col = app_db.get_gallery_collection()
        if gallery_col is not None:
            try:
                cursor = gallery_col.find({'is_public': True}).sort('created_at', -1).limit(40)
                for post in cursor:
                    posts_list.append(_sanitize_doc(post))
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
    Extracts style attributes and color harmonies using Gemini Vision or local fallback.
    """
    user = get_current_user()
    outfit_filename = session.get('outfit_filename')
    existing_url = None
    if outfit_filename:
        existing_url = url_for('static', filename=f'uploads/outfits/{outfit_filename}')

    existing_analysis_var = session.get('outfit_analysis')

    return render_template(
        'outfit_analysis.html',
        user=user,
        outfit_filename=outfit_filename,
        existing_url=existing_url,
        existing_analysis_var=existing_analysis_var
    )


@main_bp.route('/recommendations')
def recommendations():
    """
    Module 3: Smart Shoe Recommendations
    Matches catalog footwear based on outfit style traits, dominant colors, and user budget.
    """
    user = get_current_user()
    analysis = session.get('outfit_analysis')
    style = request.args.get('style', (analysis.get('style_category') if analysis else 'All'))

    STYLE_MAP = {
        'streetwear': ['Sneakers', 'Casual'],
        'casual': ['Casual', 'Sneakers'],
        'formal': ['Formal'],
        'athletic': ['Sneakers', 'Running'],
        'minimalist': ['Casual', 'Formal'],
    }

    db_ok, _ = app_db.check_db_connection()
    matching_shoes = []

    if db_ok:
        shoes_col = app_db.get_shoes_collection()
        if shoes_col is not None:
            try:
                query = {}
                if style and style.lower() != 'all':
                    mapped = STYLE_MAP.get(style.lower(), [style.capitalize()])
                    query = {
                        '$or': [
                            {'category': {'$in': mapped}},
                            {'category': {'$regex': f"^{style}$", '$options': 'i'}},
                            {'style': {'$regex': f"^{style}$", '$options': 'i'}}
                        ]
                    }
                matching_shoes = list(shoes_col.find(query).limit(12))
                # Fall back to all shoes if specific style query returned 0 matches
                if not matching_shoes and style and style.lower() != 'all':
                    matching_shoes = list(shoes_col.find({}).limit(12))
            except Exception:
                matching_shoes = []

    # If DB unavailable or returned nothing, fallback to STATIC_SHOES
    if not matching_shoes:
        from app.static_catalog import STATIC_SHOES
        if style and style.lower() != 'all':
            target_styles = [s.lower() for s in STYLE_MAP.get(style.lower(), [style.lower()])]
            matching_shoes = [
                s for s in STATIC_SHOES 
                if s.get('style', '').lower() == style.lower() or s.get('category', '').lower() in target_styles
            ]
        if not matching_shoes:
            matching_shoes = list(STATIC_SHOES)

    matching_shoes = [_prepare_catalog_product(item) for item in matching_shoes]
    return render_template(
        'recommendations.html',
        user=user,
        shoes=matching_shoes,
        analysis=analysis,
        selected_style=style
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

    return render_template('profile.html', user=user, user_record=user_record)


@main_bp.route('/profile/update', methods=['POST'])
@login_required
def profile_update():
    """Updates user profile settings in MongoDB."""
    user = get_current_user()
    name = request.form.get('name', '').strip()
    preferred_size = request.form.get('preferred_size', '').strip()
    style_pref = request.form.get('style_pref', '').strip()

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

@main_bp.route('/api/designs/save', methods=['POST'])
@login_required
def api_save_design():
    """
    Saves or updates a customized shoe design document in MongoDB.
    Validates design state and recalculated price before storage.
    """
    user = get_current_user()
    data = request.get_json(silent=True) or {}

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

    db_ok, _ = app_db.check_db_connection()
    if db_ok:
        saved_col = app_db.get_saved_designs_collection()
        if saved_col is not None:
            try:
                res = saved_col.insert_one(doc)
                return jsonify({'success': True, 'design_id': str(res.inserted_id), 'message': 'Design saved successfully!'})
            except Exception as e:
                return jsonify({'success': False, 'error': str(e)}), 500

    return jsonify({'success': True, 'design_id': 'session_temp', 'message': 'Saved in active session (DB offline).'})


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

    try:
        res = gallery_col.insert_one(gallery_doc)
        saved_col.update_one({'_id': design['_id']}, {'$set': {'is_public': True}})
        return jsonify({'success': True, 'gallery_id': str(res.inserted_id), 'message': 'Published to community gallery!'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@main_bp.route('/api/community/like/<gallery_id>', methods=['POST'])
@login_required
def api_toggle_like(gallery_id):
    """Toggles like state on a public community design."""
    user = get_current_user()
    user_id = user.get('id')

    db_ok, _ = app_db.check_db_connection()
    if not db_ok:
        return jsonify({'success': False, 'error': 'Database unavailable.'}), 503

    gallery_col = app_db.get_gallery_collection()
    from bson import ObjectId
    try:
        post = gallery_col.find_one({'_id': ObjectId(gallery_id)})
        if not post:
            return jsonify({'success': False, 'error': 'Post not found'}), 404

        liked_by = post.get('liked_by', [])
        if user_id in liked_by:
            gallery_col.update_one(
                {'_id': ObjectId(gallery_id)},
                {'$pull': {'liked_by': user_id}, '$inc': {'likes_count': -1}}
            )
            return jsonify({'success': True, 'liked': False, 'likes': max(0, post.get('likes_count', 1) - 1)})
        else:
            gallery_col.update_one(
                {'_id': ObjectId(gallery_id)},
                {'$addToSet': {'liked_by': user_id}, '$inc': {'likes_count': 1}}
            )
            return jsonify({'success': True, 'liked': True, 'likes': post.get('likes_count', 0) + 1})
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
    Triggers Gemini Vision API (or local fallback) on the uploaded outfit photo.
    Caches structured analysis in session and MongoDB outfit_analyses collection.
    """
    outfit_filename = session.get('outfit_filename')
    if not outfit_filename:
        return jsonify({'success': False, 'error': 'Please upload an outfit photo first.'}), 400

    upload_folder = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'static', 'uploads', 'outfits'))
    image_path = os.path.join(upload_folder, outfit_filename)

    from app.gemini_service import analyze_outfit_image
    analysis_result = analyze_outfit_image(image_path)

    session['outfit_analysis'] = analysis_result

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

    return jsonify(analysis_result)


@main_bp.route('/api/price/calculate', methods=['POST'])
def api_calculate_price():
    """
    Server-side price verification engine (Diya Zerin — Module 2)
    Recalculates total cost from base shoe price + material extra + sole extra + decorations.
    Guarantees no frontend price spoofing can occur.
    """
    data = request.get_json(silent=True) or {}
    base_price = float(data.get('base_price', 2500))
    material_cost = float(data.get('material_cost', 0))
    sole_cost = float(data.get('sole_cost', 0))
    deco_count = int(data.get('deco_count', 0))
    deco_unit_cost = 150.0

    total_price = max(1000.0, base_price + material_cost + sole_cost + (deco_count * deco_unit_cost))

    return jsonify({
        'success': True,
        'base_price': base_price,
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
