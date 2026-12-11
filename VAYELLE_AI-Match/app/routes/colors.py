"""
VAYELLE — Color Blueprint (Module 1: Color Exploration and Suggestions)
Author: Miftahul Islam Prangon (ID: 24101537)

Routes:
- /choose-design : Step 2 design choice gateway (Option A: Explore Designs vs Option B: Create Your Color)
- /colors        : Color Studio interface (Color Picker, Palette Generator, Shoe Suggestions, Contrast Checker)
- /customize-shoe: Transition screen with dummy shoe on left and active color palette on right
- /api/color/*   : JSON endpoints for Color API info, schemes, and WCAG contrast calculations
"""

from datetime import datetime, timezone
from flask import Blueprint, render_template, request, jsonify, session, redirect, url_for
from app.auth_utils import get_current_user
from app.db import get_palettes_collection, check_db_connection
from app.color_service import (
    get_color_info,
    get_color_scheme,
    calculate_contrast_ratio,
    get_curated_shoe_combinations,
    get_accessible_palette,
    sanitize_hex
)

colors_bp = Blueprint('colors', __name__)


@colors_bp.route('/choose-design')
def choose_design():
    """
    Step 1 & 2: Choose Your Design Gateway.
    Presents two distinct options:
    - Option A: Explore Designs (Athoy Roy's Category Catalog)
    - Option B: Create Your Color (Miftahul Islam Prangon's Color Studio)
    """
    user = get_current_user()
    return render_template('choose_design.html', user=user)


@colors_bp.route('/colors')
def color_studio():
    """
    Step 3: Color Studio Interface.
    Full-featured color exploration, Color API palette generator,
    footwear-tailored color suggestions, and WCAG contrast analysis.
    """
    user = get_current_user()
    initial_hex = request.args.get('hex', 'F36B38').strip()
    shoe_name = request.args.get('shoe_name', 'Urban Runner').strip()
    shoe_id = request.args.get('shoe_id', 'urban-runner').strip()

    curated_combinations = get_curated_shoe_combinations()
    initial_color_info = get_color_info(initial_hex)
    from app.static_catalog import get_all_static_shoes
    color_studio_shoes = [s for s in get_all_static_shoes() if s.get('is_customizable') and s.get('model_config_id')]

    return render_template(
        'colors.html',
        user=user,
        initial_color=initial_color_info,
        curated_combinations=curated_combinations,
        shoe_name=shoe_name,
        shoe_id=shoe_id,
        color_studio_shoes=color_studio_shoes
    )


@colors_bp.route('/customize-shoe')
def customize_shoe():
    """Bridge legacy Color Studio URLs directly into the real 2D Design Studio.

    The palette order maps to the Studio's legacy component color keys. The
    intermediate SVG mockup is intentionally skipped so the user customizes the
    selected GLB/2D silhouette rather than a separate non-editable illustration.
    """
    from app.static_catalog import get_static_shoe

    palette_raw = request.args.get('palette', '')
    shoe_name = request.args.get('shoe_name', 'VAYELLE Silhouette').strip()
    shoe_id = request.args.get('shoe_id', '').strip()
    if not shoe_id:
        shoe = get_static_shoe(shoe_name)
        shoe_id = str(shoe.get('_id')) if shoe else 'urban-runner'

    fallbacks = ['F36B38', '171717', 'F8F7F3', 'E9E2D4', 'FFFFFF', '2F55A4']
    component_keys = ['upper', 'sole', 'toe', 'heel', 'laces', 'stripe']
    supplied = [sanitize_hex(item) for item in palette_raw.split(',') if item.strip()]
    selected = supplied[:6]
    while len(selected) < len(component_keys):
        selected.append(get_color_info(fallbacks[len(selected)]).get('hex', '#' + fallbacks[len(selected)]))

    # Keep the palette in session for the user's saved-color workflow.
    session['active_palette'] = [get_color_info(value) for value in selected]
    params = {'shoe_id': shoe_id}
    for key, value in zip(component_keys, selected):
        params[key] = value
    return redirect(url_for('main.studio', **params))


# --- JSON API Endpoints ---

@colors_bp.route('/api/color/info')
def api_color_info():
    """Returns color details, RGB, HSL, and text contrast for a hex code."""
    hex_code = request.args.get('hex', 'F36B38')
    info = get_color_info(hex_code)
    return jsonify({"success": True, "data": info})


