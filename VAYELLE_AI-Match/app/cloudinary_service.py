"""
VAYELLE — Cloudinary API Service (Athoy Roy — Module 1)
Handles product image uploads and delivery optimizations for shoe silhouettes.
Uses the official Cloudinary Python SDK (cloudinary.uploader.upload, cloudinary.utils.cloudinary_url).

Features:
- Validates direct file uploads (extension, size <= 10MB, binary magic bytes).
- Robust SSRF protection for remote image URLs (DNS IPv4/IPv6 validation, redirect revalidation).
- Delivery optimization applying modern formats (f_auto), quality auto (q_auto), and responsive sizing (800x800).
- Automatic upload of preset shoe images so no local static paths are saved in MongoDB.
"""

import os
import io
import re
import hashlib
import socket
import ipaddress
import urllib.parse
import requests
import cloudinary
import cloudinary.api
import cloudinary.uploader
import cloudinary.utils
from config import Config

# Allowed image extensions for shoe catalog photos
ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}

# Allowed MIME types for uploaded/downloaded shoe photos
ALLOWED_MIME_TYPES = {'image/jpeg', 'image/jpg', 'image/png', 'image/webp'}

# Maximum allowed upload / download size (10 MB)
MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024

# Remote image download timeout (seconds)
DOWNLOAD_TIMEOUT_SECONDS = 10

# Maximum redirect hops allowed when fetching remote images
MAX_REDIRECT_HOPS = 5


def is_cloudinary_configured():
    """
    Checks whether all required Cloudinary credentials are set in the environment.
    Returns True if configured, False otherwise.
    """
    cloud_name = Config.CLOUDINARY_CLOUD_NAME
    api_key = Config.CLOUDINARY_API_KEY
    api_secret = Config.CLOUDINARY_API_SECRET
    
    return bool(cloud_name and api_key and api_secret)


def configure_cloudinary():
    """
    Configures the Cloudinary SDK using credentials from Config.
    Ensures secure HTTPS delivery URLs are generated.
    """
    if is_cloudinary_configured():
        cloudinary.config(
            cloud_name=Config.CLOUDINARY_CLOUD_NAME,
            api_key=Config.CLOUDINARY_API_KEY,
            api_secret=Config.CLOUDINARY_API_SECRET,
            secure=True
        )
        return True
    return False


def is_allowed_file(filename):
    """
    Validates that the file has an allowed image extension (png, jpg, jpeg, webp).
    """
    if not filename or '.' not in filename:
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    return ext in ALLOWED_IMAGE_EXTENSIONS


def detect_image_format(data_bytes):
    """
    Inspects binary magic bytes to determine if the data is a real JPEG, PNG, or WEBP image.
    Returns 'jpg', 'png', 'webp', or None if not a recognized valid image format.
    """
    if not data_bytes or len(data_bytes) < 3:
        return None
        
    # JPEG starts with FF D8 FF
    if len(data_bytes) >= 3 and data_bytes[:3] == b'\xff\xd8\xff':
        return 'jpg'
        
    # PNG starts with 89 50 4E 47 0D 0A 1A 0A
    if len(data_bytes) >= 8 and data_bytes[:8] == b'\x89PNG\r\n\x1a\n':
        return 'png'
        
    # WEBP starts with RIFF....WEBP
    if len(data_bytes) >= 12 and data_bytes[:4] == b'RIFF' and data_bytes[8:12] == b'WEBP':
        return 'webp'
        
    return None


