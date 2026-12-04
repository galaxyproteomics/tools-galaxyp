import unittest

from validate_composition import check_run_coverage, check_single_spectrum_runs


class CheckRunCoverageTest(unittest.TestCase):
    def test_exact_unique_match_passes(self):
        errors, warnings = check_run_coverage({"run1", "run2"}, ["run1", "run2"], True)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_missing_run_errors_when_spectra_used(self):
        errors, _ = check_run_coverage({"run1"}, ["other"], True)
        self.assertEqual(len(errors), 1)
        self.assertIn("run1", errors[0])

    def test_missing_run_warns_when_spectra_unused(self):
        errors, warnings = check_run_coverage({"run1"}, ["other"], False)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 2)
        self.assertIn("run1", warnings[0])

    def test_prefix_binding_errors_when_spectra_used(self):
        errors, _ = check_run_coverage({"run1"}, ["run10"], True)
        self.assertEqual(len(errors), 1)
        self.assertIn("silently use", errors[0])

    def test_prefix_binding_without_exact_match(self):
        errors, _ = check_run_coverage({"run1"}, ["run1a", "run1b"], True)
        self.assertEqual(len(errors), 1)
        self.assertIn("silently use", errors[0])

    def test_exact_match_with_prefix_collision(self):
        errors, _ = check_run_coverage({"run1"}, ["run1", "run1a"], True)
        self.assertEqual(len(errors), 1)
        self.assertIn("pick one of them arbitrarily", errors[0])

    def test_prefix_binding_warns_when_spectra_unused(self):
        errors, warnings = check_run_coverage({"run1"}, ["run10"], False)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 2)

    def test_exact_match_with_prefix_collision_warns_when_spectra_unused(self):
        errors, warnings = check_run_coverage({"run1"}, ["run1", "run1a"], False)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 3)

    def test_missing_run_name_errors(self):
        errors, _ = check_run_coverage({None}, ["run1"], True)
        self.assertEqual(len(errors), 1)
        self.assertIn("run name", errors[0])

    def test_unreferenced_staged_spectrum_warns(self):
        _, warnings = check_run_coverage({"run1"}, ["run1", "run2"], True)
        self.assertEqual(len(warnings), 1)
        self.assertIn("run2", warnings[0])


class CheckSingleSpectrumRunsTest(unittest.TestCase):
    def test_one_or_no_run_passes(self):
        self.assertIsNone(check_single_spectrum_runs({"run1"}))
        self.assertIsNone(check_single_spectrum_runs({None}))
        self.assertIsNone(check_single_spectrum_runs(set()))

    def test_multiple_runs_fail(self):
        message = check_single_spectrum_runs({"run1", "run2"})
        self.assertIn("contains 2 runs", message)
        self.assertIn("run1", message)
        self.assertIn("run2", message)


if __name__ == "__main__":
    unittest.main()
