"""Executable Gherkin scenarios for the student quiz workflow."""
import pytest
from pytest_bdd import scenarios, given, when, then, parsers
from werkzeug.security import generate_password_hash

scenarios("../features/quiz_workflow.feature")


@pytest.fixture
def quiz_app(tmp_path, monkeypatch):
    import database

    monkeypatch.setattr(database, "USE_POSTGRES", False)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "gherkin-quiz-tests.db")

    import app as app_module

    app_module.app.config.update(TESTING=True, SECRET_KEY="gherkin-test-secret")
    app_module.init_db()
    db = database.get_db()
    cursor = db.execute(
        "INSERT INTO users(username, password, role) VALUES (?, ?, 'student')",
        ("gherkin_student", generate_password_hash("password123")),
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
        client.post("/login", data={"username": "gherkin_student", "password": "password123"})
        yield client, database


@given("a student is signed in", target_fixture="signed_in_student")
def signed_in_student(quiz_app):
    return {"client": quiz_app[0], "database": quiz_app[1]}


@when("the student opens the dashboard")
def open_dashboard(signed_in_student):
    signed_in_student["response"] = signed_in_student["client"].get("/dashboard")


@then("the dashboard is available")
def dashboard_available(signed_in_student):
    assert signed_in_student["response"].status_code == 200


@when(parsers.parse("the student starts a quiz for {course} week {week}"))
def start_quiz(signed_in_student, course, week):
    signed_in_student["response"] = signed_in_student["client"].post(
        "/quiz", data={"course": course, "week": week}
    )


@then("a new quiz attempt is created")
def attempt_created(signed_in_student):
    response = signed_in_student["response"]
    assert response.status_code == 302
    assert "/quiz/" in response.headers["Location"]
    signed_in_student["attempt_url"] = response.headers["Location"]


@then("the quiz contains ten questions")
def quiz_has_ten_questions(signed_in_student):
    response = signed_in_student["client"].get(signed_in_student["attempt_url"])
    assert response.status_code == 200
    assert response.data.count(b"Question ") >= 10


@given("only nine questions are published for Mathematics week 1")
def only_nine_published(signed_in_student):
    db = signed_in_student["database"].get_db()
    db.execute(
        "UPDATE questions SET status='draft' WHERE id=(SELECT MIN(id) FROM questions)"
    )
    db.commit()
    db.close()


@then("the application explains that ten published questions are required")
def ten_required(signed_in_student):
    assert signed_in_student["response"].status_code == 200
    assert b"There are only 9 published questions" in signed_in_student["response"].data


@when("the student starts and submits a quiz with correct answers")
def submit_correct_quiz(signed_in_student):
    client, database = signed_in_student["client"], signed_in_student["database"]
    start = client.post("/quiz", data={"course": "Mathematics", "week": "1"})
    assert start.status_code == 302
    attempt_url = start.headers["Location"]
    db = database.get_db()
    attempt = db.execute("SELECT id FROM quiz_attempts ORDER BY id DESC LIMIT 1").fetchone()
    rows = db.execute(
        "SELECT question_id FROM quiz_attempt_questions WHERE attempt_id=?",
        (attempt["id"],),
    ).fetchall()
    db.close()
    answers = {str(row["question_id"]): "a" for row in rows}
    signed_in_student["response"] = client.post(
        attempt_url, data={"time_expired": "0", **answers}, follow_redirects=True
    )


@then("the result shows a score of 100 percent")
def score_is_one_hundred(signed_in_student):
    assert signed_in_student["response"].status_code == 200
    assert b"100" in signed_in_student["response"].data
    assert b"Answer review" in signed_in_student["response"].data


@given("two different students have separate quiz attempts", target_fixture="two_student_attempts")
def two_student_attempts(quiz_app):
    client, database = quiz_app
    db = database.get_db()
    db.execute(
        "INSERT INTO users(username, password, role) VALUES (?, ?, 'student')",
        ("gherkin_second", generate_password_hash("password456")),
    )
    db.commit()
    db.close()
    from app import app
    second = app.test_client()
    login = second.post(
        "/login", data={"username": "gherkin_second", "password": "password456"}
    )
    assert login.status_code == 302
    first = client.post("/quiz", data={"course": "Mathematics", "week": "1"})
    second_response = second.post(
        "/quiz", data={"course": "Mathematics", "week": "1"}
    )
    assert first.status_code == second_response.status_code == 302
    return {"first_url": first.headers["Location"], "second": second}


@when("the second student opens the first student's quiz")
def second_opens_first_attempt(two_student_attempts):
    two_student_attempts["response"] = two_student_attempts["second"].get(
        two_student_attempts["first_url"]
    )


@then("access to the first student's quiz is denied")
def access_denied(two_student_attempts):
    assert two_student_attempts["response"].status_code == 404
