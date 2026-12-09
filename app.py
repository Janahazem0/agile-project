from functools import wraps
import os
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
import click
from database import init_db, get_db, DBIntegrityError
from quiz_logic import choose_questions, calculate_score
from werkzeug.security import generate_password_hash, check_password_hash
import re
import time
import hmac
from dotenv import load_dotenv
load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-me-before-deployment")
init_db()


@app.cli.command("create-staff")
@click.option("--role", type=click.Choice(["ta", "instructor"]), required=True,
              help="Staff role to create.")
def create_staff(role):
    """Create a TA or instructor account from the trusted project-owner environment."""
    username = click.prompt("Username").strip()
    if not re.fullmatch(r"[A-Za-z0-9_]{3,24}", username):
        raise click.ClickException(
            "Username must be 3-24 characters and contain only letters, numbers or underscores."
        )
    password = click.prompt("Password", hide_input=True, confirmation_prompt=True)
    if len(password) < 6:
        raise click.ClickException("Password must be at least 6 characters.")
    db = get_db()
    try:
        db.execute(
            "INSERT INTO users(username, password, role) VALUES (?, ?, ?)",
            (username, generate_password_hash(password), role),
        )
        db.commit()
    except DBIntegrityError:
        db.rollback()
        raise click.ClickException("That username already exists.")
    finally:
        db.close()
    display_role = "TA" if role == "ta" else role.title()
    click.echo(f"{display_role} account created successfully.")


@app.cli.command("create-admin")
def create_admin():
    """Create the first administrator from the trusted project-owner environment."""
    db = get_db()
    try:
        existing = db.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone()
        if existing:
            raise click.ClickException("An admin account already exists.")
        username = click.prompt("Admin username").strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,24}", username):
            raise click.ClickException(
                "Username must be 3-24 characters and contain only letters, numbers or underscores."
            )
        password = click.prompt("Admin password", hide_input=True, confirmation_prompt=True)
        if len(password) < 8:
            raise click.ClickException("Admin password must be at least 8 characters.")
        db.execute(
            "INSERT INTO users(username, password, role) VALUES (?, ?, 'admin')",
            (username, generate_password_hash(password),),
        )
        db.commit()
    except DBIntegrityError:
        db.rollback()
        raise click.ClickException("That username already exists.")
    finally:
        db.close()
    click.echo("Admin account created successfully.")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped

def render_question_form(values=None):
    return render_template("question_form.html", values=values or {})

def roles_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            # Always read the current role from the database so a demoted user
            # cannot keep staff access through an old session cookie.
            db = get_db()
            user = db.execute(
                "SELECT username, role FROM users WHERE id=?", (session["user_id"],)
            ).fetchone()
            db.close()
            if not user:
                session.clear()
                return redirect(url_for("login"))
            session["username"] = user["username"]
            session["role"] = user["role"]
            if user["role"] not in allowed_roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator

@app.route("/")
def index():
    return redirect(url_for("dashboard") if session.get("user_id") else url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        valid_password = False
        if user:
            stored = user["password"]
            if stored.startswith(("scrypt:", "pbkdf2:")):
                try:
                    valid_password = check_password_hash(stored, password)
                except (ValueError, TypeError):
                    valid_password = False
            else:
                # Upgrade accounts created by the original coursework version.
                valid_password = stored == password
                if valid_password:
                    db.execute("UPDATE users SET password=? WHERE id=?",
                               (generate_password_hash(password), user["id"]))
                    db.commit()
        db.close()
        if user and valid_password:
            session.clear()
            session.update(user_id=user["id"], username=user["username"], role=user["role"])
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password. Please try again.", "error")
    return render_template("login.html")




@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        role = request.form.get("role", "student").strip().lower()
        invitation_code = request.form.get("invitation_code", "").strip()

        if role not in ["student", "ta", "instructor"]:
            flash("Invalid account type.", "error")
            return render_template("signup.html", username=username, selected_role="student")

        if not re.fullmatch(r"[A-Za-z0-9_]{3,24}", username):
            flash("Username must be 3–24 characters and contain only letters, numbers or underscores.", "error")
            return render_template("signup.html", username=username, selected_role=role)

        if len(password) < 6:
            flash("Password must be at least 6 characters.", "error")
            return render_template("signup.html", username=username, selected_role=role)

        if password != confirm_password:
            flash("The passwords do not match.", "error")
            return render_template("signup.html", username=username, selected_role=role)

        # Verify invitation code for staff accounts.
        if role == "ta":
            expected_code = os.environ.get("TA_INVITE_CODE", "")
        elif role == "instructor":
            expected_code = os.environ.get("INSTRUCTOR_INVITE_CODE", "")
        else:
            expected_code = ""

        if role in ["ta", "instructor"]:
            if not expected_code or not hmac.compare_digest(invitation_code, expected_code):
                flash("Invalid invitation code.", "error")
                return render_template("signup.html", username=username, selected_role=role)

        db = get_db()
        try:
            db.execute(
                "INSERT INTO users(username, password, role) VALUES (?, ?, ?)",
                (username, generate_password_hash(password), role)
            )
            db.commit()
        except Exception as error:
            db.rollback()
            if "UNIQUE constraint failed" in str(error):
                flash("This username is already taken. Choose another one.", "error")
            else:
                flash("Could not create your account. Please try again.", "error")
            db.close()
            return render_template("signup.html", username=username, selected_role=role)

        db.close()
        flash("Your account was created. You can now sign in.", "success")
        return redirect(url_for("login"))

    return render_template("signup.html", username="", selected_role="student")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@app.route("/admin/users", methods=["GET", "POST"])
@roles_required("admin")
def manage_users():
    db = get_db()
    if request.method == "POST":
        try:
            target_id = int(request.form.get("user_id", ""))
        except (TypeError, ValueError):
            db.close()
            abort(400)
        new_role = request.form.get("role", "")
        if new_role not in ("student", "ta", "instructor"):
            db.close()
            abort(400)
        if target_id == session["user_id"]:
            flash("You cannot change your own admin role.", "error")
        else:
            target = db.execute(
                "SELECT id, username, role FROM users WHERE id=?", (target_id,)
            ).fetchone()
            if not target:
                db.close()
                abort(404)
            if target["role"] == "admin":
                flash("Admin accounts cannot be changed from this page.", "error")
            else:
                db.execute("UPDATE users SET role=? WHERE id=?", (new_role, target_id))
                db.commit()
                flash(f"{target['username']}'s role updated to {new_role.title()}.", "success")
        db.close()
        return redirect(url_for("manage_users"))
    users = db.execute(
        "SELECT id, username, role FROM users ORDER BY username COLLATE NOCASE"
    ).fetchall()
    db.close()
    return render_template("manage_users.html", users=users)


@app.route("/questions/new", methods=["GET", "POST"])
@roles_required("ta")
def new_question():
    if request.method == "POST":
        fields = ["course", "week", "question", "a", "b", "c", "d", "correct", "explanation"]
        values = {key: request.form.get(key, "").strip() for key in fields}
        if any(not values[key] for key in fields):
            flash("Please complete every field.", "error")
            return render_question_form(values)
        try:
            week = int(values["week"])
            if week < 1:
                raise ValueError
        except ValueError:
            flash("Week must be a positive number.", "error")
            return render_question_form(values)
        if values["correct"] not in ("a", "b", "c", "d"):
            abort(400)
        db = get_db()
        db.execute("""INSERT INTO questions
            (course, week, question, a, b, c, d, correct, explanation, status, author_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', ?)""",
            (values["course"], week, values["question"], values["a"], values["b"],
             values["c"], values["d"], values["correct"], values["explanation"], session["user_id"]))
        db.commit()
        flash("Question saved as draft.", "success")
        return redirect(url_for("my_questions"))
    return render_question_form()

@app.route("/my-questions")
@roles_required("ta")
def my_questions():
    db = get_db()
    try:
        questions = db.execute(
            "SELECT * FROM questions WHERE author_id=? ORDER BY id DESC",
            (session["user_id"],)
        ).fetchall()
        return render_template("my_questions.html", questions=questions)
    finally:
        db.close()

@app.route("/questions/<int:qid>/delete-draft", methods=["POST"])
@roles_required("ta")
def delete_draft(qid):
    db = get_db()
    result = db.execute(
        "DELETE FROM questions WHERE id=? AND author_id=? AND status='draft'",
        (qid, session["user_id"]))
    db.commit()
    if result.rowcount:
        flash("Draft deleted.", "success")
    else:
        flash("Only your own draft questions can be deleted.", "error")
    return redirect(url_for("my_questions"))

@app.route("/questions/<int:qid>/submit", methods=["POST"])
@roles_required("ta")
def submit_question(qid):
    db = get_db()
    result = db.execute(
        "UPDATE questions SET status='pending' WHERE id=? AND author_id=? AND status='draft'",
        (qid, session["user_id"]))
    db.commit()
    if result.rowcount:
        flash("Question submitted for review.", "success")
    else:
        flash("Question could not be submitted.", "error")
    return redirect(url_for("my_questions"))

@app.route("/review")
@roles_required("instructor")
def review():
    questions = get_db().execute("""SELECT q.*, u.username AS author
        FROM questions q JOIN users u ON u.id=q.author_id
        WHERE q.status='pending' ORDER BY q.id""").fetchall()
    return render_template("review.html", questions=questions)

@app.route("/questions/<int:qid>/decision", methods=["POST"])
@roles_required("instructor")
def decision(qid):
    status = request.form.get("status")
    if status not in ("approved", "rejected"):
        abort(400)
    db = get_db()
    # Instructor approval publishes the question immediately.
    final_status = "published" if status == "approved" else "rejected"
    result = db.execute(
        "UPDATE questions SET status=? WHERE id=? AND status='pending'", (final_status, qid))
    db.commit()
    message = ("Question approved and published." if status == "approved"
               else "Question rejected.")
    flash(message if result.rowcount else "Question is no longer pending.",
          "success" if result.rowcount else "error")
    return redirect(url_for("review"))

@app.route("/approved")
@roles_required("instructor")
def approved():
    questions = get_db().execute(
        "SELECT * FROM questions WHERE status='approved' ORDER BY id DESC").fetchall()
    return render_template("approved.html", questions=questions)

@app.route("/questions/<int:qid>/publish", methods=["POST"])
@roles_required("instructor")
def publish(qid):
    db = get_db()
    result = db.execute(
        "UPDATE questions SET status='published' WHERE id=? AND status='approved'", (qid,))
    db.commit()
    flash("Question published." if result.rowcount else "Only approved questions can be published.",
          "success" if result.rowcount else "error")
    return redirect(url_for("approved"))

@app.route("/quiz", methods=["GET", "POST"])
@roles_required("student")
def start_quiz():
    if request.method == "POST":
        course = request.form.get("course", "").strip()
        try:
            week = int(request.form.get("week", ""))
            if not course or week < 1:
                raise ValueError
        except ValueError:
            flash("Enter a course and a valid week.", "error")
            return render_template("start_quiz.html")
        db = get_db()
        try:
            # Match course names despite accidental spaces or letter-case differences.
            published = db.execute(
                """SELECT * FROM questions
                   WHERE LOWER(TRIM(course))=LOWER(?) AND week=? AND status='published'""",
                (course, week)).fetchall()
            selected = choose_questions(published, 10)
            if len(selected) != 10:
                flash(
                    f"There are only {len(selected)} published questions for {course}, Week {week}. "
                    "You need at least 10.",
                    "error",
                )
                return render_template("start_quiz.html")
            cursor = db.execute(
                """INSERT INTO quiz_attempts(student_id, course, week, started_at)
                   VALUES (?, ?, ?, ?) RETURNING id""",
                (session["user_id"], course, week, int(time.time())))
            created = cursor.fetchone()
            if not created or created["id"] is None:
                raise RuntimeError("Quiz attempt was not created.")
            attempt_id = created["id"]
            db.executemany(
                "INSERT INTO quiz_attempt_questions(attempt_id, question_id) VALUES (?, ?)",
                [(attempt_id, q["id"]) for q in selected])
            db.commit()
            return redirect(url_for("take_quiz", attempt_id=attempt_id))
        except Exception:
            db.rollback()
            app.logger.exception("Quiz generation failed for student_id=%s", session.get("user_id"))
            flash("The quiz could not be generated right now. Please try again.", "error")
            return render_template("start_quiz.html"), 500
        finally:
            db.close()
    return render_template("start_quiz.html")
        cursor = db.execute(
            "INSERT INTO quiz_attempts(student_id, course, week, started_at) VALUES (?, ?, ?, ?) RETURNING id",
            (session["user_id"], course, week, int(time.time())))
        attempt_id = cursor.fetchone()["id"]
        db.executemany(
            "INSERT INTO quiz_attempt_questions(attempt_id, question_id) VALUES (?, ?)",
            [(attempt_id, q["id"]) for q in selected])
        db.commit()
        return redirect(url_for("take_quiz", attempt_id=attempt_id))
    return render_template("start_quiz.html")

@app.route("/quiz/<int:attempt_id>", methods=["GET", "POST"])
@roles_required("student")
def take_quiz(attempt_id):
    db = get_db()
    try:
        attempt = db.execute(
            "SELECT * FROM quiz_attempts WHERE id=? AND student_id=? AND completed=0",
            (attempt_id, session["user_id"])).fetchone()
        if not attempt:
            abort(404)
        questions = db.execute("""SELECT q.* FROM questions q
            JOIN quiz_attempt_questions aq ON aq.question_id=q.id
            WHERE aq.attempt_id=? ORDER BY aq.id""", (attempt_id,)).fetchall()
        if not questions:
            app.logger.error("Quiz attempt %s has no linked questions", attempt_id)
            abort(404)
        deadline = int(attempt["started_at"] or time.time()) + 15 * 60
        remaining = max(0, deadline - int(time.time()))
        if request.method == "POST":
            expired = remaining <= 0 or request.form.get("time_expired") == "1"
            answers = []
            for q in questions:
                answer = request.form.get(str(q["id"]), "")
                if answer not in ("a", "b", "c", "d"):
                    answer = ""
                answers.append((answer, attempt_id, q["id"]))
            if not expired and any(not a[0] for a in answers):
                flash("Please answer every question.", "error")
                return render_template("take_quiz.html", questions=questions, remaining=remaining)
            db.executemany(
                "UPDATE quiz_attempt_questions SET answer=? WHERE attempt_id=? AND question_id=?",
                answers)
            correct = sum(
                1 for q, answer in zip(questions, answers)
                if q["correct"] == answer[0]
            )
            score = calculate_score(correct, len(questions))
            db.execute(
                "UPDATE quiz_attempts SET score=?, completed=1 WHERE id=? AND student_id=?",
                (score, attempt_id, session["user_id"]))
            db.commit()
            return redirect(url_for("result", attempt_id=attempt_id))
        return render_template("take_quiz.html", questions=questions, remaining=remaining)
    except Exception:
        db.rollback()
        app.logger.exception("Quiz attempt failed for attempt_id=%s", attempt_id)
        raise
    finally:
        db.close()

@app.route("/result/<int:attempt_id>")
@roles_required("student")
def result(attempt_id):
    db = get_db()
    try:
        attempt = db.execute(
            "SELECT * FROM quiz_attempts WHERE id=? AND student_id=? AND completed=1",
            (attempt_id, session["user_id"])).fetchone()
        if not attempt:
            abort(404)
        questions = db.execute("""SELECT q.*, aq.answer FROM quiz_attempt_questions aq
            JOIN questions q ON q.id=aq.question_id WHERE aq.attempt_id=? ORDER BY aq.id""",
            (attempt_id,)).fetchall()
        return render_template("result.html", attempt=attempt, questions=questions)
    finally:
        db.close()

@app.route("/history")
@roles_required("student")
def history():
    db = get_db()
    try:
        attempts = db.execute(
            "SELECT * FROM quiz_attempts WHERE student_id=? AND completed=1 ORDER BY id DESC",
            (session["user_id"],)).fetchall()
        return render_template("history.html", attempts=attempts)
    finally:
        db.close()

@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", message="You do not have permission to access this page."), 403

@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", message="The requested page or quiz was not found."), 404

@app.errorhandler(500)
def internal_error(error):
    app.logger.error("Unhandled application error: %s", error)
    return render_template(
        "error.html",
        message="Something went wrong while processing your request. Please try again."
    ), 500


if __name__ == "__main__":
    app.run(debug=False)
