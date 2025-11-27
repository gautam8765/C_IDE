import os
import json
import tempfile
import subprocess

from flask import Flask, request, jsonify, send_from_directory, abort

app = Flask(__name__, static_folder='.')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
NOTEBOOKS_DIR = os.path.join(BASE_DIR, "notebooks")
os.makedirs(NOTEBOOKS_DIR, exist_ok=True)


def notebook_path(name: str) -> str:
    """
    Sanitize notebook name and return full path.
    We'll just strip bad characters and force .json extension.
    """
    if not name:
        name = "Untitled"
    # Simple sanitization: allow letters, digits, space, _ and -
    safe = "".join(ch for ch in name if ch.isalnum() or ch in (" ", "_", "-")).strip()
    if not safe:
        safe = "Untitled"
    filename = safe + ".json"
    return os.path.join(NOTEBOOKS_DIR, filename)


def default_cells():
    return [
        {
            "type": "code",
            "source": (
                "// C code cell\n"
                "#include <stdio.h>\n\n"
                "int main() {\n"
                "    printf(\"Hello from C cell!\\n\");\n"
                "    return 0;\n"
                "}\n"
            )
        },
        {
            "type": "text",
            "source": (
                "# Notes cell\n\n"
                "- This is a text cell for notes.\n"
                "- You can write explanations here.\n"
                "- Use headings, lists, bullet points, etc.\n"
            )
        }
    ]


@app.route("/")
def index():
    return send_from_directory(".", "index.html")


# ---------- C CODE EXECUTION ----------

@app.post("/run")
def run_code():
    data = request.get_json(force=True)
    code = data.get("code", "")
    stdin_data = data.get("stdin", "")

    if not code.strip():
        return jsonify({"ok": False, "error": "No C code provided."}), 400

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            c_path = os.path.join(tmpdir, "main.c")
            exe_path = os.path.join(tmpdir, "main.exe")

            with open(c_path, "w", encoding="utf-8") as f:
                f.write(code)

            compile_proc = subprocess.run(
                ["gcc", c_path, "-o", exe_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )

            if compile_proc.returncode != 0:
                return jsonify({
                    "ok": False,
                    "stage": "compile",
                    "output": compile_proc.stderr
                })

            run_proc = subprocess.run(
                [exe_path],
                input=stdin_data,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )

            return jsonify({
                "ok": True,
                "stdout": run_proc.stdout,
                "stderr": run_proc.stderr
            })

    except Exception as e:
        return jsonify({"ok": False, "stage": "server", "output": str(e)}), 500


# ---------- NOTEBOOK MANAGEMENT ----------

@app.get("/list_notebooks")
def list_notebooks():
    """
    List all saved notebooks (names without .json).
    """
    files = []
    for fname in os.listdir(NOTEBOOKS_DIR):
        if fname.lower().endswith(".json"):
            files.append(os.path.splitext(fname)[0])
    files.sort()
    return jsonify({"ok": True, "notebooks": files})


@app.get("/load_notebook")
def load_notebook():
    """
    Load given notebook by name.
    If name missing or file doesn't exist, return default cells.
    """
    name = request.args.get("name", "").strip()
    if not name:
        # No name: behave like a new default notebook
        return jsonify({"ok": True, "name": "Untitled", "cells": default_cells()})

    path = notebook_path(name)

    if not os.path.exists(path):
        # Not found: treat as new notebook with that name
        print(f"[LOAD] Notebook '{name}' does not exist, using default cells.")
        return jsonify({"ok": True, "name": name, "cells": default_cells()})

    try:
        with open(path, "r", encoding="utf-8") as f:
            cells = json.load(f)
        print(f"[LOAD] Notebook '{name}' loaded from {path} with {len(cells)} cells.")
        return jsonify({"ok": True, "name": name, "cells": cells})
    except Exception as e:
        print(f"[LOAD ERROR] {e}")
        return jsonify({"ok": False, "message": str(e), "cells": [], "name": name}), 500


@app.post("/save_notebook")
def save_notebook():
    """
    Save notebook with a given name.
    Body: { "name": "NotebookName", "cells": [...] }
    """
    data = request.get_json(force=True)
    name = data.get("name", "").strip()
    cells = data.get("cells", [])

    if not name:
        name = "Untitled"

    path = notebook_path(name)

    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cells, f, indent=2, ensure_ascii=False)

        print(f"[SAVE] Notebook '{name}' saved to {path}")
        return jsonify({"ok": True, "name": os.path.splitext(os.path.basename(path))[0]})
    except Exception as e:
        print(f"[SAVE ERROR] {e}")
        return jsonify({"ok": False, "message": str(e)}), 500


if __name__ == "__main__":
    import threading
    import webbrowser
    import time

    def open_browser():
        time.sleep(1)
        webbrowser.open("http://127.0.0.1:5000")

    threading.Thread(target=open_browser, daemon=True).start()
    app.run(debug=False)

