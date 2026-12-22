import os
import re
import io
import json
import uuid
import unicodedata
import base64
from pathlib import Path
from datetime import datetime

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from supabase import create_client

# =========================
# CONFIGURATION
# =========================
st.set_page_config(
    page_title="CloudSpace",
    page_icon="☁️",
    layout="wide",
    initial_sidebar_state="expanded",
)

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "user_data"
BUCKET_NAME = "cloudspace-files"
DATA_DIR.mkdir(exist_ok=True)
load_dotenv(BASE_DIR / ".env")

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
APP_URL = os.getenv("APP_URL", "http://localhost:8501").rstrip("/")

if not SUPABASE_URL or not SUPABASE_KEY:
    st.error("Supabase settings are missing. Please check your .env file.")
    st.stop()

try:
    if "supabase_client" not in st.session_state:
        st.session_state.supabase_client = create_client(
            SUPABASE_URL, SUPABASE_KEY
        )
    supabase = st.session_state.supabase_client
except Exception as exc:
    st.error("Could not connect to Supabase.")
    st.code(str(exc))
    st.stop()

# =========================
# DESIGN (Gray + Purple + Navy)
# =========================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

* { font-family: 'Inter', sans-serif; }

.stApp {
    background: #E8E8ED;
    color: #29263B;
}

header[data-testid="stHeader"] {
    background: transparent;
}

.block-container {
    padding: 2rem 3rem;
    max-width: 1450px;
}

section[data-testid="stSidebar"] {
    background: #142B50;
}

section[data-testid="stSidebar"] * {
    color: #FFFFFF !important;
}

section[data-testid="stSidebar"] button {
    background: transparent;
    border: 1px solid #34496B;
    border-radius: 10px;
    text-align: left;
}

section[data-testid="stSidebar"] button:hover {
    background: #7056C9;
    border-color: #7056C9;
}

h1, h2, h3 {
    color: #29263B !important;
    font-weight: 800 !important;
}

p, label, span {
    color: #29263B;
}

div[data-testid="stMetric"] {
    background: #FFFFFF;
    border: 1px solid #D7D7E0;
    padding: 22px;
    border-radius: 16px;
}

div[data-testid="stMetric"] label {
    color: #777486 !important;
}

div[data-testid="stMetric"] [data-testid="stMetricValue"] {
    color: #7056C9 !important;
}

.stButton > button,
.stFormSubmitButton > button,
.stDownloadButton > button {
    background-color: #7056C9 !important;
    color: #FFFFFF !important;
    border: 1px solid #7056C9 !important;
    border-radius: 10px !important;
    font-weight: 700 !important;
}

.stButton > button *,
.stFormSubmitButton > button *,
.stDownloadButton > button * {
    color: #FFFFFF !important;
}

.stButton > button:hover,
.stFormSubmitButton > button:hover,
.stDownloadButton > button:hover {
    background-color: #142B50 !important;
    border-color: #142B50 !important;
}

.stTextInput input,
.stTextArea textarea {
    background: #FFFFFF !important;
    color: #29263B !important;
    border-radius: 9px !important;
    border: 1px solid #C9C8D5 !important;
}

.stTabs [data-baseweb="tab"] {
    color: #29263B !important;
}

.stTabs [aria-selected="true"] {
    border-bottom-color: #7056C9 !important;
}

div[data-testid="stFileUploader"] {
    background: #FFFFFF;
    border: 2px dashed #7056C9;
    border-radius: 16px;
    padding: 15px;
}

hr {
    border-color: #D7D7E0;
}

