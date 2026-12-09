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


def test_each_student_gets_a_separate_quiz_attempt_and_private_answers(quiz_app):
    first_client, database = quiz_app

    db = database.get_db()
    cursor = db.execute(
        "INSERT INTO users(username, password, role) VALUES (?, ?, 'student')",
        ("student_second", generate_password_hash("password456")),
    )
    second_student_id = cursor.lastrowid
    first_student = db.execute(
        "SELECT id FROM users WHERE username='student_test'"
    ).fetchone()
    db.commit()
    db.close()

    from app import app as app_module
    second_client = app_module.test_client()
    login_response = second_client.post(
        "/login",
        data={"username": "student_second", "password": "password456"},
    )
    assert login_response.status_code == 302

    first_response = first_client.post(
        "/quiz", data={"course": "Mathematics", "week": "1"}
    )
    second_response = second_client.post(
        "/quiz", data={"course": "Mathematics", "week": "1"}
    )
    assert first_response.status_code == 302
    assert second_response.status_code == 302

    first_attempt_url = first_response.headers["Location"]
    second_attempt_url = second_response.headers["Location"]
    first_attempt_id = int(first_attempt_url.rsplit("/", 1)[-1])
    second_attempt_id = int(second_attempt_url.rsplit("/", 1)[-1])
    assert first_attempt_id != second_attempt_id

    db = database.get_db()
    first_attempt = db.execute(
        "SELECT student_id, completed FROM quiz_attempts WHERE id=?",
        (first_attempt_id,),
    ).fetchone()
    second_attempt = db.execute(
        "SELECT student_id, completed FROM quiz_attempts WHERE id=?",
        (second_attempt_id,),
    ).fetchone()
    assert first_attempt["student_id"] == first_student["id"]
    assert second_attempt["student_id"] == second_student_id
    assert first_attempt["completed"] == 0
    assert second_attempt["completed"] == 0

    first_questions = db.execute(
        "SELECT question_id FROM quiz_attempt_questions WHERE attempt_id=?",
        (first_attempt_id,),
    ).fetchall()
    first_answers = {
        str(row["question_id"]): "a" for row in first_questions
    }
    db.close()

    # Completing the first student's quiz must not alter the second student's attempt.
    response = first_client.post(
        first_attempt_url, data={"time_expired": "0", **first_answers}
    )
    assert response.status_code == 302

    db = database.get_db()
    second_attempt = db.execute(
        "SELECT student_id, completed FROM quiz_attempts WHERE id=?",
        (second_attempt_id,),
    ).fetchone()
    second_answers = db.execute(
        "SELECT answer FROM quiz_attempt_questions WHERE attempt_id=?",
        (second_attempt_id,),
    ).fetchall()
    assert second_attempt["student_id"] == second_student_id
    assert second_attempt["completed"] == 0
    assert all(row["answer"] == "" for row in second_answers)
    db.close()

    # One student cannot open the other student's quiz or result.
    assert second_client.get(first_attempt_url).status_code == 404
    assert second_client.get(
        f"/result/{first_attempt_id}"
    ).status_code == 404

