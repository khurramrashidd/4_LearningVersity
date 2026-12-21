"""PadhaiDost web app (Flask).

Render runs:  gunicorn app:app      (settings in gunicorn.conf.py)
Locally:      python app.py         then open http://127.0.0.1:5000
"""

import os

from padhaidost import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=os.environ.get("FLASK_DEBUG") == "1")