.small-text {
    color: #777486;
    font-size: 13px;
}
</style>
""", unsafe_allow_html=True)

# =========================
# SESSION STATE
# =========================
for key, default in {
    "user_id": None,
    "user_email": None,
    "page": "Dashboard",
    "access_token": None,
    "refresh_token": None,
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

if st.session_state.access_token and st.session_state.refresh_token:
    try:
        supabase.auth.set_session(
            st.session_state.access_token,
            st.session_state.refresh_token,
        )
    except Exception:
        st.session_state.user_id = None
        st.session_state.user_email = None
        st.session_state.access_token = None
        st.session_state.refresh_token = None

# =========================
# METADATA + HELPERS
# =========================
def metadata_file(user_id):
    user_dir = DATA_DIR / user_id
    user_dir.mkdir(parents=True, exist_ok=True)
    return user_dir / "metadata.json"


def load_metadata(user_id):
    path = metadata_file(user_id)
    try:
        return (
            json.loads(path.read_text(encoding="utf-8"))
            if path.exists() else {}
        )
    except Exception:
        return {}


def save_metadata(user_id, metadata):
    metadata_file(user_id).write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def format_size(size):
    size = int(size or 0)
    if size < 1024:
        return f"{size} B"
    if size < 1024 ** 2:
        return f"{size / 1024:.1f} KB"
    if size < 1024 ** 3:
        return f"{size / (1024 ** 2):.1f} MB"
    return f"{size / (1024 ** 3):.2f} GB"


def object_filename(original_name):
    original_name = Path(original_name).name
    suffix = Path(original_name).suffix.lower()
    stem = Path(original_name).stem

    ascii_stem = unicodedata.normalize(
        "NFKD", stem
    ).encode("ascii", "ignore").decode("ascii")

    ascii_stem = re.sub(
        r"[^A-Za-z0-9_-]+", "_", ascii_stem
    ).strip("_-")

    ascii_stem = (ascii_stem[:55] or "file")

    safe_suffix = (
        suffix
        if re.fullmatch(r"\.[A-Za-z0-9]{1,12}", suffix or "")
        else ""
    )

    return f"{ascii_stem}_{uuid.uuid4().hex[:12]}{safe_suffix}"


def user_folder(user_id, folder="uploads"):
    return f"{user_id}/{folder}"


def storage_names(user_id, folder):
    response = supabase.storage.from_(BUCKET_NAME).list(
        user_folder(user_id, folder)
    )

    names = []

    for entry in response or []:
        name = (
            entry.get("name")
            if isinstance(entry, dict)
            else getattr(entry, "name", None)
        )

        if name and name not in (".", ".."):
            names.append(name)

    return names


def storage_list(user_id, folder="uploads"):
    response = supabase.storage.from_(BUCKET_NAME).list(
        user_folder(user_id, folder)
    )

    results = []
    metadata = load_metadata(user_id)

    for entry in response or []:
        name = (
            entry.get("name")
            if isinstance(entry, dict)
            else getattr(entry, "name", None)
        )

        if not name or name in (".", ".."):
            continue

        item_meta = (
            entry.get("metadata", {})
            if isinstance(entry, dict)
            else getattr(entry, "metadata", {})
        )

        item_meta = item_meta or {}

        if not item_meta and not (
            entry.get("id")
            if isinstance(entry, dict)
            else getattr(entry, "id", None)
        ):
            continue

        path = f"{user_folder(user_id, folder)}/{name}"
        saved = metadata.get(path, {})

        created = (
            entry.get("created_at", "")
            if isinstance(entry, dict)
            else getattr(entry, "created_at", "")
        )

        results.append({
            "name": name,
            "path": path,
            "display_name": saved.get("original_name", name),
            "size": int(item_meta.get("size") or 0)
            if isinstance(item_meta, dict) else 0,
            "created_at": created or saved.get("uploaded", ""),
        })

    return results


def upload_files(user_id, uploaded_files):
    metadata = load_metadata(user_id)
    uploaded_count = 0

    for uploaded in uploaded_files:
        original_name = Path(uploaded.name).name
        stored_name = object_filename(original_name)

        path = (
            f"{user_folder(user_id, 'uploads')}/{stored_name}"
        )

        try:
            supabase.storage.from_(BUCKET_NAME).upload(
                path=path,
                file=uploaded.getvalue(),
                file_options={
                    "content-type": uploaded.type
                    or "application/octet-stream",
                    "upsert": "false",
                },
            )

            metadata[path] = {
                "original_name": original_name,
                "favorite": False,
                "uploaded": datetime.now().strftime(
                    "%Y-%m-%d %H:%M"
                ),
            }

            uploaded_count += 1

        except Exception as exc:
            st.error(f"Upload failed for {original_name}: {exc}")

    save_metadata(user_id, metadata)
    return uploaded_count


def download_file(path):
    return supabase.storage.from_(BUCKET_NAME).download(path)


def decode_text_bytes(raw_bytes):
    for encoding in (
        "utf-8-sig", "utf-8", "cp1256", "cp1252", "latin-1"
    ):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue

    return raw_bytes.decode("utf-8", errors="replace")


def file_extension(filename):
    return Path(filename).suffix.lower().lstrip(".") or "no extension"


# =========================
# RENAME FEATURE
# =========================
def rename_display_name(user_id, path, current_name, new_name):
    new_name = Path(new_name.strip()).name

    if not new_name or new_name in (".", ".."):
        raise ValueError("Please enter a valid filename.")

    if len(new_name) > 180:
        raise ValueError("The filename is too long.")

    if new_name == current_name:
        return False

    metadata = load_metadata(user_id)

    item_metadata = metadata.get(path, {})
    item_metadata["original_name"] = new_name
    metadata[path] = item_metadata

    save_metadata(user_id, metadata)
    return True


# =========================
# MOVE / DELETE
# =========================
def move_file(user_id, filename, source_folder, target_folder):
    storage = supabase.storage.from_(BUCKET_NAME)

    source = (
        f"{user_folder(user_id, source_folder)}/{filename}"
    )
    target = (
        f"{user_folder(user_id, target_folder)}/{filename}"
    )

    source_names = storage_names(user_id, source_folder)

    if filename not in source_names:
        raise FileNotFoundError(
            "The file was not found in its original folder."
        )

    target_names = storage_names(user_id, target_folder)

    if filename in target_names:
        raise FileExistsError(
            "A file with this name already exists in the destination folder."
        )

    move_error = None

    try:
        storage.move(source, target)
    except Exception as exc:
        move_error = exc

    source_after = storage_names(user_id, source_folder)
    target_after = storage_names(user_id, target_folder)

    moved = (
        filename in target_after
        and filename not in source_after
    )

    if not moved:
        if filename not in source_after:
            raise RuntimeError(
                "The file disappeared from its original folder, "
                "but was not found in the destination."
            )

        try:
            file_bytes = storage.download(source)

            storage.upload(
                path=target,
                file=file_bytes,
                file_options={
                    "content-type": "application/octet-stream",
                    "upsert": "false",
                },
            )

            if filename not in storage_names(
                user_id, target_folder
            ):
                raise RuntimeError(
                    "The destination upload could not be verified."
                )

            storage.remove([source])

            if filename in storage_names(
                user_id, source_folder
            ):
                raise RuntimeError(
                    "The copy succeeded, but the original could not be removed."
                )

        except Exception as fallback_error:
            detail = (
                f"Move endpoint: {move_error}. "
                if move_error else ""
            )

            raise RuntimeError(
                f"{detail}Fallback move failed: {fallback_error}"
            ) from fallback_error

    metadata = load_metadata(user_id)

    if source in metadata:
        metadata[target] = metadata.pop(source)

    save_metadata(user_id, metadata)


def permanently_delete(user_id, filename):
    path = (
        f"{user_folder(user_id, 'trash')}/{filename}"
    )

    supabase.storage.from_(BUCKET_NAME).remove([path])

    metadata = load_metadata(user_id)
    metadata.pop(path, None)
    save_metadata(user_id, metadata)


# =========================
# AUTHENTICATION
# =========================
def save_auth_session(response):
    session = getattr(response, "session", None)
    user = getattr(response, "user", None)

    if session and user:
        st.session_state.user_id = user.id
        st.session_state.user_email = user.email
        st.session_state.access_token = session.access_token
        st.session_state.refresh_token = session.refresh_token
        return True

    return False


def authentication_screen():
    st.markdown("<br><br>", unsafe_allow_html=True)

    _, center, _ = st.columns([1, 1.5, 1])

    with center:
        st.markdown("""
        <div style="text-align:center;">
            <h1 style="font-size:48px;">☁ CloudSpace</h1>
            <p style="color:#777486;">
                Your personal file management space
            </p>
        </div>
        """, unsafe_allow_html=True)

        login_tab, signup_tab = st.tabs(
            ["Login", "Create Account"]
        )

        with login_tab:
            st.subheader("Welcome Back")

            with st.form("login_form"):
                email = st.text_input(
                    "Email address", key="login_email"
                )

                password = st.text_input(
                    "Password",
                    type="password",
                    key="login_password",
                )

                submitted = st.form_submit_button(
                    "Login", use_container_width=True
                )

            if submitted:
                try:
                    response = supabase.auth.sign_in_with_password({
                        "email": email.strip(),
                        "password": password,
                    })

                    if save_auth_session(response):
                        st.rerun()

                    st.error(
                        "Login did not return a session. "
                        "Confirm your email first if this is a new account."
                    )

                except Exception as exc:
                    st.error(
                        "Login failed. If this is a new account, "
                        "confirm your email first."
                    )
                    st.caption(str(exc))

        with signup_tab:
            st.subheader("Create Your Account")

            with st.form("signup_form"):
                email = st.text_input(
                    "Email address", key="signup_email"
                )

                password = st.text_input(
                    "Create password",
                    type="password",
                    key="signup_password",
                )

                confirm = st.text_input(
                    "Confirm password",
                    type="password",
                    key="signup_confirm",
                )

                submitted = st.form_submit_button(
                    "Create Account", use_container_width=True
                )

            if submitted:
                if not email.strip() or not password:
                    st.error("Please complete all fields.")

                elif password != confirm:
                    st.error("Passwords do not match.")

                elif len(password) < 8:
                    st.error(
                        "Use a password with at least 8 characters."
                    )

                else:
                    try:
                        response = supabase.auth.sign_up({
                            "email": email.strip(),
                            "password": password,
                            "options": {
                                "email_redirect_to": APP_URL
                            },
                        })

                        if save_auth_session(response):
                            st.success(
                                "Account created and signed in successfully."
                            )
                            st.rerun()

                        else:
                            st.success(
                                "Account created. Check your inbox "
                                "and spam folder for the confirmation email."
                            )

                    except Exception as exc:
                        st.error(
                            f"Account creation failed: {exc}"
                        )


# =========================
# MAIN APPLICATION
# =========================
if not st.session_state.user_id:
    authentication_screen()
    st.stop()

user_id = st.session_state.user_id
user_email = st.session_state.user_email or "User"
metadata = load_metadata(user_id)


# =========================
# SIDEBAR
# =========================
with st.sidebar:
    st.markdown("""
    <div style="padding:20px 5px;">
        <h2 style="color:#FFFFFF !important;">☁ CloudSpace</h2>
        <p style="color:#D8D8E8 !important;">
            File Management System
        </p>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("---")
    st.caption("MAIN MENU")

    for page_name in [
        "Dashboard", "My Files", "Favorites", "Trash"
    ]:
        if st.button(
            page_name,
            key=f"nav_{page_name}",
            use_container_width=True,
        ):
            st.session_state.page = page_name
            st.rerun()

    st.markdown("---")
    st.caption(f"Signed in as {user_email}")

    if st.button("Sign Out", use_container_width=True):
        try:
            supabase.auth.sign_out()
        except Exception:
            pass

        for key in [
            "user_id", "user_email",
            "access_token", "refresh_token"
        ]:
            st.session_state[key] = None

        st.rerun()


