"""Additional route and database tests to exercise the real application paths."""
import sqlite3

import pytest
from werkzeug.security import generate_password_hash


@pytest.fixture
def app_env(tmp_path, monkeypatch):
    import database

    monkeypatch.setattr(database, "USE_POSTGRES", False)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "coverage-tests.db")
    import app as module

    module.app.config.update(TESTING=True, SECRET_KEY="coverage-test-secret")
    module.init_db()
    db = database.get_db()
    users = {}
    for username, role in (
        ("student_cov", "student"),
        ("ta_cov", "ta"),
        ("instructor_cov", "instructor"),
        ("admin_cov", "admin"),
    ):
        cursor = db.execute(
            "INSERT INTO users(username,password,role) VALUES(?,?,?)",
            (username, generate_password_hash("password123"), role),
        )
        users[role] = cursor.lastrowid

    for number in range(10):
        db.execute(
            """INSERT INTO questions
            (course,week,question,a,b,c,d,correct,explanation,status,author_id)
            VALUES(?,1,?,'A','B','C','D','a','Explanation','published',?)""",
            ("Math", f"Published question {number}", users["ta"]),
        )
    db.execute(
        """INSERT INTO questions
        (course,week,question,a,b,c,d,correct,explanation,status,author_id)
        VALUES('Math',1,'TA draft','A','B','C','D','a','Explanation','draft',?)""",
        (users["ta"],),
    )
    db.execute(
        """INSERT INTO questions
        (course,week,question,a,b,c,d,correct,explanation,status,author_id)
        VALUES('Math',1,'Pending question','A','B','C','D','a','Explanation','pending',?)""",
        (users["ta"],),
    )
    db.commit()
    db.close()
    clients = {}
    for role, username in (
        ("student", "student_cov"),
        ("ta", "ta_cov"),
        ("instructor", "instructor_cov"),
        ("admin", "admin_cov"),
    ):
        client = module.app.test_client()
        response = client.post(
            "/login", data={"username": username, "password": "password123"}
        )
        assert response.status_code == 302
        clients[role] = client
    return module, database, clients, users


def test_index_redirects_anonymous_user_to_login(app_env):
    module, _, _, _ = app_env
    response = module.app.test_client().get("/")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_login_get_and_invalid_password(app_env):
    _, _, _, _ = app_env
    from app import app
    client = app.test_client()
    assert client.get("/login").status_code == 200
    response = client.post("/login", data={"username": "student_cov", "password": "wrong"})
    assert response.status_code == 200
    assert b"Incorrect username or password" in response.data


def test_logout_clears_session_and_dashboard_requires_login(app_env):
    _, _, clients, _ = app_env
    client = clients["student"]
    assert client.get("/dashboard").status_code == 200
    assert client.get("/logout").status_code == 302
    assert client.get("/dashboard").status_code == 302


@pytest.mark.parametrize("path", ["/my-questions", "/review", "/admin/users", "/history"])
def test_role_restrictions_return_forbidden(app_env, path):
    _, _, clients, _ = app_env
    assert clients["student"].get(path).status_code == 403


def test_signup_get_and_validation_errors(app_env, monkeypatch):
    _, _, _, _ = app_env
    from app import app
    client = app.test_client()
    assert client.get("/signup").status_code == 200
    invalid_role = client.post(
        "/signup",
        data={"username": "new_user", "password": "password123",
              "confirm_password": "password123", "role": "admin"},
    )
    assert b"Invalid account type" in invalid_role.data
    invalid_name = client.post(
        "/signup",
        data={"username": "x!", "password": "password123",
              "confirm_password": "password123", "role": "student"},
    )
    assert b"Username must be" in invalid_name.data
    short_password = client.post(
        "/signup",
        data={"username": "new_user", "password": "123",
              "confirm_password": "123", "role": "student"},
    )
    assert b"Password must be at least 6" in short_password.data
    mismatch = client.post(
        "/signup",
        data={"username": "new_user", "password": "password123",
              "confirm_password": "different", "role": "student"},
    )
    assert b"passwords do not match" in mismatch.data


