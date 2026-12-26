# ADR-004: Gemini Decision models for typed judgments
Narrow yes/no, choice and rubric questions use the Gemini Decisions API (`gemini-decision-2`, fallback `-1`), which returns
calibrated probabilities and confidence with zero output tokens. Generative LLM JSON, Gemma self-consistency and a classical
classifier are kept as baselines for the research comparison. Selective prediction (abstain below a confidence threshold)
routes uncertain cases to humans. If the rubric (`score`) payload is rejected, the provider emulates it as an ordered `choice`
and computes the expected level.
