Feature: Student quiz workflow
  Students can practise from the approved and published question bank while keeping each attempt private.

  Scenario: A signed-in student can open the dashboard
    Given a student is signed in
    When the student opens the dashboard
    Then the dashboard is available

  Scenario: A student can start a quiz with ten published questions
    Given a student is signed in
    When the student starts a quiz for Mathematics week 1
    Then a new quiz attempt is created
    And the quiz contains ten questions

  Scenario: A quiz cannot start with fewer than ten published questions
    Given a student is signed in
    And only nine questions are published for Mathematics week 1
    When the student starts a quiz for Mathematics week 1
    Then the application explains that ten published questions are required

  Scenario: A student can submit a quiz and see the score
    Given a student is signed in
    When the student starts and submits a quiz with correct answers
    Then the result shows a score of 100 percent

  Scenario: A student cannot open another student's attempt
    Given two different students have separate quiz attempts
    When the second student opens the first student's quiz
    Then access to the first student's quiz is denied
