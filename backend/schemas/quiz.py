"""Schemas for Gemini AI insights, explanations, quizzes, and student progress."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class MisconceptionAnalysisRequest(BaseModel):
    assessment_id: str = Field(..., min_length=1, max_length=64)
    concept: str = Field(..., min_length=1, max_length=120)


class MisconceptionAnalysisOutput(BaseModel):
    """Structured JSON output validated from Gemini misconception analysis."""

    possible_misconception: str = Field(..., min_length=5)
    supporting_evidence: str = Field(..., min_length=5)
    teaching_recommendation: str = Field(..., min_length=5)
    classroom_activity: str = Field(..., min_length=5)
    follow_up_exercise: str = Field(..., min_length=5)


class InsightRecord(MisconceptionAnalysisOutput):
    insight_id: str
    assessment_id: str
    concept: str
    total_attempts: int
    correct_attempts: int
    incorrect_attempts: int
    accuracy: float
    created_at: str


class ConceptExplainRequest(BaseModel):
    concept: str = Field(..., min_length=1, max_length=120)
    student_id: Optional[str] = None


class SolvedProblem(BaseModel):
    problem: str
    solution_steps: list[str]
    final_answer: str


class ConceptExplanationOutput(BaseModel):
    """Structured JSON output validated from Gemini concept explanation."""

    concept: str
    simple_explanation: str
    step_by_step: list[str] = Field(..., min_length=2)
    practical_examples: list[str] = Field(..., min_length=1)
    solved_problems: list[SolvedProblem] = Field(..., min_length=1)
    common_mistakes: list[str] = Field(..., min_length=1)


class QuizQuestion(BaseModel):
    question: str = Field(..., min_length=5)
    options: list[str] = Field(..., min_length=2, max_length=6)
    correct_answer: str = Field(..., min_length=1)
    explanation: str = Field(..., min_length=5)
    misconception_target: str = Field(..., min_length=3)


class GeneratedQuizOutput(BaseModel):
    """Structured JSON output validated from Gemini quiz generation."""

    concept: str
    difficulty: Literal["beginner", "intermediate", "advanced"]
    questions: list[QuizQuestion] = Field(..., min_length=5, max_length=10)


class PracticeGenerateRequest(BaseModel):
    concept: str = Field(..., min_length=1, max_length=120)
    num_questions: int = Field(default=5, ge=5, le=10)
    difficulty: Literal["beginner", "intermediate", "advanced"] = "beginner"
    focus_mistakes: bool = False


class PracticeSubmitAnswer(BaseModel):
    question_index: int = Field(..., ge=0)
    selected_answer: str = Field(..., min_length=1)


class PracticeSubmitRequest(BaseModel):
    quiz_id: str = Field(..., min_length=1)
    answers: list[PracticeSubmitAnswer] = Field(..., min_length=1)


class QuestionFeedback(BaseModel):
    question_index: int
    question: str
    selected_answer: str
    correct_answer: str
    is_correct: bool
    explanation: str
    ai_coaching_tip: Optional[str] = None


class PracticeSubmitResponse(BaseModel):
    attempt_id: str
    quiz_id: str
    concept: str
    total_questions: int
    correct_count: int
    score: float
    feedback: list[QuestionFeedback]
    baseline_accuracy: Optional[float] = None
    latest_accuracy: float
    improvement_delta: Optional[float] = None


class MistakeRecord(BaseModel):
    source: Literal["assessment", "practice"]
    assessment_or_quiz_id: str
    concept: str
    question: str
    submitted_answer: str
    correct_answer: str
    timestamp: str


class ConceptProgressItem(BaseModel):
    concept: str
    baseline_accuracy: float
    latest_accuracy: float
    improvement_delta: float
    mastery_level: str
    practice_attempts: int
    needs_further_practice: bool
    updated_at: str
