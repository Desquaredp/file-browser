import os
import shutil
import subprocess
from pathlib import Path

from flask import Flask, render_template, request, jsonify

app = Flask(__name__)

SKIP_DIRS = {
    ".git", ".hg", ".svn",
    "node_modules", "__pycache__", ".tox", ".mypy_cache", ".pytest_cache",
    ".cache", ".npm", ".yarn", ".pnpm-store",
    ".venv", "venv", "env", ".env",
    ".local", ".Trash",
    "Library",
}

DEFAULT_DEPTH = 3
PER_PAGE = 200
MIN_SIZE = 1024  # 1KB


def format_size(size_bytes):
    """Human-readable file size."""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def get_entries(directory, show_hidden=False):
    """Return immediate children (files + dirs). Dir sizes set to -1 (pending)."""
    entries = []
    try:
        with os.scandir(directory) as it:
            for entry in it:
                if not show_hidden and entry.name.startswith("."):
                    continue
                try:
                    if entry.is_dir(follow_symlinks=False):
                        entries.append({
                            "name": entry.name,
                            "path": entry.path,
                            "type": "dir",
                            "size": -1,
                            "modified": os.stat(entry.path, follow_symlinks=False).st_mtime,
                        })
                    elif entry.is_file(follow_symlinks=False):
                        stat = entry.stat(follow_symlinks=False)
                        if stat.st_size < MIN_SIZE:
                            continue
                        entries.append({
                            "name": entry.name,
                            "path": entry.path,
                            "type": "file",
                            "size": stat.st_size,
                            "modified": stat.st_mtime,
                        })
                except (PermissionError, OSError):
                    continue
    except (PermissionError, OSError):
        pass
    return entries


def get_files(directory, max_depth=DEFAULT_DEPTH, show_hidden=False):
    """Return list of file info dicts, recursively with depth limit and filtering."""
    files = []
    base_depth = directory.rstrip(os.sep).count(os.sep)

    for root, dirs, filenames in os.walk(directory):
        current_depth = root.rstrip(os.sep).count(os.sep) - base_depth

        dirs[:] = [
            d for d in dirs
            if d not in SKIP_DIRS
            and (show_hidden or not d.startswith("."))
            and current_depth < max_depth
        ]

        for name in filenames:
            if not show_hidden and name.startswith("."):
                continue
            filepath = os.path.join(root, name)
            try:
                stat = os.stat(filepath, follow_symlinks=False)
            except (PermissionError, OSError):
                continue
            if stat.st_size < MIN_SIZE:
                continue
            rel_dir = os.path.relpath(root, directory)
            files.append({
                "name": name,
                "path": filepath,
                "folder": "" if rel_dir == "." else rel_dir,
                "size": stat.st_size,
                "modified": stat.st_mtime,
            })
    return files


# ── API: compute directory sizes via du ─────────────────────────────────────

@app.route("/api/sizes")
def api_sizes():
    """Run du -d1 on the given directory and return name->size map."""
    directory = request.args.get("dir", "")
    directory = os.path.abspath(directory)
    if not os.path.isdir(directory):
        return jsonify({"error": "not a directory"}), 400

    sizes = {}
    try:
        result = subprocess.run(
            ["du", "-k", "-d1", directory],
            capture_output=True, text=True, timeout=120,
        )
        for line in result.stdout.strip().splitlines():
            parts = line.split("\t", 1)
            if len(parts) == 2:
                entry_path = parts[1].rstrip("/")
                if entry_path == directory:
                    continue
                name = os.path.basename(entry_path)
                try:
                    sizes[name] = int(parts[0]) * 1024
                except ValueError:
                    pass
    except (subprocess.TimeoutExpired, OSError):
        pass

    return jsonify({"sizes": sizes})


# ── Directory view ──────────────────────────────────────────────────────────

