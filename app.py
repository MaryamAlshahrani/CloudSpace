import os
import re
import json
import uuid
import unicodedata
from pathlib import Path
from datetime import datetime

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
        st.session_state.supabase_client = create_client(SUPABASE_URL, SUPABASE_KEY)
    supabase = st.session_state.supabase_client
except Exception as exc:
    st.error("Could not connect to Supabase.")
    st.code(str(exc))
    st.stop()

# =========================
# DESIGN (approved beige theme)
# =========================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
* { font-family: 'Inter', sans-serif; }
.stApp { background: #E9DDCA; color: #49382D; }
header[data-testid="stHeader"] { background: transparent; }
.block-container { padding: 2rem 3rem; max-width: 1450px; }
section[data-testid="stSidebar"] { background: #49382D; }
section[data-testid="stSidebar"] * { color: #F8F3EA !important; }
section[data-testid="stSidebar"] button { border: 1px solid #725D4D; border-radius: 10px; background: transparent; text-align: left; }
section[data-testid="stSidebar"] button:hover { background: #725D4D; border-color: #C5A47E; }
h1, h2, h3 { color: #49382D !important; font-weight: 800 !important; }
p, label, span { color: #49382D; }
div[data-testid="stMetric"] { background: #F8F3EA; border: 1px solid #D8C7B1; padding: 22px; border-radius: 16px; }
div[data-testid="stMetric"] label { color: #806B58 !important; }
div[data-testid="stMetric"] [data-testid="stMetricValue"] { color: #49382D !important; }
.stButton > button, .stFormSubmitButton > button, .stDownloadButton > button { background-color: #49382D !important; color: #FFFFFF !important; border: 1px solid #49382D !important; border-radius: 10px !important; font-weight: 700 !important; }
.stButton > button *, .stFormSubmitButton > button *, .stDownloadButton > button * { color: #FFFFFF !important; }
.stButton > button:hover, .stFormSubmitButton > button:hover, .stDownloadButton > button:hover { background-color: #806047 !important; color: #FFFFFF !important; border-color: #806047 !important; }
.stTextInput input, .stTextArea textarea { background: #F8F3EA !important; color: #49382D !important; border-radius: 9px !important; border: 1px solid #CDBBA5 !important; }
.stTabs [data-baseweb="tab"] { color: #49382D !important; }
.stTabs [aria-selected="true"] { border-bottom-color: #A47B55 !important; }
div[data-testid="stFileUploader"] { background: #F8F3EA; border: 2px dashed #B99A78; border-radius: 16px; padding: 15px; }
hr { border-color: #D8C7B1; }
.small-text { color: #806B58; font-size: 13px; }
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
# USER METADATA (favorites + display names)
# =========================
def metadata_file(user_id):
    user_dir = DATA_DIR / user_id
    user_dir.mkdir(parents=True, exist_ok=True)
    return user_dir / "metadata.json"


def load_metadata(user_id):
    path = metadata_file(user_id)
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except Exception:
        return {}


def save_metadata(user_id, metadata):
    metadata_file(user_id).write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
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
    ascii_stem = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii")
    ascii_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", ascii_stem).strip("_-")
    ascii_stem = (ascii_stem[:55] or "file")
    safe_suffix = suffix if re.fullmatch(r"\.[A-Za-z0-9]{1,12}", suffix or "") else ""
    return f"{ascii_stem}_{uuid.uuid4().hex[:12]}{safe_suffix}"


def user_folder(user_id, folder="uploads"):
    return f"{user_id}/{folder}"


def storage_names(user_id, folder):
    """Return the direct object names inside one user's storage folder."""
    response = supabase.storage.from_(BUCKET_NAME).list(user_folder(user_id, folder))
    names = []
    for entry in response or []:
        name = entry.get("name") if isinstance(entry, dict) else getattr(entry, "name", None)
        if name and name not in (".", ".."):
            names.append(name)
    return names


def storage_list(user_id, folder="uploads"):
    response = supabase.storage.from_(BUCKET_NAME).list(user_folder(user_id, folder))
    results = []
    metadata = load_metadata(user_id)

    for entry in response or []:
        name = entry.get("name") if isinstance(entry, dict) else getattr(entry, "name", None)
        if not name or name in (".", ".."):
            continue

        item_meta = entry.get("metadata", {}) if isinstance(entry, dict) else getattr(entry, "metadata", {})
        item_meta = item_meta or {}

        # Skip folder placeholders; this view lists files directly inside the folder.
        if not item_meta and not (entry.get("id") if isinstance(entry, dict) else getattr(entry, "id", None)):
            continue

        path = f"{user_folder(user_id, folder)}/{name}"
        saved = metadata.get(path, {})
        created = entry.get("created_at", "") if isinstance(entry, dict) else getattr(entry, "created_at", "")

        results.append({
            "name": name,
            "path": path,
            "display_name": saved.get("original_name", name),
            "size": int(item_meta.get("size") or 0) if isinstance(item_meta, dict) else 0,
            "created_at": created or saved.get("uploaded", ""),
        })

    return results


def upload_files(user_id, uploaded_files):
    metadata = load_metadata(user_id)
    uploaded_count = 0

    for uploaded in uploaded_files:
        original_name = Path(uploaded.name).name
        stored_name = object_filename(original_name)
        path = f"{user_folder(user_id, 'uploads')}/{stored_name}"

        try:
            supabase.storage.from_(BUCKET_NAME).upload(
                path=path,
                file=uploaded.getvalue(),
                file_options={
                    "content-type": uploaded.type or "application/octet-stream",
                    "upsert": "false",
                },
            )
            metadata[path] = {
                "original_name": original_name,
                "favorite": False,
                "uploaded": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
            uploaded_count += 1
        except Exception as exc:
            st.error(f"Upload failed for {original_name}: {exc}")

    save_metadata(user_id, metadata)
    return uploaded_count


def download_file(path):
    return supabase.storage.from_(BUCKET_NAME).download(path)


def move_file(user_id, filename, source_folder, target_folder):
    """
    Move a file between this user's folders.
    First use Supabase's move endpoint, then verify that the destination exists.
    If the endpoint reports success but does not move the object, use a safe
    download-upload-delete fallback. Never delete the source before confirming
    that the destination object exists.
    """
    storage = supabase.storage.from_(BUCKET_NAME)
    source = f"{user_folder(user_id, source_folder)}/{filename}"
    target = f"{user_folder(user_id, target_folder)}/{filename}"

    source_names = storage_names(user_id, source_folder)
    if filename not in source_names:
        raise FileNotFoundError("The file was not found in its original folder.")

    target_names = storage_names(user_id, target_folder)
    if filename in target_names:
        raise FileExistsError("A file with this name already exists in the destination folder.")

    # Preferred method: Supabase Storage move.
    move_error = None
    try:
        storage.move(source, target)
    except Exception as exc:
        move_error = exc

    # Confirm the move by checking both folders.
    try:
        source_after = storage_names(user_id, source_folder)
        target_after = storage_names(user_id, target_folder)
    except Exception as exc:
        raise RuntimeError(f"Could not verify the file move: {exc}") from exc

    if filename in target_after and filename not in source_after:
        moved = True
    else:
        moved = False

    # Fallback: copy bytes to destination, verify, then remove source.
    if not moved:
        if filename not in source_after:
            raise RuntimeError(
                "The file disappeared from its original folder, but was not found in Trash. "
                "Do not upload another copy yet; check the bucket in Supabase."
            )

        try:
            file_bytes = storage.download(source)
            storage.upload(
                path=target,
                file=file_bytes,
                file_options={"content-type": "application/octet-stream", "upsert": "false"},
            )
            target_check = storage_names(user_id, target_folder)

            if filename not in target_check:
                raise RuntimeError("The file upload to the destination folder could not be verified.")

            storage.remove([source])
            source_check = storage_names(user_id, source_folder)

            if filename in source_check:
                raise RuntimeError("The file was copied, but the original could not be removed.")

        except Exception as fallback_error:
            detail = f"Move endpoint: {move_error}. " if move_error else ""
            raise RuntimeError(f"{detail}Fallback move failed: {fallback_error}") from fallback_error

    # Keep the original display name and favorite flag when moving folders.
    metadata = load_metadata(user_id)
    if source in metadata:
        metadata[target] = metadata.pop(source)
    save_metadata(user_id, metadata)


def permanently_delete(user_id, filename):
    path = f"{user_folder(user_id, 'trash')}/{filename}"
    supabase.storage.from_(BUCKET_NAME).remove([path])

    metadata = load_metadata(user_id)
    metadata.pop(path, None)
    save_metadata(user_id, metadata)


# =========================
# AUTHENTICATION UI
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
            <p style="color:#806B58;">Your personal file management space</p>
        </div>
        """, unsafe_allow_html=True)

        login_tab, signup_tab = st.tabs(["Login", "Create Account"])

        with login_tab:
            st.subheader("Welcome Back")
            with st.form("login_form"):
                email = st.text_input("Email address", key="login_email")
                password = st.text_input("Password", type="password", key="login_password")
                submitted = st.form_submit_button("Login", use_container_width=True)

            if submitted:
                try:
                    response = supabase.auth.sign_in_with_password({
                        "email": email.strip(),
                        "password": password,
                    })
                    if save_auth_session(response):
                        st.rerun()
                    st.error("Login did not return a session. If this is a new account, confirm your email first.")
                except Exception as exc:
                    st.error("Login failed. If you have just created your account, open the confirmation email and click its link first.")
                    st.caption(str(exc))

        with signup_tab:
            st.subheader("Create Your Account")
            with st.form("signup_form"):
                email = st.text_input("Email address", key="signup_email")
                password = st.text_input("Create password", type="password", key="signup_password")
                confirm = st.text_input("Confirm password", type="password", key="signup_confirm")
                submitted = st.form_submit_button("Create Account", use_container_width=True)

            if submitted:
                if not email.strip() or not password:
                    st.error("Please complete all fields.")
                elif password != confirm:
                    st.error("Passwords do not match.")
                elif len(password) < 8:
                    st.error("Use a password with at least 8 characters.")
                else:
                    try:
                        response = supabase.auth.sign_up({
                            "email": email.strip(),
                            "password": password,
                            "options": {"email_redirect_to": APP_URL},
                        })
                        if save_auth_session(response):
                            st.success("Account created and signed in successfully.")
                            st.rerun()
                        else:
                            st.success("Account created. Check your inbox (and spam folder) for the confirmation email. Click Confirm Email, return to CloudSpace, then log in.")
                    except Exception as exc:
                        st.error(f"Account creation failed: {exc}")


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
        <h2 style="color:#F8F3EA !important;">☁ CloudSpace</h2>
        <p style="color:#CDBBA5 !important;">File Management System</p>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("---")
    st.caption("MAIN MENU")

    for page_name in ["Dashboard", "My Files", "Favorites", "Trash"]:
        if st.button(page_name, key=f"nav_{page_name}", use_container_width=True):
            st.session_state.page = page_name
            st.rerun()

    st.markdown("---")
    st.caption(f"Signed in as {user_email}")

    if st.button("Sign Out", use_container_width=True):
        try:
            supabase.auth.sign_out()
        except Exception:
            pass

        for key in ["user_id", "user_email", "access_token", "refresh_token"]:
            st.session_state[key] = None

        st.rerun()

page = st.session_state.page
st.markdown(f"<p class='small-text'>CLOUDSPACE / {page.upper()}</p>", unsafe_allow_html=True)

# =========================
# PAGES
# =========================
try:
    files = storage_list(user_id, "uploads")
    trash_files = storage_list(user_id, "trash")
    metadata = load_metadata(user_id)

    if page == "Dashboard":
        st.title("Dashboard")
        st.write("Welcome to your personal file management space.")

        total_size = sum(item["size"] for item in files)
        favorites_count = sum(
            1 for item in files
            if metadata.get(item["path"], {}).get("favorite", False)
        )

        a, b, c, d = st.columns(4)
        a.metric("Total Files", len(files))
        b.metric("Storage Used", format_size(total_size))
        c.metric("Favorites", favorites_count)
        d.metric("In Trash", len(trash_files))

        st.markdown("### Upload New Files")
        uploaded = st.file_uploader(
            "Choose files to upload",
            accept_multiple_files=True,
            key="dashboard_upload",
        )

        if uploaded and st.button("Upload Files", key="dashboard_upload_button"):
            count = upload_files(user_id, uploaded)
            if count:
                st.success(f"{count} file(s) uploaded to cloud storage.")
                st.rerun()

        st.markdown("### Recent Files")
        for item in files[:5]:
            col1, col2, col3 = st.columns([4, 2, 1])
            with col1:
                st.write(f"📄 {item['display_name']}")
            with col2:
                st.caption(format_size(item["size"]))
            with col3:
                st.download_button(
                    "Download",
                    download_file(item["path"]),
                    file_name=item["display_name"],
                    key=f"recent_{item['name']}",
                )

    elif page == "My Files":
        st.title("My Files")
        st.write("Manage, organize and download your files.")

        uploaded = st.file_uploader(
            "Upload files",
            accept_multiple_files=True,
            key="myfiles_upload",
        )

        if uploaded and st.button("Upload to My Files"):
            count = upload_files(user_id, uploaded)
            if count:
                st.success(f"{count} file(s) uploaded to cloud storage.")
                st.rerun()

        files = storage_list(user_id, "uploads")
        search = st.text_input("Search files", placeholder="Search by filename...")
        sort = st.selectbox("Sort by", ["Newest", "Oldest", "Name", "Largest"])

        if sort == "Oldest":
            files.sort(key=lambda item: item["created_at"] or "")
        elif sort == "Name":
            files.sort(key=lambda item: item["display_name"].lower())
        elif sort == "Largest":
            files.sort(key=lambda item: item["size"], reverse=True)

        if search:
            files = [
                item for item in files
                if search.lower() in item["display_name"].lower()
            ]

        st.caption(f"{len(files)} files")

        for item in files:
            col1, col2, col3, col4 = st.columns([4, 1.5, 1.2, 1.2])

            with col1:
                st.write(f"📄 **{item['display_name']}**")
                st.caption(format_size(item["size"]))

            with col2:
                st.download_button(
                    "Download",
                    download_file(item["path"]),
                    file_name=item["display_name"],
                    key=f"download_{item['name']}",
                )

            with col3:
                is_favorite = metadata.get(item["path"], {}).get("favorite", False)
                if st.button(
                    "★ Favorite" if not is_favorite else "★ Saved",
                    key=f"favorite_{item['name']}",
                ):
                    metadata.setdefault(item["path"], {})["favorite"] = not is_favorite
                    save_metadata(user_id, metadata)
                    st.rerun()

            with col4:
                if st.button("Delete", key=f"delete_{item['name']}"):
                    try:
                        move_file(user_id, item["name"], "uploads", "trash")
                        # Verify the object is actually visible in Trash before reporting success.
                        if item["name"] not in storage_names(user_id, "trash"):
                            raise RuntimeError("The move returned without an error, but the file is not visible in Trash.")
                        st.success("File moved to Trash successfully.")
                        st.rerun()
                    except Exception as exc:
                        st.error("The file could not be moved to Trash. It has not been intentionally deleted.")
                        st.code(str(exc))

            st.markdown("---")

    elif page == "Favorites":
        st.title("Favorites")
        st.write("Your saved files.")

        favorite_files = [
            item for item in files
            if metadata.get(item["path"], {}).get("favorite", False)
        ]

        if not favorite_files:
            st.info("No favorite files yet.")

        for item in favorite_files:
            col1, col2, col3 = st.columns([4, 2, 1])

            with col1:
                st.write(f"★ {item['display_name']}")

            with col2:
                st.download_button(
                    "Download",
                    download_file(item["path"]),
                    file_name=item["display_name"],
                    key=f"fav_download_{item['name']}",
                )

            with col3:
                if st.button("Remove", key=f"remove_{item['name']}"):
                    metadata[item["path"]]["favorite"] = False
                    save_metadata(user_id, metadata)
                    st.rerun()

    elif page == "Trash":
        st.title("Trash")
        st.write("Restore deleted files or remove them permanently.")

        trash_files = storage_list(user_id, "trash")

        if not trash_files:
            st.info("Trash is empty.")

        for item in trash_files:
            col1, col2, col3 = st.columns([4, 1.5, 1.5])

            with col1:
                st.write(f"🗑 {item['display_name']}")

            with col2:
                if st.button("Restore", key=f"restore_{item['name']}"):
                    try:
                        move_file(user_id, item["name"], "trash", "uploads")
                        if item["name"] not in storage_names(user_id, "uploads"):
                            raise RuntimeError("The restore operation finished, but the file is not visible in My Files.")
                        st.success("File restored to My Files.")
                        st.rerun()
                    except Exception as exc:
                        st.error("The file could not be restored.")
                        st.code(str(exc))

            with col3:
                if st.button("Delete Permanently", key=f"permanent_{item['name']}"):
                    try:
                        permanently_delete(user_id, item["name"])
                        st.success("File permanently deleted.")
                        st.rerun()
                    except Exception as exc:
                        st.error("The file could not be permanently deleted.")
                        st.code(str(exc))

except Exception as exc:
    st.error("Cloud storage operation failed.")
    st.code(str(exc))
    st.info("Check that the cloudspace-files bucket policies allow authenticated users to access only their own folder.")

st.markdown("---")
st.markdown(
    "<p style='text-align:center;color:#806B58;'>CloudSpace · File Management System</p>",
    unsafe_allow_html=True,
)