def test_signup_student_success_and_duplicate(app_env):
    _, _, _, _ = app_env
    from app import app
    client = app.test_client()
    response = client.post(
        "/signup",
        data={"username": "new_student", "password": "password123",
              "confirm_password": "password123", "role": "student"},
    )
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
    duplicate = client.post(
        "/signup",
        data={"username": "new_student", "password": "password123",
              "confirm_password": "password123", "role": "student"},
    )
    assert b"already taken" in duplicate.data


@pytest.mark.parametrize("role,env_name", [
    ("ta", "TA_INVITE_CODE"),
    ("instructor", "INSTRUCTOR_INVITE_CODE"),
])
def test_staff_signup_requires_valid_invitation(app_env, monkeypatch, role, env_name):
    _, _, _, _ = app_env
    from app import app
    monkeypatch.setenv(env_name, "invite-123")
    client = app.test_client()
    bad = client.post(
        "/signup",
        data={"username": f"new_{role}", "password": "password123",
              "confirm_password": "password123", "role": role,
              "invitation_code": "wrong"},
    )
    assert b"Invalid invitation code" in bad.data
    good = client.post(
        "/signup",
        data={"username": f"new_{role}", "password": "password123",
              "confirm_password": "password123", "role": role,
              "invitation_code": "invite-123"},
    )
    assert good.status_code == 302


def test_ta_question_form_validation_and_create(app_env):
    _, _, clients, _ = app_env
    client = clients["ta"]
    assert client.get("/questions/new").status_code == 200
    empty = client.post("/questions/new", data={"course": "Math"})
    assert b"complete every field" in empty.data
    data = {
        "course": "Math", "week": "0", "question": "Q", "a": "A", "b": "B",
        "c": "C", "d": "D", "correct": "a", "explanation": "Because",
    }
    invalid_week = client.post("/questions/new", data=data)
    assert b"positive number" in invalid_week.data
    data["week"] = "1"
    created = client.post("/questions/new", data=data)
    assert created.status_code == 302
    assert "/my-questions" in created.headers["Location"]
    assert client.get("/my-questions").status_code == 200


def test_ta_can_submit_and_delete_own_draft(app_env):
    _, database, clients, users = app_env
    client = clients["ta"]
    db = database.get_db()
    draft = db.execute(
        "SELECT id FROM questions WHERE status='draft' AND author_id=?",
        (users["ta"],),
    ).fetchone()["id"]
    db.close()
    assert client.post(f"/questions/{draft}/submit").status_code == 302
    db = database.get_db()
    status = db.execute("SELECT status FROM questions WHERE id=?", (draft,)).fetchone()
    db.close()
    assert status["status"] == "pending"

    # Create a second draft and delete it.
    db = database.get_db()
    cursor = db.execute(
        """INSERT INTO questions
        (course,week,question,a,b,c,d,correct,explanation,status,author_id)
        VALUES('Math',1,'Delete me','A','B','C','D','a','Explanation','draft',?)""",
        (users["ta"],),
    )
    draft_id = cursor.lastrowid
    db.commit()
    db.close()
    assert client.post(f"/questions/{draft_id}/delete-draft").status_code == 302


def test_instructor_can_review_approve_and_publish(app_env):
    _, database, clients, _ = app_env
    client = clients["instructor"]
    assert client.get("/review").status_code == 200
    db = database.get_db()
    pending_id = db.execute(
        "SELECT id FROM questions WHERE status='pending'"
    ).fetchone()["id"]
    db.close()
    invalid = client.post(
        f"/questions/{pending_id}/decision", data={"status": "published"}
    )
    assert invalid.status_code == 400
    approved = client.post(
        f"/questions/{pending_id}/decision", data={"status": "approved"}
    )
    assert approved.status_code == 302
    assert client.get("/approved").status_code == 200
    published = client.post(f"/questions/{pending_id}/publish")
    assert published.status_code == 302
    db = database.get_db()
    status = db.execute(
        "SELECT status FROM questions WHERE id=?", (pending_id,)
    ).fetchone()["status"]
    db.close()
    assert status == "published"


def test_instructor_can_reject_pending_question(app_env):
    _, database, clients, _ = app_env
    db = database.get_db()
    qid = db.execute("SELECT id FROM questions WHERE status='pending'").fetchone()["id"]
    db.close()
    response = clients["instructor"].post(
        f"/questions/{qid}/decision", data={"status": "rejected"}
    )
    assert response.status_code == 302


