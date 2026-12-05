import unittest
from unittest.mock import patch

from scripts.resilience_test import choose_instance, collect_samples, percentile


class ResilienceTestHelpers(unittest.TestCase):
    def test_selects_only_an_in_service_healthy_instance(self):
        group = {
            "Instances": [
                {"InstanceId": "i-1", "LifecycleState": "InService"},
                {"InstanceId": "i-2", "LifecycleState": "InService"},
                {"InstanceId": "i-3", "LifecycleState": "Pending"},
            ]
        }
        targets = [
            {"Target": {"Id": "i-1"}, "TargetHealth": {"State": "healthy"}},
            {"Target": {"Id": "i-2"}, "TargetHealth": {"State": "healthy"}},
            {"Target": {"Id": "i-3"}, "TargetHealth": {"State": "initial"}},
        ]

        self.assertEqual(choose_instance(group, targets), ("i-1", 2, 2))

    def test_refuses_to_test_without_two_healthy_targets(self):
        group = {
            "Instances": [
                {"InstanceId": "i-1", "LifecycleState": "InService"},
                {"InstanceId": "i-2", "LifecycleState": "InService"},
            ]
        }
        targets = [
            {"Target": {"Id": "i-1"}, "TargetHealth": {"State": "healthy"}},
            {"Target": {"Id": "i-2"}, "TargetHealth": {"State": "unhealthy"}},
        ]

        with self.assertRaisesRegex(RuntimeError, "at least two"):
            choose_instance(group, targets)

    def test_percentile_uses_nearest_rank_and_handles_empty_input(self):
        self.assertEqual(percentile([30, 10, 20], 0.95), 30)
        self.assertIsNone(percentile([], 0.95))

    @patch("scripts.resilience_test.time.sleep")
    @patch("scripts.resilience_test.sample_request")
    def test_collect_samples_takes_exactly_the_requested_number(
        self, sample_request, sleep
    ):
        sample_request.side_effect = [(200, 1.0), (200, 2.0), (503, 3.0)]

        samples = collect_samples("http://example.test", 3, 0.25)

        self.assertEqual(samples, [(200, 1.0), (200, 2.0), (503, 3.0)])
        self.assertEqual(sample_request.call_count, 3)
        self.assertEqual(sleep.call_count, 2)


if __name__ == "__main__":
    unittest.main()
