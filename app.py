from flask import Flask, render_template, request, redirect, session
import sqlite3
import os

app = Flask(__name__)
app.secret_key = "secret123"

# ----------------------------
# DATABASE (SQLITE)
# ----------------------------
connection = sqlite3.connect("database.db", check_same_thread=False)
cursor = connection.cursor()

# ----------------------------
# CREATE TABLES
# ----------------------------
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT,
    password TEXT,
    role TEXT,
    parent_username TEXT,
    proctor_username TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS leaves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student TEXT,
    reason TEXT,
    document TEXT,
    status TEXT,
    from_date TEXT,
    to_date TEXT
)
""")

connection.commit()

# ----------------------------
# FILE UPLOAD
# ----------------------------
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ----------------------------
# KEYWORD CHECK (REASON ONLY)
# ----------------------------
def is_medical_valid(reason):
    keywords = ["hospital", "medical", "injury", "accident"]
    reason = reason.lower()

    for word in keywords:
        if word in reason:
            return True
    return False


# ----------------------------
# HOME
# ----------------------------
@app.route("/")
def home():
    return render_template("login.html")


# ----------------------------
# LOGIN
# ----------------------------
@app.route("/login", methods=["POST"])
def login():

    role = request.form["role"]
    username = request.form["username"]
    password = request.form["password"]

    cursor.execute(
        "SELECT * FROM users WHERE LOWER(username)=? AND password=? AND LOWER(role)=?",
        (username.lower(), password, role.lower())
    )

    user = cursor.fetchone()

    if user:
        session["username"] = username
        session["role"] = role

        if role == "student":
            return redirect("/student_dashboard")
        elif role == "parent":
            return redirect("/parent_view")
        elif role == "proctor":
            return redirect("/proctor_view")

    return render_template("login.html", error="Invalid credentials")


# ----------------------------
# LOGOUT
# ----------------------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


# ----------------------------
# STUDENT DASHBOARD
# ----------------------------
@app.route("/student_dashboard")
def student_dashboard():
    return render_template("student_dashboard.html")


# ----------------------------
# LEAVE FORM
# ----------------------------
@app.route("/leave_form")
def leave_form():
    return render_template("leave_form.html")


# ----------------------------
# SUBMIT LEAVE
# ----------------------------
@app.route("/submit_leave", methods=["POST"])
def submit_leave():

    student = session["username"]
    reason = request.form["reason"]
    from_date = request.form["from_date"]
    to_date = request.form["to_date"]

    # ----------------------------
    # CHECK ACTIVE LEAVE
    # ----------------------------
    cursor.execute("""
        SELECT * FROM leaves
        WHERE student = ?
        AND status IN ('Pending', 'Waiting Parent Approval', 'Send to Proctor')
    """, (student,))
    
    if cursor.fetchone():
        return redirect("/status?msg=active")

    # ----------------------------
    # CHECK CLASH
    # ----------------------------
    cursor.execute("""
        SELECT * FROM leaves
        WHERE student = ?
        AND status != 'Cancelled'
        AND (? <= to_date AND ? >= from_date)
    """, (student, from_date, to_date))

    if cursor.fetchone():
        return redirect("/status?msg=clash")

    # ----------------------------
    # FILE UPLOAD (STORE ONLY)
    # ----------------------------
    file = request.files.get("document")

    if file and file.filename != "":
        filename = file.filename.replace(":", "_")
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        file.save(filepath)
    else:
        filepath = None

    # ----------------------------
    # INITIAL STATUS
    # ----------------------------
    status = "Waiting Parent Approval"

    # ----------------------------
    # INSERT
    # ----------------------------
    cursor.execute("""
        INSERT INTO leaves(student, reason, document, status, from_date, to_date)
        VALUES(?, ?, ?, ?, ?, ?)
    """, (student, reason, filepath, status, from_date, to_date))

    connection.commit()

    return redirect("/status")


# ----------------------------
# STATUS PAGE
# ----------------------------
@app.route("/status")
def status():

    student = session["username"]

    cursor.execute(
        "SELECT * FROM leaves WHERE LOWER(student)=? ORDER BY id DESC",
        (student.lower(),)
    )

    leaves = cursor.fetchall()

    return render_template("status.html", leaves=leaves)


# ----------------------------
# LEAVE HISTORY
# ----------------------------
@app.route("/leavehistory")
def leavehistory():

    student = session["username"]

    cursor.execute(
        "SELECT * FROM leaves WHERE LOWER(student)=? ORDER BY id DESC",
        (student.lower(),)
    )

    leaves = cursor.fetchall()

    return render_template("leavehistory.html", leaves=leaves)


# ----------------------------
# PARENT VIEW
# ----------------------------
@app.route("/parent_view")
def parent_view():

    parent = session["username"]

    cursor.execute("""
        SELECT * FROM leaves
        WHERE student IN (
            SELECT username FROM users WHERE parent_username=?
        )
        AND status='Waiting Parent Approval'
    """, (parent,))
    pending = cursor.fetchall()

    cursor.execute("""
        SELECT * FROM leaves
        WHERE student IN (
            SELECT username FROM users WHERE parent_username=?
        )
    """, (parent,))
    history = cursor.fetchall()

    return render_template("parent_view.html", pending=pending, history=history)


# ----------------------------
# PARENT APPROVE
# ----------------------------
@app.route("/parent_approve/<int:leave_id>")
def parent_approve(leave_id):

    cursor.execute(
        "SELECT reason FROM leaves WHERE id=?",
        (leave_id,)
    )
    reason = cursor.fetchone()[0].lower()

    # FINAL LOGIC
    if "medical" in reason or "emergency" in reason:
        if is_medical_valid(reason):
            new_status = "Approved"
        else:
            new_status = "Send to Proctor"
    else:
        new_status = "Send to Proctor"

    cursor.execute(
        "UPDATE leaves SET status=? WHERE id=?",
        (new_status, leave_id)
    )

    connection.commit()

    return redirect("/parent_view")


# ----------------------------
# PROCTOR VIEW
# ----------------------------
@app.route("/proctor_view")
def proctor_view():

    proctor = session["username"]

    cursor.execute("""
        SELECT * FROM leaves
        WHERE student IN (
            SELECT username FROM users WHERE proctor_username=?
        )
    """, (proctor,))

    leaves = cursor.fetchall()

    return render_template("proctor_view.html", leaves=leaves)


# ----------------------------
# PROCTOR APPROVE
# ----------------------------
@app.route("/proctor_approve/<int:leave_id>")
def proctor_approve(leave_id):

    cursor.execute(
        "UPDATE leaves SET status='Approved' WHERE id=?",
        (leave_id,)
    )

    connection.commit()

    return redirect("/proctor_view")


# ----------------------------
# PROCTOR REJECT
# ----------------------------
@app.route("/proctor_reject/<int:leave_id>")
def proctor_reject(leave_id):

    cursor.execute(
        "UPDATE leaves SET status='Rejected' WHERE id=?",
        (leave_id,)
    )

    connection.commit()

    return redirect("/proctor_view")


# ----------------------------
# CANCEL LEAVE
# ----------------------------
@app.route("/cancel_leave/<int:leave_id>")
def cancel_leave(leave_id):

    cursor.execute(
        "UPDATE leaves SET status='Cancelled' WHERE id=?",
        (leave_id,)
    )

    connection.commit()

    return redirect("/leavehistory")


# ----------------------------
# RUN
# ----------------------------
if __name__ == "__main__":
    app.run()