def is_safe_public_ip(ip_str):
    """
    Validates whether an IP address is a safe, publicly routable address.
    Rejects IPv4 and IPv6:
    - Loopback (127.0.0.0/8, ::1)
    - Private networks (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, fc00::/7)
    - Link-local (169.254.0.0/16, fe80::/10)
    - Multicast & reserved ranges
    - Carrier-grade NAT (100.64.0.0/10)
    - Unspecified addresses (0.0.0.0, ::)
    """
    try:
        ip = ipaddress.ip_address(ip_str)
        
        # Check standard ipaddress flags (loopback, private, link-local, multicast, reserved, unspecified)
        if (ip.is_loopback or 
            ip.is_private or 
            ip.is_link_local or 
            ip.is_multicast or 
            ip.is_reserved or 
            ip.is_unspecified):
            return False
            
        # Additional IPv4 checks for non-routable/reserved ranges
        if isinstance(ip, ipaddress.IPv4Address):
            # Carrier-grade NAT (RFC 6598)
            if ip in ipaddress.IPv4Network('100.64.0.0/10'):
                return False
            # Current network
            if ip in ipaddress.IPv4Network('0.0.0.0/8'):
                return False
            # Benchmarking (RFC 2544)
            if ip in ipaddress.IPv4Network('198.18.0.0/15'):
                return False
            # Documentation / Test networks
            if (ip in ipaddress.IPv4Network('192.0.2.0/24') or
                ip in ipaddress.IPv4Network('198.51.100.0/24') or
                ip in ipaddress.IPv4Network('203.0.113.0/24')):
                return False
            # Future use / reserved class E
            if ip in ipaddress.IPv4Network('240.0.0.0/4'):
                return False

        return True
    except ValueError:
        return False


def validate_url_ssrf(url):
    """
    Validates a URL against Server-Side Request Forgery (SSRF).
    Checks:
    - Scheme is strictly http or https.
    - Hostname is present and does not resolve to internal, private, loopback, or cloud-metadata endpoints.
    - Resolves all IPv4 and IPv6 DNS entries and verifies that every resolved IP is public and safe.
    
    Returns:
        (True, None) if safe.
        (False, error_message) if unsafe.
    """
    if not url or not isinstance(url, str):
        return False, "Image URL cannot be empty."

    parsed = urllib.parse.urlparse(url)
    scheme = parsed.scheme.lower()
    if scheme not in ('http', 'https'):
        return False, f"Invalid URL scheme '{parsed.scheme}'. Only HTTP and HTTPS URLs are permitted."

    hostname = parsed.hostname
    if not hostname:
        return False, "Invalid URL: missing hostname."

    hostname_clean = hostname.lower()
    # Reject common internal hostnames
    if (hostname_clean in ('localhost', 'metadata.google.internal') or
        hostname_clean.endswith(('.localhost', '.local', '.internal', '.lan', '.localdomain'))):
        return False, f"Access to internal hostname '{hostname}' is blocked."

    # Resolve hostname to all IP addresses (IPv4 & IPv6)
    try:
        # socket.getaddrinfo returns list of 5-tuples: (family, type, proto, canonname, sockaddr)
        port = parsed.port or (443 if scheme == 'https' else 80)
        addr_info = socket.getaddrinfo(hostname, port)
    except socket.gaierror as e:
        return False, f"Could not resolve hostname '{hostname}': {str(e)}"
    except Exception as e:
        return False, f"DNS lookup failed for '{hostname}': {str(e)}"

    if not addr_info:
        return False, f"No IP addresses resolved for '{hostname}'."

    # Validate EVERY resolved IP address
    for entry in addr_info:
        sockaddr = entry[4]
        ip_str = sockaddr[0]
        if not is_safe_public_ip(ip_str):
            return False, f"Access blocked: URL resolves to private, loopback, or reserved IP address ({ip_str})."

    return True, None


