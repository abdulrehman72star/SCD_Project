"""Start the website: python run_web.py  ->  http://127.0.0.1:5000"""
import os

from clinic.web import create_app

app = create_app(os.environ.get("CLINIC_DB", "clinic.db"))

if __name__ == "__main__":
    # threaded=False because all requests share one SQLite connection.
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", threaded=False)
