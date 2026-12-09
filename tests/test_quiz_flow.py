import pytest
from werkzeug.security import generate_password_hash


@pytest.fixture
def quiz_app(tmp_path, monkeypatch):
    import database

    # Always use an isolated SQLite database in tests, never a configured live database.
    monkeypatch.setattr(database, "USE_POSTGRES", False)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "quiz-tests.db")

    import app as app_module

    app_module.app.config.update(TESTING=True, SECRET_KEY="test-secret-key")
    app_module.init_db()

    db = database.get_db()
    cursor = db.execute(
        "INSERT INTO users(username, password, role) VALUES (?, ?, 'student')",
        ("student_test", generate_password_hash("password123")),
    )
    student_id = cursor.lastrowid
    for number in range(10):
        db.execute(
            """INSERT INTO questions
               (course, week, question, a, b, c, d, correct, explanation, status, author_id)
               VALUES (?, 1, ?, 'Correct', 'Wrong 1', 'Wrong 2', 'Wrong 3',
                       'a', 'Because A is correct.', 'published', ?)""",
            ("Mathematics", f"Question {number + 1}", student_id),
        )
    db.commit()
    db.close()

    with app_module.app.test_client() as client:
        client.post("/login", data={"username": "student_test", "password": "password123"})
        yield client, database


def test_student_can_generate_take_and_submit_timed_quiz(quiz_app):
    client, database = quiz_app

    response = client.post("/quiz", data={"course": " mathematics ", "week": "1"})
    assert response.status_code == 302
    attempt_url = response.headers["Location"]
    assert "/quiz/" in attempt_url

    response = client.get(attempt_url)
    assert response.status_code == 200
    assert b"Question 1" in response.data

    db = database.get_db()
    attempt = db.execute("SELECT id FROM quiz_attempts").fetchone()
    questions = db.execute(
        "SELECT question_id FROM quiz_attempt_questions WHERE attempt_id=?",
        (attempt["id"],),
    ).fetchall()
    db.close()
    answers = {str(row["question_id"]): "a" for row in questions}

    response = client.post(
        attempt_url,
        data={"time_expired": "0", **answers},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"100" in response.data
    assert b"Answer review" in response.data


def test_quiz_requires_ten_published_questions_for_same_course_and_week(quiz_app):
    client, database = quiz_app
    db = database.get_db()
    db.execute(
        "UPDATE questions SET status='draft' WHERE id=(SELECT MIN(id) FROM questions)"
    )
    db.commit()
    db.close()

    response = client.post(
        "/quiz",
        data={"course": "Mathematics", "week": "1"},
    )
    assert response.status_code == 200
    assert b"There are only 9 published questions" in response.data


def test_completed_quiz_cannot_be_submitted_twice(quiz_app):
    client, database = quiz_app
    response = client.post("/quiz", data={"course": "Mathematics", "week": "1"})
    attempt_url = response.headers["Location"]

    db = database.get_db()
    attempt = db.execute("SELECT id FROM quiz_attempts").fetchone()
    questions = db.execute(
        "SELECT question_id FROM quiz_attempt_questions WHERE attempt_id=?",
        (attempt["id"],),
    ).fetchall()
    db.close()
    answers = {str(row["question_id"]): "a" for row in questions}

    response = client.post(attempt_url, data={"time_expired": "0", **answers})
    assert response.status_code == 302

    response = client.post(attempt_url, data={"time_expired": "0", **answers})
    assert response.status_code == 404
