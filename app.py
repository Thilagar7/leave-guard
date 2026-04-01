from flask import Flask, render_template, request, redirect, session
import sqlite3
from datetime import datetime

app = Flask(__name__)
app.secret_key = "secret123"

def get_db():
    return sqlite3.connect("database.db", timeout=10)
def create_default_users():
    with get_db() as db:
        cursor = db.cursor()

        cursor.execute("""
        INSERT OR IGNORE INTO users (username, password, role, parent_username, proctor_username)
        VALUES
        -- STUDENTS
        ('thilagar', '0085', 'student', 'senthilnathan', 'chandrasekaran'),
        ('manasa', '0047', 'student', 'balaji', 'ganesan'),
        ('bala', '0097', 'student', 'rishin', 'abdul'),

        -- PARENTS
        ('senthilnathan', '0085', 'parent', NULL, NULL),
        ('balaji', '0047', 'parent', NULL, NULL),
        ('ganesan', '0097', 'parent', NULL, NULL),

        -- PROCTORS
        ('chandrasekaran', '0085', 'proctor', NULL, NULL),
        ('rishin', '0047', 'proctor', NULL, NULL),
        ('abdul', '0097', 'proctor', NULL, NULL)
        """)

        db.commit()
# ----------------------------
# EMERGENCY KEYWORD CHECK
# ----------------------------
# 🔹 VALID KEYWORDS
VALID_KEYWORDS = ["medical", "hospital", "accident", "injury"]

def has_valid_keyword(reason):
    reason = reason.lower()
    return any(word in reason for word in VALID_KEYWORDS)
def is_emergency(reason):
    reason = reason.lower()
    return "emergency" in reason or "urgent" in reason
    return any(word in reason for word in VALID_KEYWORDS)

# ----------------------------
# LOGIN
# ----------------------------
@app.route("/", methods=["GET"])
def home():
    return render_template("login.html")

@app.route("/login", methods=["POST"])
def login():
    username = request.form["username"].lower()
    password = request.form["password"]

    with get_db() as db:
        cursor = db.cursor()

        cursor.execute("""
        SELECT role FROM users
        WHERE LOWER(username)=? AND password=?
        """, (username, password))

        user = cursor.fetchone()

    if user:
        role = user[0]
        session["username"] = username
        session["role"] = role

        if role == "student":
            return redirect("/student_dashboard")

        elif role == "parent":
            return redirect("/parent_view")

        elif role == "proctor":
            return redirect("/proctor_view")

    return "Invalid login"

# ----------------------------
# STUDENT DASHBOARD
# ----------------------------
@app.route("/student_dashboard")
def student_dashboard():
    if "username" not in session:
        return redirect("/")

    student = session["username"].lower()

    with get_db() as db:
        cursor = db.cursor()

        # Check active leave
        cursor.execute("""
            SELECT * FROM leaves
            WHERE LOWER(student)=?
            AND status IN (
                'Waiting Parent Approval',
                'Send to Proctor',
                'Approved'
            )
        """, (student,))

        active_leave = cursor.fetchone()

    return render_template(
        "student_dashboard.html",
        has_active_leave = True if active_leave else False
    )

# ----------------------------
# APPLY LEAVE
# ----------------------------
@app.route("/leave_form")
def leave_form():
    return render_template("leave_form.html")