@colors_bp.route('/api/color/scheme')
def api_color_scheme():
    """Generates color schemes via Color API with local mathematical fallback."""
    hex_code = request.args.get('hex', 'F36B38')
    mode = request.args.get('mode', 'complementary')
    count = int(request.args.get('count', 5))
    scheme = get_color_scheme(hex_code, mode=mode, count=count)
    return jsonify({"success": True, "data": scheme})


@colors_bp.route('/api/color/contrast')
def api_color_contrast():
    """Calculates WCAG 2.1 contrast ratio and AA/AAA compliance between two colors."""
    c1 = request.args.get('c1', '171717')
    c2 = request.args.get('c2', 'F8F7F3')
    result = calculate_contrast_ratio(c1, c2)
    return jsonify({"success": True, "data": result})


@colors_bp.route('/api/color/accessible-palette')
def api_accessible_palette():
    """Returns Accessible Mode palettes with labels, patterns, and icons."""
    hex_code = request.args.get('hex', '0072B2')
    profile = request.args.get('profile', 'deuteranopia')
    result = get_accessible_palette(hex_code, profile=profile)
    return jsonify({"success": True, "data": result})


@colors_bp.route('/api/color/save-session', methods=['POST'])
def api_save_session_palette():
    """Saves the user's active palette in Flask session and MongoDB if available."""
    data = request.get_json(silent=True) or {}
    palette = data.get('palette', [])
    palette_name = data.get('name', 'Custom Shoe Palette').strip()[:50]
    harmony_type = data.get('harmony_type', 'custom').strip()[:30]
    shoe_name = data.get('shoe_name', '').strip()[:50]

    if isinstance(palette, list) and len(palette) > 0:
        cleaned_palette = [get_color_info(h) for h in palette[:10]]
        session['active_palette'] = cleaned_palette

        # Attempt persistent storage in MongoDB Atlas
        persisted = False
        db_id = None
        db_ok, _ = check_db_connection()
        if db_ok:
            palettes_col = get_palettes_collection()
            if palettes_col is not None:
                try:
                    user = get_current_user()
                    user_email = user.get('email') if user else 'anonymous'
                    doc = {
                        'name': palette_name,
                        'colors': [c.get('hex') for c in cleaned_palette if c.get('hex')],
                        'colors_detail': cleaned_palette,
                        'harmony_type': harmony_type,
                        'shoe_name': shoe_name,
                        'created_by': user_email,
                        'created_at': datetime.now(timezone.utc)
                    }
                    res = palettes_col.insert_one(doc)
                    persisted = True
                    db_id = str(res.inserted_id)
                except Exception as e:
                    persisted = False

        return jsonify({
            "success": True,
            "count": len(cleaned_palette),
            "persisted": persisted,
            "palette_id": db_id
        })
    return jsonify({"success": False, "message": "Invalid palette data"}), 400


@colors_bp.route('/api/color/palettes', methods=['GET'])
def api_get_saved_palettes():
    """Retrieves saved palettes from MongoDB Atlas (with fallback to session)."""
    db_ok, _ = check_db_connection()
    palettes = []
    if db_ok:
        palettes_col = get_palettes_collection()
        if palettes_col is not None:
            try:
                user = get_current_user()
                query = {}
                if user and user.get('email'):
                    query = {'$or': [{'created_by': user['email']}, {'created_by': 'anonymous'}]}
                cursor = palettes_col.find(query).sort('created_at', -1).limit(20)
                for doc in cursor:
                    doc['_id'] = str(doc['_id'])
                    if 'created_at' in doc and hasattr(doc['created_at'], 'isoformat'):
                        doc['created_at'] = doc['created_at'].isoformat()
                    palettes.append(doc)
            except Exception:
                palettes = []

    # If DB has no palettes or is disconnected, offer active session palette if present
    if not palettes and 'active_palette' in session:
        session_colors = session.get('active_palette', [])
        palettes.append({
            '_id': 'session_active',
            'name': 'Current Session Palette',
            'colors': [c.get('hex') for c in session_colors if c.get('hex')],
            'colors_detail': session_colors,
            'harmony_type': 'session',
            'shoe_name': 'Session',
            'created_by': 'current_user',
            'created_at': datetime.now(timezone.utc).isoformat()
        })

    return jsonify({"success": True, "palettes": palettes, "count": len(palettes)})