page = st.session_state.page

st.markdown(
    f"<p class='small-text'>CLOUDSPACE / {page.upper()}</p>",
    unsafe_allow_html=True,
)


# =========================
# PAGES
# =========================
try:
    files = storage_list(user_id, "uploads")
    trash_files = storage_list(user_id, "trash")
    metadata = load_metadata(user_id)

    # =========================
    # DASHBOARD
    # =========================
    if page == "Dashboard":
        st.title("Dashboard")
        st.write(
            "Welcome to your personal file management space."
        )

        total_size = sum(
            item["size"] for item in files
        )

        favorites_count = sum(
            1 for item in files
            if metadata.get(item["path"], {}).get(
                "favorite", False
            )
        )

        extension_counts = {}

        for item in files:
            ext = file_extension(
                item["display_name"]
            ).upper()

            extension_counts[ext] = (
                extension_counts.get(ext, 0) + 1
            )

        largest_file = max(
            files,
            key=lambda item: item["size"],
            default=None,
        )

        a, b, c, d = st.columns(4)

        a.metric("Total Files", len(files))
        b.metric("Storage Used", format_size(total_size))
        c.metric("Favorites", favorites_count)
        d.metric("In Trash", len(trash_files))

        st.markdown("### Storage Overview")

        st.markdown("#### File Insights")

        left, right = st.columns(2)

        with left:
            st.metric(
                "Different File Types",
                len(extension_counts),
            )

        with right:
            st.metric(
                "Largest File",
                largest_file["display_name"]
                if largest_file else "—",
            )

            if largest_file:
                st.caption(
                    f"Size: {format_size(largest_file['size'])}"
                )

        st.markdown("### Upload New Files")

        uploaded = st.file_uploader(
            "Choose files to upload",
            accept_multiple_files=True,
            key="dashboard_upload",
        )

        if uploaded and st.button(
            "Upload Files",
            key="dashboard_upload_button",
        ):
            count = upload_files(user_id, uploaded)

            if count:
                st.success(
                    f"{count} file(s) uploaded to cloud storage."
                )
                st.rerun()

        st.markdown("### Recent Files")

        recent_files = sorted(
            files,
            key=lambda item: item["created_at"] or "",
            reverse=True,
        )[:5]

        if not recent_files:
            st.info("No files uploaded yet.")

        for item in recent_files:
            col1, col2, col3 = st.columns([4, 2, 1])

            with col1:
                st.write(
                    f"📄 **{item['display_name']}**"
                )

            with col2:
                st.caption(format_size(item["size"]))

            with col3:
                st.download_button(
                    "Download",
                    download_file(item["path"]),
                    file_name=item["display_name"],
                    key=f"recent_{item['name']}",
                )

    # =========================
    # MY FILES
    # =========================
    elif page == "My Files":
        st.title("My Files")
        st.write(
            "Manage, organize and download your files."
        )

        uploaded = st.file_uploader(
            "Upload files",
            accept_multiple_files=True,
            key="myfiles_upload",
        )

        if uploaded and st.button("Upload to My Files"):
            count = upload_files(user_id, uploaded)

            if count:
                st.success(
                    f"{count} file(s) uploaded to cloud storage."
                )
                st.rerun()

        files = storage_list(user_id, "uploads")

        search_col, type_col, sort_col = st.columns(
            [2, 1, 1]
        )

        with search_col:
            search = st.text_input(
                "Search files",
                placeholder="Search by filename...",
            )

        with type_col:
            extensions = sorted({
                file_extension(
                    item["display_name"]
                ).upper()
                for item in files
            })

            selected_type = st.selectbox(
                "File type",
                ["All types"] + extensions,
            )

        with sort_col:
            sort = st.selectbox(
                "Sort by",
                [
                    "Newest",
                    "Oldest",
                    "Name (A–Z)",
                    "Name (Z–A)",
                    "Largest",
                    "Smallest",
                ],
            )

        if sort == "Oldest":
            files.sort(
                key=lambda item: item["created_at"] or ""
            )

        elif sort == "Name (A–Z)":
            files.sort(
                key=lambda item: item["display_name"].lower()
            )

        elif sort == "Name (Z–A)":
            files.sort(
                key=lambda item: item["display_name"].lower(),
                reverse=True,
            )

        elif sort == "Largest":
            files.sort(
                key=lambda item: item["size"],
                reverse=True,
            )

        elif sort == "Smallest":
            files.sort(
                key=lambda item: item["size"]
            )

        if search:
            files = [
                item for item in files
                if search.lower()
                in item["display_name"].lower()
            ]

        if selected_type != "All types":
            files = [
                item for item in files
                if file_extension(
                    item["display_name"]
                ).upper() == selected_type
            ]

        st.caption(f"{len(files)} file(s) found")

        if not files:
            st.info(
                "No files match your search or filter."
            )

        for item in files:
            col1, col2, col3, col4 = st.columns(
                [4, 1.5, 1.2, 1.2]
            )

            with col1:
                st.write(
                    f"📄 **{item['display_name']}**"
                )
                st.caption(
                    f"{format_size(item['size'])} · "
                    f"{file_extension(item['display_name']).upper()}"
                )

            with col2:
                st.download_button(
                    "Download",
                    download_file(item["path"]),
                    file_name=item["display_name"],
                    key=f"download_{item['name']}",
                )

            with col3:
                is_favorite = metadata.get(
                    item["path"], {}
                ).get("favorite", False)

                if st.button(
                    "★ Favorite"
                    if not is_favorite else "★ Saved",
                    key=f"favorite_{item['name']}",
                ):
                    metadata.setdefault(
                        item["path"], {}
                    )["favorite"] = not is_favorite

                    save_metadata(user_id, metadata)
                    st.rerun()

            with col4:
                if st.button(
                    "Delete",
                    key=f"delete_{item['name']}",
                ):
                    try:
                        move_file(
                            user_id,
                            item["name"],
                            "uploads",
                            "trash",
                        )

                        if item["name"] not in storage_names(
                            user_id, "trash"
                        ):
                            raise RuntimeError(
                                "File is not visible in Trash."
                            )

                        st.success(
                            "File moved to Trash successfully."
                        )
                        st.rerun()

                    except Exception as exc:
                        st.error(
                            "The file could not be moved to Trash."
                        )
                        st.code(str(exc))

            # RENAME FEATURE
            with st.expander("Rename file"):
                with st.form(
                    f"rename_form_{item['name']}"
                ):
                    new_display_name = st.text_input(
                        "New filename",
                        value=item["display_name"],
                        key=f"rename_input_{item['name']}",
                    )

                    rename_submitted = st.form_submit_button(
                        "Save new name"
                    )

                if rename_submitted:
                    try:
                        changed = rename_display_name(
                            user_id,
                            item["path"],
                            item["display_name"],
                            new_display_name,
                        )

                        if changed:
                            st.success("Filename updated.")
                            st.rerun()
                        else:
                            st.info(
                                "The filename is unchanged."
                            )

                    except Exception as exc:
                        st.error(str(exc))

            # PREVIEW FEATURE — PRESERVED
            with st.expander("Preview"):
                try:
                    file_data = download_file(item["path"])

                    extension = (
                        item["display_name"].lower().rsplit(".", 1)[-1]
                        if "." in item["display_name"]
                        else ""
                    )

                    if extension in [
                        "png", "jpg", "jpeg", "gif", "webp"
                    ]:
                        st.image(
                            file_data,
                            use_container_width=True,
                        )

                    elif extension == "pdf":
                        st.info(
                            "المتصفح قد يمنع معاينة PDF المضمّن "
                            "(🚫). استخدم الزر أدناه لفتح أو تحميل الملف."
                        )

                        st.download_button(
                            "Open / Download PDF",
                            data=file_data,
                            file_name=item["display_name"],
                            mime="application/pdf",
                            key=f"preview_pdf_{item['name']}",
                        )

                        try:
                            encoded = base64.b64encode(
                                file_data
                            ).decode("utf-8")

                            st.components.v1.html(
                                f'<object data="data:application/pdf;base64,{encoded}" '
                                'type="application/pdf" width="100%" height="600"></object>',
                                height=620,
                            )

                        except Exception:
                            pass

                    elif extension == "csv":
                        text = decode_text_bytes(file_data)
                        df = pd.read_csv(
                            io.StringIO(text)
                        )

                        st.dataframe(
                            df,
                            use_container_width=True,
                        )

                    elif extension in [
                        "txt", "json", "md", "py"
                    ]:
                        text = decode_text_bytes(file_data)
                        st.code(
                            text[:20000],
                            language="text",
                        )

                    else:
                        st.info(
                            "Preview is not available for this file type yet."
                        )

                except Exception as exc:
                    st.error(
                        "Could not preview this file."
                    )
                    st.caption(str(exc))

            st.markdown("---")

    # =========================
    # FAVORITES
    # =========================
    elif page == "Favorites":
        st.title("Favorites")
        st.write("Your saved files.")

        favorite_files = [
            item for item in files
            if metadata.get(
                item["path"], {}
            ).get("favorite", False)
        ]

        if not favorite_files:
            st.info("No favorite files yet.")

        for item in favorite_files:
            col1, col2, col3 = st.columns([4, 2, 1])

            with col1:
                st.write(
                    f"★ {item['display_name']}"
                )
                st.caption(format_size(item["size"]))

            with col2:
                st.download_button(
                    "Download",
                    download_file(item["path"]),
                    file_name=item["display_name"],
                    key=f"fav_download_{item['name']}",
                )

            with col3:
                if st.button(
                    "Remove",
                    key=f"remove_{item['name']}",
                ):
                    metadata[item["path"]]["favorite"] = False
                    save_metadata(user_id, metadata)
                    st.rerun()

    # =========================
    # TRASH
    # =========================
    elif page == "Trash":
        st.title("Trash")
        st.write(
            "Restore deleted files or remove them permanently."
        )

        trash_files = storage_list(user_id, "trash")

        if not trash_files:
            st.info("Trash is empty.")

        for item in trash_files:
            col1, col2, col3 = st.columns(
                [4, 1.5, 1.5]
            )

            with col1:
                st.write(
                    f"🗑 {item['display_name']}"
                )
                st.caption(format_size(item["size"]))

            with col2:
                if st.button(
                    "Restore",
                    key=f"restore_{item['name']}",
                ):
                    try:
                        move_file(
                            user_id,
                            item["name"],
                            "trash",
                            "uploads",
                        )

                        if item["name"] not in storage_names(
                            user_id, "uploads"
                        ):
                            raise RuntimeError(
                                "The restored file is not visible in My Files."
                            )

                        st.success(
                            "File restored to My Files."
                        )
                        st.rerun()

                    except Exception as exc:
                        st.error(
                            "The file could not be restored."
                        )
                        st.code(str(exc))

            with col3:
                if st.button(
                    "Delete Permanently",
                    key=f"permanent_{item['name']}",
                ):
                    try:
                        permanently_delete(
                            user_id, item["name"]
                        )

                        st.success(
                            "File permanently deleted."
                        )
                        st.rerun()

                    except Exception as exc:
                        st.error(
                            "The file could not be permanently deleted."
                        )
                        st.code(str(exc))

except Exception as exc:
    st.error("Cloud storage operation failed.")
    st.code(str(exc))
    st.info(
        "Check that the cloudspace-files bucket policies allow "
        "authenticated users to access only their own folder."
    )


st.markdown("---")
st.markdown(
    "<p style='text-align:center;color:#777486;'>"
    "CloudSpace · File Management System</p>",
    unsafe_allow_html=True,
)