"""Gemini AI service for misconception analysis, explanations, quizzes, and feedback."""

from __future__ import annotations

import json
from typing import Any

from google import genai
from google.genai import types

from backend.config import get_settings
from backend.schemas.quiz import (
    ConceptExplanationOutput,
    GeneratedQuizOutput,
    MisconceptionAnalysisOutput,
)
from backend.utils.validators import validate_gemini_json


class GeminiConfigurationError(RuntimeError):
    """Raised when GEMINI_API_KEY is not configured."""


class GeminiService:
    """Backend-only Gemini API client returning validated structured educational JSON."""

    @property
    def is_configured(self) -> bool:
        return bool(get_settings().gemini_api_key.strip())

    def _generate_json(self, prompt: str, schema_cls: Any) -> Any:
        settings = get_settings()
        if not settings.gemini_api_key.strip():
            raise GeminiConfigurationError(
                "GEMINI_API_KEY is not configured. Add your Google AI Studio API key in .env to enable Gemini AI features."
            )

        client = genai.Client(api_key=settings.gemini_api_key.strip())
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.3,
            ),
        )
        raw_text = response.text or ""
        return validate_gemini_json(raw_text, schema_cls)

    def analyze_misconception(
        self,
        concept: str,
        total_attempts: int,
        correct_attempts: int,
        incorrect_attempts: int,
        accuracy: float,
        recurring_errors: list[dict[str, Any]],
        questions: list[dict[str, Any]],
    ) -> MisconceptionAnalysisOutput:
        """Analyze verified assessment evidence and return structured teaching recommendations."""
        prompt = f"""
You are an experienced DBMS and Computer Science university educator.
Analyze ONLY the verified assessment statistics below. Do NOT invent numbers or treat hypotheses as proven diagnoses (use cautious phrasing like "Students may confuse...").

Verified Evidence:
- Concept: {concept}
- Total Attempts: {total_attempts}
- Correct Attempts: {correct_attempts}
- Incorrect Attempts: {incorrect_attempts}
- Accuracy: {accuracy}%
- Recurring Incorrect Answers: {json.dumps(recurring_errors, ensure_ascii=False)}
- Assessment Questions & Options: {json.dumps(questions, ensure_ascii=False)}

Return strictly valid JSON with exactly these keys:
{{
  "possible_misconception": "string",
  "supporting_evidence": "string",
  "teaching_recommendation": "string",
  "classroom_activity": "string",
  "follow_up_exercise": "string"
}}
""".strip()
        return self._generate_json(prompt, MisconceptionAnalysisOutput)

    def explain_concept(
        self,
        concept: str,
        student_mistakes: list[dict[str, Any]],
    ) -> ConceptExplanationOutput:
        """Generate structured learning material for a weak concept."""
        prompt = f"""
You are a clear, supportive computer science tutor.
Create a beginner-friendly structured learning guide for the concept: "{concept}".
If the student has prior mistakes listed below, address those pitfalls explicitly.
Prior Mistakes: {json.dumps(student_mistakes, ensure_ascii=False)}

Return strictly valid JSON with exactly these keys:
{{
  "concept": "{concept}",
  "simple_explanation": "string",
  "step_by_step": ["step 1", "step 2", "..."],
  "practical_examples": ["example 1", "example 2"],
  "solved_problems": [
    {{
      "problem": "string",
      "solution_steps": ["step 1", "step 2"],
      "final_answer": "string"
    }}
  ],
  "common_mistakes": ["mistake 1", "mistake 2"]
}}
""".strip()
        return self._generate_json(prompt, ConceptExplanationOutput)

    def generate_practice_quiz(
        self,
        concept: str,
        num_questions: int,
        difficulty: str,
        student_mistakes: list[dict[str, Any]],
    ) -> GeneratedQuizOutput:
        """Generate 5-10 targeted MCQs and scenario questions addressing student gaps."""
        prompt = f"""
You are an educational assessment designer.
Generate exactly {num_questions} multiple-choice and scenario-based questions for the concept "{concept}" at "{difficulty}" difficulty.
Target these observed student mistakes when available: {json.dumps(student_mistakes, ensure_ascii=False)}

Every question MUST have 4 distinct options, and "correct_answer" MUST exactly match one string in "options".

Return strictly valid JSON with exactly these keys:
{{
  "concept": "{concept}",
  "difficulty": "{difficulty}",
  "questions": [
    {{
      "question": "string",
      "options": ["Option A", "Option B", "Option C", "Option D"],
      "correct_answer": "Option A",
      "explanation": "string",
      "misconception_target": "string"
    }}
  ]
}}
""".strip()
        quiz: GeneratedQuizOutput = self._generate_json(prompt, GeneratedQuizOutput)
        # Ensure each question's correct_answer exists in options
        for q in quiz.questions:
            if q.correct_answer not in q.options:
                raise ValueError(
                    f"Generated question correct_answer '{q.correct_answer}' is not present in options."
                )
        return quiz


gemini_service = GeminiService()
