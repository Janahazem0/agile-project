# ME Contribution: PQB1-62, PQB1-63, PQB1-64

## PQB1-62 Save Questions as Draft
Criteria: Given I am logged in as a TA, when I save a new question, then its status is draft.
Code: new_question in app.py
Test: test_ta_can_submit_and_delete_own_draft in tests/test_app_coverage.py

## PQB1-63 View Questions for Review
Criteria: Given a TA has submitted a question, when I open the review page, then the pending question and its author are listed.
Code: review in app.py
Test: test_instructor_can_review_approve_and_publish in tests/test_app_coverage.py

## PQB1-64 Approve or Reject Questions
Criteria: Given a question is pending, when I approve or reject it, then its status becomes approved or rejected.
Code: decision in app.py
Tests: test_instructor_can_review_approve_and_publish and test_instructor_can_reject_pending_question in tests/test_app_coverage.py

## Verification
I ran the app locally and checked each criterion.
