 
from flask import Flask, render_template, request, redirect, url_for

app = Flask(__name__)
 

from flask import Flask, render_template, request, jsonify
import sqlite3

app = Flask(__name__)


# Database Initialization
def init_db():
    conn = sqlite3.connect("portal.db")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL,
            reply TEXT
        )
    """)
    conn.commit()
    conn.close()


# Portal Route
@app.route("/portal")
def portal():
    return render_template("portal.html")


# Ask Question API
@app.route("/ask-question", methods=["POST"])
def ask_question():
    data = request.get_json()
    question = data.get("question")

    if question:
        conn = sqlite3.connect("portal.db")
        cursor = conn.cursor()
        cursor.execute("INSERT INTO questions (question) VALUES (?)", (question,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Question submitted successfully!"}), 200
    else:
        return jsonify({"error": "Question is required!"}), 400


# Get Questions API
@app.route("/get-questions", methods=["GET"])
def get_questions():
    conn = sqlite3.connect("portal.db")
    cursor = conn.cursor()
    cursor.execute("SELECT id, question, reply FROM questions ORDER BY id DESC")
    questions = [{"id": row[0], "question": row[1], "reply": row[2]} for row in cursor.fetchall()]
    conn.close()
    return jsonify(questions)


# Submit Reply API
@app.route("/submit-reply", methods=["POST"])
def submit_reply():
    data = request.get_json()
    question_id = data.get("questionId")
    reply = data.get("reply")

    if question_id and reply:
        conn = sqlite3.connect("portal.db")
        cursor = conn.cursor()
        cursor.execute("UPDATE questions SET reply = ? WHERE id = ?", (reply, question_id))
        conn.commit()
        conn.close()
        return jsonify({"message": "Reply submitted successfully!"}), 200
    else:
        return jsonify({"error": "Both question ID and reply are required!"}), 400



# Home Route
@app.route("/")
def home():
    return render_template("home.html")

# Courses Route
@app.route("/courses")
def courses():
    return render_template("courses.html")

# Quizzes Route
@app.route("/quizzes")
def quizzes():
    return render_template("quizzes.html")

# Scholarships Route
@app.route("/scholarships")
def scholarships():
    return render_template("scholarships.html")

# # Portal Route
# @app.route("/portal")
# def portal():
#     return render_template("portal.html")

# Resources Route
@app.route("/resources")
def resources():
    return render_template("resources.html")

# Languages Route
@app.route("/languages")
def languages():
    return render_template("languages.html")

# Literacy Tracker Route
@app.route("/literacy-tracker")
def literacy_tracker():
    return render_template("literacy_tracker.html")

@app.route("/contact")
def contact():
    return render_template("contact.html")

@app.route("/about")
def about():
    return render_template("about.html")

if __name__ == "__main__":
    #app.run(debug=True)
    init_db()
    app.run(host="0.0.0.0", port=5000)