def download_image_safely(url, max_size=MAX_IMAGE_SIZE_BYTES, timeout=DOWNLOAD_TIMEOUT_SECONDS, max_redirects=MAX_REDIRECT_HOPS):
    """
    Safely downloads an image from a remote URL with strict security validations:
    - Re-validates SSRF on every redirect destination.
    - Limits redirects to max_redirects hops.
    - Limits download size to max_size (default 10 MB).
    - Times out after timeout seconds.
    - Validates Content-Type header and binary magic bytes.
    
    Returns:
        (image_bytes, format, None) on success.
        (None, None, error_message) on failure.
    """
    current_url = url
    session = requests.Session()
    
    for hop in range(max_redirects + 1):
        # 1. SSRF check before requesting
        is_safe, err = validate_url_ssrf(current_url)
        if not is_safe:
            return None, None, f"Security check failed: {err}"
            
        try:
            # 2. Make request with allow_redirects=False to inspect every hop
            response = session.get(
                current_url,
                stream=True,
                timeout=timeout,
                allow_redirects=False,
                headers={'User-Agent': 'VayelleShoeCatalog/1.0 (Athoy-Module-1)'}
            )
        except requests.exceptions.Timeout:
            return None, None, f"Image download timed out after {timeout} seconds."
        except requests.exceptions.RequestException as e:
            return None, None, f"Failed to download image from URL: {str(e)}"

        # 3. Handle redirects manually to re-validate destination IP
        if response.status_code in (301, 302, 303, 307, 308):
            location = response.headers.get('Location')
            if not location:
                return None, None, "Redirect response received without a Location header."
            # Resolve relative redirect URLs against current URL
            current_url = urllib.parse.urljoin(current_url, location)
            continue

        # 4. Check for successful HTTP status
        if response.status_code != 200:
            return None, None, f"Remote server returned HTTP {response.status_code}."

        # 5. Check Content-Length header if provided
        content_length_header = response.headers.get('Content-Length')
        if content_length_header:
            try:
                content_length = int(content_length_header)
                if content_length > max_size:
                    return None, None, f"Image size ({content_length / (1024*1024):.1f} MB) exceeds maximum allowed limit of 10 MB."
            except ValueError:
                pass  # Ignore malformed header and rely on stream chunk limit

        # 6. Stream and accumulate bytes up to max_size limit
        data_buffer = bytearray()
        try:
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if chunk:
                    data_buffer.extend(chunk)
                    if len(data_buffer) > max_size:
                        return None, None, f"Image download exceeded maximum allowed limit of 10 MB."
        except requests.exceptions.RequestException as e:
            return None, None, f"Error streaming image data: {str(e)}"

        # 7. Check MIME / Content-Type
        content_type = response.headers.get('Content-Type', '').lower().split(';')[0].strip()
        if content_type and not content_type.startswith('image/'):
            return None, None, f"Remote URL returned non-image Content-Type: '{content_type}'."

        # 8. Check binary magic bytes
        image_bytes = bytes(data_buffer)
        detected_format = detect_image_format(image_bytes)
        if not detected_format:
            return None, None, "Downloaded file does not contain valid image content (must be JPG, PNG, or WEBP)."

        return image_bytes, detected_format, None

    return None, None, f"Image URL exceeded maximum allowed redirects ({max_redirects})."


def validate_uploaded_image(file_storage, max_size=MAX_IMAGE_SIZE_BYTES):
    """
    Validates a file uploaded directly via request.files.
    Checks:
    - Filename is present and has allowed extension.
    - File size does not exceed max_size (10 MB).
    - File is not empty (0 bytes).
    - File content magic bytes match a valid image (JPEG, PNG, WEBP).
    
    Returns:
        (True, None, format) on success.
        (False, error_message, None) on failure.
    """
    if not file_storage or not file_storage.filename:
        return False, "No file selected.", None

    if not is_allowed_file(file_storage.filename):
        return False, "Invalid file format. Allowed extensions are: JPG, JPEG, PNG, and WEBP.", None

    # Measure stream size
    file_storage.seek(0, os.SEEK_END)
    size = file_storage.tell()
    file_storage.seek(0)

    if size == 0:
        return False, "Uploaded file is empty (0 bytes).", None

    if size > max_size:
        return False, f"Uploaded file ({size / (1024*1024):.1f} MB) exceeds maximum allowed limit of 10 MB.", None

    # Check magic bytes from initial chunk
    header = file_storage.read(16)
    file_storage.seek(0)

    fmt = detect_image_format(header)
    if not fmt:
        return False, "Uploaded file content is not a valid JPG, PNG, or WEBP image.", None

    return True, None, fmt