def test_admin_can_list_and_change_non_admin_role(app_env):
    _, database, clients, users = app_env
    client = clients["admin"]
    assert client.get("/admin/users").status_code == 200
    response = client.post(
        "/admin/users", data={"user_id": users["student"], "role": "ta"}
    )
    assert response.status_code == 302
    db = database.get_db()
    role = db.execute(
        "SELECT role FROM users WHERE id=?", (users["student"],)
    ).fetchone()["role"]
    db.close()
    assert role == "ta"


def test_admin_cannot_change_self_or_admin_role(app_env):
    _, database, clients, users = app_env
    client = clients["admin"]
    self_change = client.post(
        "/admin/users", data={"user_id": users["admin"], "role": "student"}
    )
    assert self_change.status_code == 302
    db = database.get_db()
    cursor = db.execute(
        "INSERT INTO users(username,password,role) VALUES('other_admin','x','admin')"
    )
    other_admin_id = cursor.lastrowid
    db.commit()
    db.close()
    protected = client.post(
        "/admin/users", data={"user_id": other_admin_id, "role": "student"}
    )
    assert protected.status_code == 302
    bad_role = client.post(
        "/admin/users", data={"user_id": users["student"], "role": "admin"}
    )
    assert bad_role.status_code == 400


def test_admin_invalid_user_id_and_missing_user(app_env):
    _, _, clients, _ = app_env
    client = clients["admin"]
    assert client.post("/admin/users", data={"user_id": "not-number", "role": "ta"}).status_code == 400
    assert client.post("/admin/users", data={"user_id": "99999", "role": "ta"}).status_code == 404


def test_quiz_invalid_input_and_get_page(app_env):
    _, _, clients, _ = app_env
    client = clients["student"]
    assert client.get("/quiz").status_code == 200
    response = client.post("/quiz", data={"course": "", "week": "0"})
    assert response.status_code == 200
    assert b"valid week" in response.data


def test_quiz_requires_all_answers_before_deadline(app_env):
    _, _, clients, _ = app_env
    client = clients["student"]
    start = client.post("/quiz", data={"course": "Math", "week": "1"})
    attempt_url = start.headers["Location"]
    response = client.post(attempt_url, data={"time_expired": "0"})
    assert response.status_code == 200
    assert b"answer every question" in response.data


def test_quiz_expired_submission_is_accepted(app_env):
    _, database, clients, _ = app_env
    client = clients["student"]
    start = client.post("/quiz", data={"course": "Math", "week": "1"})
    attempt_url = start.headers["Location"]
    db = database.get_db()
    attempt_id = int(attempt_url.rsplit("/", 1)[-1])
    rows = db.execute(
        "SELECT question_id FROM quiz_attempt_questions WHERE attempt_id=?",
        (attempt_id,),
    ).fetchall()
    answers = {str(row["question_id"]): "a" for row in rows}
    db.close()
    response = client.post(
        attempt_url, data={"time_expired": "1", **answers}
    )
    assert response.status_code == 302


def test_student_result_history_and_missing_attempt(app_env):
    _, _, clients, _ = app_env
    client = clients["student"]
    assert client.get("/history").status_code == 200
    assert client.get("/result/99999").status_code == 404
    assert client.get("/quiz/99999").status_code == 404


def test_database_connection_wrapper_methods(app_env):
    _, database, _, _ = app_env
    raw = sqlite3.connect(":memory:")
    wrapper = database.DatabaseConnection(raw)
    wrapper.execute("CREATE TABLE sample(value TEXT)")
    wrapper.execute("INSERT INTO sample(value) VALUES (?)", ("one",))
    wrapper.executemany(
        "INSERT INTO sample(value) VALUES (?)", [("two",), ("three",)]
    )
    wrapper.commit()
    assert wrapper.execute("SELECT COUNT(*) AS n FROM sample").fetchone()["n"] == 3
    wrapper.rollback()
    wrapper.close()


def test_choose_questions_and_score_edge_cases():
    from quiz_logic import calculate_score, choose_questions

    assert choose_questions([], 10) == []
    assert calculate_score(0, 0) == 0
    assert calculate_score(1, 3) == 33
    assert calculate_score(2, 3) == 67
