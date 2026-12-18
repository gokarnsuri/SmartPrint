import base64
import subprocess
import tempfile
from pathlib import Path
from threading import Lock
from flask import request, jsonify
from pypdf import PdfReader

preview_lock = Lock()

def register_preview(app):
    @app.post('/api/preview')
    def preview():
        file = request.files.get('pdf')
        if not file:
            return jsonify(error='Missing PDF'), 400
        try:
            pages = list(dict.fromkeys(int(x) for x in request.form['pages'].split(',')))
            reader = PdfReader(file.stream)
            if reader.is_encrypted or not 1 <= len(pages) <= 8 or any(p < 1 or p > len(reader.pages) for p in pages):
                raise ValueError()
            file.stream.seek(0)
        except Exception:
            return jsonify(error='Invalid PDF or page selection'), 400
        if not preview_lock.acquire(blocking=False):
            return jsonify(error='Preview busy; try again shortly'), 429
        try:
            with tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / 'document.pdf'
                file.save(source)
                images = {}
                for page in pages:
                    prefix = str(Path(tmp) / 'page')
                    subprocess.run(['pdftoppm', '-f', str(page), '-l', str(page), '-singlefile', '-scale-to', '420', '-gray', '-png', str(source), prefix], check=True, timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    images[str(page)] = 'data:image/png;base64,' + base64.b64encode(Path(prefix + '.png').read_bytes()).decode('ascii')
                return jsonify(images=images)
        except Exception:
            return jsonify(error='Could not render preview'), 400
        finally:
            preview_lock.release()