def upload_shoe_image(file_obj, folder="vayelle/shoes"):
    """
    Uploads a shoe product image to Cloudinary and generates an optimized CDN delivery URL.
    
    Parameters:
        file_obj: A file-like object, BytesIO, or physical file path.
        folder: Cloudinary asset folder (default: 'vayelle/shoes').
        
    Returns:
        (optimized_delivery_url, None) on success.
        (None, error_message) on failure.
    """
    # 1. Verify credentials
    if not is_cloudinary_configured():
        return None, "Cloudinary credentials not configured in environment variables (CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET)."

    # 2. Configure SDK
    configure_cloudinary()

    # 3. Perform upload with transformation preset
    try:
        response = cloudinary.uploader.upload(
            file_obj,
            folder=folder,
            resource_type="image",
            use_filename=True,
            unique_filename=True,
            transformation=[
                {"quality": "auto", "fetch_format": "auto"}
            ]
        )

        public_id = response.get("public_id")
        version = response.get("version")
        format_ext = response.get("format")

        # 4. Generate Cloudinary optimized delivery URL (f_auto, q_auto, max 800x800)
        try:
            optimized_url, _ = cloudinary.utils.cloudinary_url(
                public_id,
                version=version,
                format=format_ext,
                secure=True,
                quality="auto",
                fetch_format="auto",
                width=800,
                height=800,
                crop="limit"
            )
            return optimized_url, None
        except Exception:
            # Fallback to direct secure_url from upload response
            secure_url = response.get("secure_url")
            if secure_url:
                return secure_url, None
            return None, "Cloudinary upload response did not include a secure delivery URL."

    except Exception as e:
        return None, f"Cloudinary upload failed: {str(e)}"


def upload_shoe_from_url(image_url, folder="vayelle/shoes"):
    """
    Safely downloads a remote image (with SSRF protection, size limits, and format verification)
    and uploads it to Cloudinary.
    
    Returns:
        (optimized_delivery_url, None) on success.
        (None, error_message) on failure.
    """
    # 1. Safe download with strict SSRF validation
    image_bytes, fmt, download_err = download_image_safely(image_url)
    if download_err:
        return None, download_err

    # 2. Upload byte stream to Cloudinary
    image_io = io.BytesIO(image_bytes)
    return upload_shoe_image(image_io, folder=folder)


def upload_preset_to_cloudinary(preset_path, app_root, folder="vayelle/shoes"):
    """
    Uploads a local preset image file (e.g. /static/images/shoe-black-runner.jpg) to Cloudinary
    so that newly created shoe records always store a Cloudinary CDN URL instead of a local static path.
    
    Returns:
        (optimized_delivery_url, None) on success.
        (None, error_message) on failure.
    """
    # Extract filename safely
    filename = os.path.basename(preset_path.strip())
    if not filename or not is_allowed_file(filename):
        return None, f"Invalid preset image filename: {filename}"

    # Resolve local physical path
    local_path = os.path.join(app_root, 'static', 'images', filename)
    if not os.path.isfile(local_path):
        return None, f"Preset image file not found on disk: {filename}"

    # Upload local file to Cloudinary
    return upload_shoe_image(local_path, folder=folder)


# ── 3D GLB Model Upload Support ─────────────────────────────────────────────
MAX_MODEL_SIZE_BYTES = getattr(Config, 'MAX_CONTENT_LENGTH', 100 * 1024 * 1024)
DEFAULT_MODEL_FOLDER = "vayelle/models/shoes"
DEFAULT_PREVIEW_FOLDER = "vayelle/models/previews"


def calculate_file_sha256(file_path):
    """Calculate the SHA-256 hex digest of a local file."""
    hasher = hashlib.sha256()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            hasher.update(chunk)
    return hasher.hexdigest()


