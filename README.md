# Practice Question Bank

A Flask + SQLite web application for managing and practising multiple-choice questions.

## Features

1. **Question management:** TAs create MCQs with four options, one correct answer, an explanation, and course/week metadata. New questions are saved as drafts and can be submitted for review.
2. **Review and publishing:** Instructors review pending questions, approve or reject them, and publish approved questions.
3. **Quiz generation and taking:** Students select a course and week. The application selects 10 random published questions, records answers, and enforces a 15-minute timer on the server.
4. **Results and history:** The application calculates a percentage score, displays answers and explanations, and lists completed quiz attempts.
5. **Role and account management:** Public sign-up lets users choose Student, TA, or Instructor. No admin account is needed for normal project use.

## Technology

- Python 3.11+
- Flask
- SQLite
- HTML templates, CSS, and JavaScript
- pytest

## Run locally with SQLite

1. Create and activate a virtual environment.
2. Install dependencies:

   ```bash
   python -m pip install -r requirements.txt
   ```

3. Start the application:

   ```bash
   python app.py
   ```

4. Open `http://127.0.0.1:5000`.

The local SQLite database is created as `quiz_bank.db`.

## Deploy on Vercel

Vercel supports Flask directly and detects the top-level `app` object in `app.py`.

1. Push this repository to GitHub and connect it to Vercel as a Python/Flask project.
2. Set a `SECRET_KEY` environment variable in Vercel (recommended), then redeploy.
3. The app creates its SQLite database under `/tmp` on Vercel so the serverless function can write to it.

**Important limitation:** Vercel's `/tmp` storage is temporary and may be cleared or isolated between serverless instances. This SQLite-only deployment is suitable for a short demo, but accounts, questions, and quiz results are not guaranteed to persist. For permanent shared data, a persistent database is required.

## Run tests

```bash
python -m pytest -q
```

The test suite continues to use isolated SQLite databases so it can run in GitHub Actions without production credentials.

## Project structure

- `app.py` — Flask routes, authentication, role checks, and application workflows.
- `database.py` — SQLite connection and schema initialization.
- `quiz_logic.py` — random question selection and score calculation.
- `templates/` — HTML pages.
- `static/` — CSS, JavaScript, and image assets.
- `tests/` — automated tests.
- `features/` — Gherkin behaviour scenarios.
- `.github/workflows/ci.yml` — automated quality checks.

## Project rules

- Public self-registration always creates Student accounts.
- TA and Instructor accounts are provisioned by the project owner.
- Admins sign in through the normal login page and use **Manage users** to assign Student, TA, or Instructor roles.
- Only TAs create and submit questions.
- Only instructors review and publish questions.
- Students can take quizzes only from published questions.
- A quiz requires at least 10 published questions for the selected course and week.
- Each generated quiz contains 10 unique randomly selected questions.
- Quiz attempts are timed for 15 minutes; the server enforces the deadline.
# practice_quizbank


## Vercel deployment

This repository keeps the Flask application as the main app. Vercel detects the
top-level `app.py` and deploys Flask automatically; no custom build command or
output directory is required.

1. Import this GitHub repository in Vercel.
2. Leave the Framework Preset / Build Command / Output Directory at their
   automatic defaults.
3. Add `SECRET_KEY` in Vercel Project Settings → Environment Variables, then
   redeploy.
4. The Flask app remains the main site. The additional standalone HTML version
   from the second ZIP is preserved separately at `/standalone/`.

Static assets are copied to `public/static/` for Vercel's CDN, and the Flask
templates reference those same `/static/...` paths.

**Database note:** this project currently uses SQLite under `/tmp` on Vercel.
That storage is temporary and may be cleared or isolated between serverless
instances. It is suitable for a short demonstration only; use a persistent
hosted database before relying on shared accounts, questions, or quiz history.

Do not upload `.env` or real credentials. Configure `SECRET_KEY` only in
Vercel's Environment Variables.
