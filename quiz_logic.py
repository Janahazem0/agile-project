import random

def choose_questions(questions, count=10):
    """Choose up to count unique published questions."""
    published = [question for question in questions if question["status"] == "published"]
    return random.sample(published, min(count, len(published)))

def calculate_score(correct_answers, total_questions):
    """Calculate percentage and round to the nearest whole number."""
    if total_questions <= 0:
        return 0
    return int((correct_answers / total_questions) * 100 + 0.5)