def validate_glb_file(file_path, max_size=MAX_MODEL_SIZE_BYTES):
    """
    Validate a local .glb 3D model file before uploading to Cloudinary.

    Checks:
    - File exists and is a regular file.
    - Extension is .glb.
    - File is not empty and within max_size.
    - Binary header begins with the 'glTF' magic bytes (0x46546C67).

    Returns:
        (True, None, {'bytes': size, 'sha256': sha256, 'original_filename': filename}) on success.
        (False, error_message, None) on failure.
    """
    if not file_path or not isinstance(file_path, str):
        return False, "Model file path cannot be empty.", None

    if not os.path.isfile(file_path):
        return False, f"Model file not found on disk: {file_path}", None

    filename = os.path.basename(file_path)
    if not filename.lower().endswith('.glb'):
        return False, f"Invalid model format for '{filename}'. Only .glb files are permitted.", None

    size = os.path.getsize(file_path)
    if size == 0:
        return False, f"Model file is empty (0 bytes): {filename}", None

    if size > max_size:
        return False, (
            f"Model file '{filename}' ({size / (1024 * 1024):.2f} MB) "
            f"exceeds maximum allowed limit of {max_size / (1024 * 1024):.0f} MB."
        ), None

    with open(file_path, 'rb') as f:
        header = f.read(12)

    if len(header) < 12 or header[:4] != b'glTF':
        return False, f"File '{filename}' does not have a valid GLB binary header ('glTF').", None

    sha256 = calculate_file_sha256(file_path)
    return True, None, {
        'bytes': size,
        'sha256': sha256,
        'original_filename': filename,
    }


def build_model_public_id(model_config_id, sha256, folder=DEFAULT_MODEL_FOLDER):
    """Build a deterministic Cloudinary public_id for a GLB model without a .glb suffix."""
    clean_id = (model_config_id or 'model').strip()
    clean_folder = (folder or DEFAULT_MODEL_FOLDER).strip('/')
    return f"{clean_folder}/{clean_id}_{sha256[:12]}"


def _format_model_response(response, model_config_id, meta, reused=False):
    """Normalize a Cloudinary upload or resource response into VAYELLE model metadata."""
    secure_url = response.get("secure_url")
    fmt = (response.get("format") or "").lower()
    resource_type = response.get("resource_type") or "image"

    if not secure_url:
        return None, "Cloudinary response did not include a secure_url."

    is_glb = fmt == "glb" or secure_url.lower().split('?', 1)[0].endswith(".glb")
    if not is_glb:
        return None, f"Uploaded Cloudinary asset is not a GLB model (format='{fmt}')."

    return {
        "secure_url": secure_url,
        "public_id": response.get("public_id"),
        "asset_id": response.get("asset_id"),
        "version": response.get("version"),
        "format": fmt or "glb",
        "bytes": response.get("bytes") if response.get("bytes") is not None else meta["bytes"],
        "resource_type": resource_type,
        "etag": response.get("etag"),
        "sha256": meta["sha256"],
        "original_filename": meta["original_filename"],
        "model_config_id": model_config_id,
        "reused": reused,
    }, None


def upload_shoe_model(
    file_path,
    model_config_id,
    folder=DEFAULT_MODEL_FOLDER,
    max_size=MAX_MODEL_SIZE_BYTES,
    check_existing=True,
):
    """
    Validate and upload a .glb 3D shoe model to Cloudinary as an untransformed
    'image' resource under 'vayelle/models/shoes'.

    Idempotent: checks whether the deterministic public_id
    ('<folder>/<model_config_id>_<sha256_prefix>') already exists in Cloudinary
    and reuses its existing secure_url if present.

    Returns:
        (model_metadata_dict, None) on success.
        (None, error_message) on failure.
    """
    is_valid, err, meta = validate_glb_file(file_path, max_size=max_size)
    if not is_valid:
        return None, err

    if not is_cloudinary_configured():
        return None, (
            "Cloudinary credentials not configured in environment variables "
            "(CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET)."
        )

    configure_cloudinary()
    public_id = build_model_public_id(model_config_id, meta["sha256"], folder=folder)

    if check_existing:
        try:
            existing = cloudinary.api.resource(public_id, resource_type="image")
            if existing and existing.get("secure_url"):
                existing_bytes = existing.get("bytes")
                if existing_bytes is None or existing_bytes == meta["bytes"]:
                    return _format_model_response(existing, model_config_id, meta, reused=True)
        except cloudinary.api.NotFound:
            pass
        except Exception:
            # Proceed to upload if existence lookup fails transiently
            pass

    try:
        response = cloudinary.uploader.upload(
            file_path,
            public_id=public_id,
            resource_type="image",
            overwrite=False,
            unique_filename=False,
            use_filename=False,
        )
        return _format_model_response(response, model_config_id, meta, reused=False)
    except Exception as e:
        return None, f"Cloudinary GLB upload failed for '{model_config_id}': {str(e)}"