@app.route("/")
def index():
    directory = request.args.get("dir", os.path.expanduser("~"))
    directory = os.path.abspath(directory)
    show_hidden = request.args.get("hidden", "0") == "1"
    sort_key = request.args.get("sort", "size")
    sort_dir = request.args.get("order", "desc")

    if sort_key not in ("name", "size", "modified", "type"):
        sort_key = "size"
    if sort_dir not in ("asc", "desc"):
        sort_dir = "desc"

    if not os.path.isdir(directory):
        return render_template("index.html", error=f"Not a directory: {directory}",
                               entries=[], directory=directory, parent="",
                               show_hidden=show_hidden,
                               sort_key=sort_key, sort_dir=sort_dir,
                               view="dir")

    entries = get_entries(directory, show_hidden=show_hidden)

    # Sort files by their real size; dirs go to the end until sizes load
    # But if sorting by name/type/modified, do it now
    if sort_key != "size":
        reverse = sort_dir == "desc"
        entries.sort(
            key=lambda e: e[sort_key] if isinstance(e[sort_key], (int, float)) else e[sort_key].lower(),
            reverse=reverse,
        )

    for e in entries:
        if e["size"] >= 0:
            e["size_display"] = format_size(e["size"])
        else:
            e["size_display"] = ""

    parent = str(Path(directory).parent)
    return render_template("index.html", entries=entries, directory=directory,
                           parent=parent, error=None,
                           show_hidden=show_hidden,
                           sort_key=sort_key, sort_dir=sort_dir,
                           view="dir")


# ── Flat files view ─────────────────────────────────────────────────────────

@app.route("/files")
def files_view():
    directory = request.args.get("dir", os.path.expanduser("~"))
    directory = os.path.abspath(directory)
    max_depth = request.args.get("depth", DEFAULT_DEPTH, type=int)
    show_hidden = request.args.get("hidden", "0") == "1"
    sort_key = request.args.get("sort", "size")
    sort_dir = request.args.get("order", "desc")
    page = request.args.get("page", 1, type=int)

    if sort_key not in ("name", "folder", "size", "modified"):
        sort_key = "size"
    if sort_dir not in ("asc", "desc"):
        sort_dir = "desc"

    if not os.path.isdir(directory):
        return render_template("files.html", error=f"Not a directory: {directory}",
                               files=[], directory=directory, parent="",
                               total=0, page=1, pages=1,
                               depth=max_depth, show_hidden=show_hidden,
                               sort_key=sort_key, sort_dir=sort_dir,
                               view="files")

    all_files = get_files(directory, max_depth=max_depth, show_hidden=show_hidden)

    reverse = sort_dir == "desc"
    all_files.sort(
        key=lambda f: f[sort_key] if isinstance(f[sort_key], (int, float)) else f[sort_key].lower(),
        reverse=reverse,
    )

    total = len(all_files)
    total_size = sum(f["size"] for f in all_files)
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = max(1, min(page, pages))
    start = (page - 1) * PER_PAGE
    files = all_files[start:start + PER_PAGE]

    for f in files:
        f["size_display"] = format_size(f["size"])

    parent = str(Path(directory).parent)
    return render_template("files.html", files=files, directory=directory,
                           parent=parent, error=None,
                           total=total, total_size=format_size(total_size),
                           page=page, pages=pages,
                           depth=max_depth, show_hidden=show_hidden,
                           sort_key=sort_key, sort_dir=sort_dir,
                           view="files")


# ── Delete API ──────────────────────────────────────────────────────────────

@app.route("/delete", methods=["POST"])
def delete_items():
    data = request.get_json()
    paths = data.get("paths", [])
    deleted = []
    errors = []

    for path in paths:
        path = os.path.abspath(path)
        try:
            if os.path.isdir(path):
                shutil.rmtree(path)
                deleted.append(path)
            elif os.path.isfile(path):
                os.remove(path)
                deleted.append(path)
            else:
                errors.append(f"Not found: {path}")
        except Exception as e:
            errors.append(f"{path}: {e}")

    return jsonify({"deleted": deleted, "errors": errors})


if __name__ == "__main__":
    app.run(debug=True, port=5050)
