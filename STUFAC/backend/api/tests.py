from django.test import SimpleTestCase
from api.services import nlp_recommendation_engine


class SkillCoverageTests(SimpleTestCase):
    def test_exact_case_insensitive_matches(self):
        result = nlp_recommendation_engine.calculate_compatibility(
            [" python ", "REACT"], ["Python", "React", "SQL"]
        )
        self.assertEqual(result["match_score"], 67)
        self.assertEqual(result["missing_skills"], ["SQL"])

    def test_short_skills_are_not_substring_matches(self):
        result = nlp_recommendation_engine.calculate_compatibility(
            ["C", "Java"], ["React", "C++", "JavaScript"]
        )
        self.assertEqual(result["match_score"], 0)
        self.assertEqual(result["matched_skills"], [])

    def test_no_skills_or_requirements(self):
        self.assertEqual(nlp_recommendation_engine.calculate_compatibility([], ["Python"])["match_score"], 0)
        self.assertEqual(nlp_recommendation_engine.calculate_compatibility(["Python"], [])["match_score"], 0)

    def test_duplicate_requirements_count_once(self):
        result = nlp_recommendation_engine.calculate_compatibility(
            ["Python"], ["python", "Python", "SQL"]
        )
        self.assertEqual(result["match_score"], 50)

    def test_extract_skills_uses_word_boundaries(self):
        extracted = {
            item["skill_name"]
            for item in nlp_recommendation_engine.extract_skills_from_text(
                "Built services with JavaScript and C++.", "Python.docx"
            )
        }
        self.assertIn("JavaScript", extracted)
        self.assertIn("C++", extracted)
        self.assertIn("Python", extracted)
        self.assertTrue({"Java", "C"}.isdisjoint(extracted))