def upload_shoe_model_preview(image_bytes, preview_prefix, view_key, folder=DEFAULT_PREVIEW_FOLDER):
    """
    Upload one of the six generated PNG model preview images to Cloudinary
    under `vayelle/models/previews`.

    Returns:
        (metadata_dict, None) on success.
        (None, error_message) on failure.
    """
    if not image_bytes:
        return None, f"Preview image '{view_key}' is empty."

    if not is_cloudinary_configured():
        return None, "Cloudinary credentials not configured in environment variables."

    configure_cloudinary()
    clean_folder = (folder or DEFAULT_PREVIEW_FOLDER).strip('/')
    sha_prefix = hashlib.sha256(image_bytes).hexdigest()[:12]
    public_id = f"{clean_folder}/{preview_prefix}_{view_key}_{sha_prefix}"

    try:
        existing = cloudinary.api.resource(public_id, resource_type="image")
        if existing and existing.get("secure_url"):
            return {
                "secure_url": existing["secure_url"],
                "public_id": existing.get("public_id", public_id),
                "asset_id": existing.get("asset_id"),
                "version": existing.get("version"),
                "bytes": existing.get("bytes", len(image_bytes)),
                "format": existing.get("format", "png"),
                "reused": True,
            }, None
    except cloudinary.api.NotFound:
        pass
    except Exception:
        pass

    try:
        response = cloudinary.uploader.upload(
            io.BytesIO(image_bytes),
            public_id=public_id,
            resource_type="image",
            overwrite=False,
            unique_filename=False,
            use_filename=False,
        )
        secure_url = response.get("secure_url")
        if not secure_url:
            return None, f"Cloudinary did not return a secure_url for preview '{view_key}'."
        return {
            "secure_url": secure_url,
            "public_id": response.get("public_id", public_id),
            "asset_id": response.get("asset_id"),
            "version": response.get("version"),
            "bytes": response.get("bytes", len(image_bytes)),
            "format": response.get("format", "png"),
            "reused": False,
        }, None
    except Exception as e:
        return None, f"Cloudinary preview upload failed for '{view_key}': {str(e)}"


def delete_cloudinary_asset(public_id, resource_type="image"):
    """
    Best-effort deletion of a newly uploaded Cloudinary asset for rollback
    when a multi-step upload or database insert fails.
    """
    if not public_id or not is_cloudinary_configured():
        return False
    configure_cloudinary()
    try:
        cloudinary.uploader.destroy(public_id, resource_type=resource_type, invalidate=True)
        return True
    except Exception:
        return False


# ── Decoration Asset Upload Support ─────────────────────────────────────────
DEFAULT_DECORATION_FOLDER = "vayelle/decorations"
ALLOWED_DECORATION_EXTENSIONS = {'.png', '.svg', '.jpg', '.jpeg', '.webp'}


def build_decoration_public_id(asset_id, folder=DEFAULT_DECORATION_FOLDER):
    """Build a deterministic Cloudinary public_id for a studio decoration asset."""
    safe_id = re.sub(r'[^a-zA-Z0-9_-]+', '-', str(asset_id or 'deco').strip().lower()).strip('-') or 'deco'
    clean_folder = (folder or DEFAULT_DECORATION_FOLDER).strip('/')
    return f"{clean_folder}/{safe_id}"


