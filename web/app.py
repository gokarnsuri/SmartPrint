import os
from smartprint_command import register_command
from smartprint_treasury import register_print
from smartprint_images import register_images
from smartprint_preview import register_preview
from flask import Flask, request, jsonify, render_template
from pypdf import PdfReader
from waitress import serve

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024

BASE_PRICE = 1000
HOME_PRICE = 3


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/founder")
def founder():
    return "Founder portal is locked until authentication is configured.", 403


@app.route("/api/upload", methods=["POST"])
def upload():
    file = request.files.get("pdf")

    if not file or not file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Please select a PDF"}), 400

    try:
        reader = PdfReader(file.stream)

        if reader.is_encrypted:
            return jsonify({
                "error": "Password-protected PDF"
            }), 400

        pages = len(reader.pages)

        if not 1 <= pages <= 2000:
            return jsonify({
                "error": "Unsupported page count"
            }), 400

        return jsonify({
            "filename": file.filename,
            "pages": pages,
            "original_price": pages * BASE_PRICE,
            "final_price": pages * HOME_PRICE
        })

    except Exception:
        return jsonify({
            "error": "Unable to read this PDF"
        }), 400
register_preview(app)
register_images(app)
register_print(app)
register_command(app)
if __name__ == "__main__":
    print("SmartPrint 2.0 running on port 8080")
    serve(app, host=os.getenv("WEB_HOST","127.0.0.1"), port=8080, threads=4)

