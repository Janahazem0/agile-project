# Practice Quiz Bank

A Flask-based question bank and timed quiz application for students, teaching assistants (TAs), and instructors.

## MVP workflows

1. **Question authoring:** TAs create multiple-choice questions with four options, a correct answer, explanation, course, and week. New questions begin as drafts and can be submitted for review.
2. **Review and publishing:** Instructors review pending questions and approve or reject them. Approval is deliberately separate from publishing: only an instructor's explicit Publish action makes an approved question available to students.
3. **Timed practice:** Students choose a course and week. A quiz is generated only when at least 10 published questions exist for that course/week. Each attempt contains 10 questions and is timed for 15 minutes; the server enforces the deadline.
4. **Results and history:** The app calculates a score, shows answer review and explanations, and stores each student's attempt history. Attempts and answers are associated with the owning student and attempt, so students cannot open another student's quiz or result.
5. **Accounts and roles:** Student, TA, Instructor, and Admin roles are supported. TA and Instructor sign-up requires the corresponding invitation code. Admins can manage non-admin roles.

## Technology

- Python 3.11+
- Flask
- SQLite for local development and isolated automated tests
- PostgreSQL (via `DATABASE_URL`) for persistent deployment data
- pytest, pytest-bdd, pytest-cov, and Ruff
- HTML templates, CSS, and JavaScript

## Run locally

1. Install Python 3.11 or newer.
2. Create and activate a virtual environment.
3. Install dependencies:

   ```bash
   python -m pip install -r requirements.txt
   ```

4. Configure environment variables as needed. For local SQLite development, no database URL is required. For PostgreSQL, set `DATABASE_URL`. Set a strong `SECRET_KEY` for non-test use.
5. Start the app:

   ```bash
   python app.py
   ```

6. Open `http://127.0.0.1:5000`.

## Deployment

The Flask application is deployed on Vercel. Configure the following in the Vercel project environment settings:

- `DATABASE_URL`: persistent PostgreSQL connection string (for example, the connected Neon database).
- `SECRET_KEY`: a strong random secret used to sign sessions.
- `TA_INVITE_CODE` and `INSTRUCTOR_INVITE_CODE`: private invitation codes for staff registration.

Use the production environment settings and redeploy after changing them. Do not commit secrets or `.env` files. Confirm the deployment's configured database and environment variables in Vercel before relying on production persistence.

## Quality checks

Install dependencies, then run:

```bash
python -m ruff check app.py database.py quiz_logic.py tests
python -m pytest -q --cov=app --cov=database --cov=quiz_logic --cov-report=term-missing
```

The Gherkin feature file at `features/quiz_workflow.feature` is executed through pytest-bdd as part of the test suite. GitHub Actions runs lint and tests on pushes to `main` and the submission-readiness branch, and on pull requests to `main`.

**Coverage target:** the course requirement is at least 80% coverage. The CI report measures coverage for the Flask app, database layer, and quiz logic. Check the actual report from the latest successful run; do not claim the target is met unless the measured percentage is at least 80%.

## Project rules and key acceptance criteria

- Only TAs create and submit questions.
- Only Instructors review and publish questions.
- An approved question is not student-visible until explicitly published.
- A quiz requires at least 10 published questions for the selected course and week.
- Each quiz contains 10 unique questions.
- Quiz attempts last 15 minutes, with the deadline enforced server-side.
- Each attempt belongs to one student; another student cannot access its quiz or result.
- A completed attempt cannot be submitted a second time.

## Repository structure

- `app.py` — Flask routes, authentication, authorization, and workflows.
- `database.py` — SQLite/PostgreSQL connection and schema initialization.
- `quiz_logic.py` — question selection and score calculation.
- `templates/` and `static/` — user interface.
- `tests/` — pytest unit/integration tests and executable pytest-bdd scenarios.
- `features/` — Gherkin behavior specifications.
- `docs/` — Definition of Done, retrospective, user feedback, AI use, and demo checklist.
- `.github/workflows/ci.yml` — CI quality checks.

## Course evidence still maintained by the team

The team must keep the Jira board current (15 or more stories with Given-When-Then acceptance criteria, Sprint goals, and a burndown or velocity chart), record actual Sprint 4 retrospective actions and feedback from at least three real users, and ensure each member has attributable commits and can explain their own work. Templates are provided in `docs/`; they must be completed with truthful team evidence.