def upload_decoration_asset(file_path, asset_id, folder=DEFAULT_DECORATION_FOLDER):
    """
    Upload a local decoration asset (SVG/PNG/JPG/WEBP) to Cloudinary under
    `vayelle/decorations` using a stable public_id. Checks Cloudinary first so
    existing assets are reused instead of duplicated.

    Returns:
        (metadata_dict, None) on success.
        (None, error_message) on failure.
    """
    if not file_path or not os.path.isfile(file_path):
        return None, f"Decoration file not found on disk: {file_path}"

    ext = os.path.splitext(file_path)[1].lower()
    if ext not in ALLOWED_DECORATION_EXTENSIONS:
        return None, f"Unsupported decoration file extension '{ext}' for '{asset_id}'."

    if os.path.getsize(file_path) == 0:
        return None, f"Decoration file is empty (0 bytes): {file_path}"

    if not is_cloudinary_configured():
        return None, "Cloudinary credentials not configured in environment variables."

    configure_cloudinary()
    public_id = build_decoration_public_id(asset_id, folder=folder)

    try:
        existing = cloudinary.api.resource(public_id, resource_type="image")
        if existing and existing.get("secure_url"):
            return {
                "public_id": existing.get("public_id", public_id),
                "secure_url": existing["secure_url"],
                "format": existing.get("format", ext.lstrip('.')),
                "bytes": existing.get("bytes", os.path.getsize(file_path)),
                "width": existing.get("width"),
                "height": existing.get("height"),
                "version": existing.get("version"),
                "asset_id": asset_id,
                "reused": True,
            }, None
    except cloudinary.api.NotFound:
        pass
    except Exception:
        pass

    try:
        response = cloudinary.uploader.upload(
            file_path,
            public_id=public_id,
            resource_type="image",
            overwrite=False,
            unique_filename=False,
            use_filename=False,
        )
        secure_url = response.get("secure_url")
        if not secure_url:
            return None, f"Cloudinary did not return a secure_url for decoration '{asset_id}'."
        return {
            "public_id": response.get("public_id", public_id),
            "secure_url": secure_url,
            "format": response.get("format", ext.lstrip('.')),
            "bytes": response.get("bytes", os.path.getsize(file_path)),
            "width": response.get("width"),
            "height": response.get("height"),
            "version": response.get("version"),
            "asset_id": asset_id,
            "reused": False,
        }, None
    except Exception as e:
        return None, f"Cloudinary decoration upload failed for '{asset_id}': {str(e)}"


# ── Custom Design Thumbnail Upload Support ──────────────────────────────────
DEFAULT_DESIGN_THUMBNAIL_FOLDER = "vayelle/design_thumbnails"


def upload_design_thumbnail(image_bytes, design_hint="design", folder=DEFAULT_DESIGN_THUMBNAIL_FOLDER):
    """
    Upload a customer's customized shoe design thumbnail (PNG/JPG/WEBP) to
    Cloudinary under `vayelle/design_thumbnails`. Uses a deterministic public_id
    based on design_hint + SHA-256 prefix to deduplicate identical thumbnails.

    Returns:
        (metadata_dict, None) on success.
        (None, error_message) on failure.
    """
    if not image_bytes:
        return None, "Design thumbnail image is empty."

    fmt = detect_image_format(image_bytes)
    if not fmt:
        return None, "Design thumbnail must be a valid PNG, JPEG, or WEBP image."

    if not is_cloudinary_configured():
        return None, "Cloudinary credentials not configured in environment variables."

    configure_cloudinary()
    clean_folder = (folder or DEFAULT_DESIGN_THUMBNAIL_FOLDER).strip('/')
    safe_hint = re.sub(r'[^a-zA-Z0-9_-]+', '-', str(design_hint or 'design').strip().lower()).strip('-')[:32] or 'design'
    sha_prefix = hashlib.sha256(image_bytes).hexdigest()[:12]
    public_id = f"{clean_folder}/{safe_hint}_{sha_prefix}"

    try:
        response = cloudinary.uploader.upload(
            io.BytesIO(image_bytes),
            public_id=public_id,
            resource_type="image",
            overwrite=False,
            unique_filename=False,
            use_filename=False,
        )
        secure_url = response.get("secure_url")
        if not secure_url:
            return None, "Cloudinary did not return a secure_url for design thumbnail."
        return {
            "secure_url": secure_url,
            "public_id": response.get("public_id", public_id),
            "asset_id": response.get("asset_id"),
            "version": response.get("version"),
            "bytes": response.get("bytes", len(image_bytes)),
            "format": response.get("format", fmt),
        }, None
    except Exception as e:
        return None, f"Cloudinary design thumbnail upload failed: {str(e)}"