@app.route("/submit_leave", methods=["POST"])
def submit_leave():
    if "username" not in session:
        return redirect("/")

    student = session["username"].lower()
    reason = request.form["reason"]
    from_date = request.form["from_date"]
    to_date = request.form["to_date"]

    with get_db() as db:
        cursor = db.cursor()

        # 🔴 STRICT ACTIVE CHECK
        cursor.execute("""
            SELECT * FROM leaves
            WHERE LOWER(student)=?
            AND status IN (
                'Waiting Parent Approval',
                'Send to Proctor',
                'Approved'
            )
        """, (student,))

        active = cursor.fetchone()

        if active:
            return redirect("/status?msg=active")

        # ✅ INSERT
        cursor.execute("""
            INSERT INTO leaves(student, reason, document, status, from_date, to_date)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (student, reason, None, "Waiting Parent Approval", from_date, to_date))

        db.commit()

    return redirect("/status")

# ----------------------------
# STATUS
# ----------------------------
@app.route("/status")
def status():
    if "username" not in session:
        return redirect("/")

    user = session["username"].lower()

    with get_db() as db:
        cursor = db.cursor()

        cursor.execute("""
            SELECT * FROM leaves
            WHERE LOWER(student)=?
            ORDER BY id DESC
            LIMIT 1
        """, (user,))

        row = cursor.fetchone()

        leave = None

        if row:
            from datetime import datetime

            from_date = datetime.strptime(row[5], "%Y-%m-%d")
            to_date = datetime.strptime(row[6], "%Y-%m-%d")

            days = (to_date - from_date).days + 1

            leave = {
                "id": row[0],
                "student": row[1],
                "reason": row[2],
                "status": row[4],
                "from": row[5],
                "to": row[6],
                "days": days
            }

    return render_template("status.html", leave=leave)
# ----------------------------
# HISTORY
# ----------------------------
@app.route("/leavehistory")
def leavehistory():
    if "username" not in session:
        return redirect("/")

    user = session["username"].lower()

    with get_db() as db:
        cursor = db.cursor()

        # 🔹 Get role
        cursor.execute("SELECT role FROM users WHERE LOWER(username)=?", (user,))
        role = cursor.fetchone()[0]

        # 🔹 STUDENT
        if role == "student":
            cursor.execute("""
                SELECT * FROM leaves
                WHERE LOWER(student)=?
                ORDER BY id DESC
            """, (user,))

        # 🔹 PARENT
        elif role == "parent":
            cursor.execute("""
                SELECT * FROM leaves
                WHERE LOWER(student) IN (
                    SELECT LOWER(username)
                    FROM users
                    WHERE LOWER(parent_username)=?
                )
                ORDER BY id DESC
            """, (user,))

        # 🔹 PROCTOR
        elif role == "proctor":
            cursor.execute("""
                SELECT * FROM leaves
                WHERE LOWER(student) IN (
                    SELECT LOWER(username)
                    FROM users
                    WHERE LOWER(proctor_username)=?
                )
                ORDER BY id DESC
            """, (user,))

        leaves = cursor.fetchall()

    # 🔹 Convert to dictionary (important for HTML)
    data = []
    for r in leaves:
        data.append({
            "student": r[1],
            "from": r[5],
            "to": r[6],
            "status": r[4]
        })

    return render_template("leavehistory.html", leaves=data)
# ----------------------------
# PARENT
# ----------------------------
@app.route("/parent_view")
def parent_view():
    if "username" not in session:
        return redirect("/")

    parent = session["username"].lower()

    with get_db() as db:
        cursor = db.cursor()

        # 🔹 1. Try to get CURRENT PENDING request
        cursor.execute("""
            SELECT * FROM leaves
            WHERE LOWER(student) IN (
                SELECT LOWER(username)
                FROM users
                WHERE LOWER(parent_username)=?
            )
            AND status = 'Waiting Parent Approval'
            ORDER BY id DESC
            LIMIT 1
        """, (parent,))

        row = cursor.fetchone()

        # 🔹 2. If no pending → get latest leave
        if not row:
            cursor.execute("""
                SELECT * FROM leaves
                WHERE LOWER(student) IN (
                    SELECT LOWER(username)
                    FROM users
                    WHERE LOWER(parent_username)=?
                )
                ORDER BY id DESC
                LIMIT 1
            """, (parent,))

            row = cursor.fetchone()

    # 🔹 3. Convert to dictionary
    current = None
    if row:
        current = {
            "id": row[0],
            "student": row[1],
            "reason": row[2],
            "status": row[4],
            "from": row[5],
            "to": row[6]
        }

    return render_template("parent_view.html", current=current)
@app.route("/parent_approve/<int:id>")
def parent_approve(id):
    with get_db() as db:
        cursor = db.cursor()

        cursor.execute("SELECT reason FROM leaves WHERE id=?", (id,))
        reason = cursor.fetchone()[0].lower()

        # 🔥 FINAL DECISION LOGIC
        if is_emergency(reason) and has_valid_keyword(reason):
            status = "Approved"

        else:
            status = "Send to Proctor"

        cursor.execute("UPDATE leaves SET status=? WHERE id=?", (status, id))
        db.commit()

    return redirect("/parent_view")
@app.route("/parent_reject/<int:id>")
def parent_reject(id):
    with get_db() as db:
        cursor = db.cursor()
        cursor.execute("UPDATE leaves SET status='Rejected' WHERE id=?", (id,))
        db.commit()
    return redirect("/parent_view")

# ----------------------------
# PROCTOR
# ----------------------------
@app.route("/proctor_view")
def proctor_view():
    proctor = session["username"].lower()

    with get_db() as db:
        cursor = db.cursor()

        cursor.execute("""
            SELECT * FROM leaves
            WHERE LOWER(student) IN (
                SELECT LOWER(username) FROM users WHERE LOWER(proctor_username)=?
            )
        """, (proctor,))
        raw = cursor.fetchall()

    leaves = [{
        "id": r[0],
        "student": r[1],
        "status": r[4],
        "from": r[5],
        "to": r[6]
    } for r in raw]

    return render_template("proctor_view.html", leaves=leaves)

@app.route("/proctor_approve/<int:id>")
def proctor_approve(id):
    with get_db() as db:
        cursor = db.cursor()
        cursor.execute("UPDATE leaves SET status='Approved' WHERE id=?", (id,))
        db.commit()
    return redirect("/proctor_view")

@app.route("/proctor_reject/<int:id>")
def proctor_reject(id):
    with get_db() as db:
        cursor = db.cursor()
        cursor.execute("UPDATE leaves SET status='Rejected' WHERE id=?", (id,))
        db.commit()
    return redirect("/proctor_view")

# ----------------------------
# CANCEL
# ----------------------------
@app.route("/cancel_leave/<int:id>")
def cancel_leave(id):
    user = session["username"].lower()

    with get_db() as db:
        cursor = db.cursor()

        cursor.execute("SELECT role FROM users WHERE username=?", (user,))
        role = cursor.fetchone()[0]

        cursor.execute("SELECT student, status FROM leaves WHERE id=?", (id,))
        student, status = cursor.fetchone()

        if role == "student" and user == student:
            pass
        elif role == "proctor" and status == "Approved":
            pass
        else:
            return "Unauthorized"

        cursor.execute("UPDATE leaves SET status='Cancelled' WHERE id=?", (id,))
        db.commit()

    return redirect("/status")
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")
# ----------------------------
# RUN
# ----------------------------
if __name__ == "__main__":
    app.run(debug=True)
import os

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))