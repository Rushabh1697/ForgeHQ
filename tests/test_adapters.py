import unittest
from dataclasses import replace

from forgehq.adapters import (
    Adapter,
    AdapterResult,
    AttemptRef,
    FakeAdapter,
    TaskRequest,
    UnsupportedOperation,
)


class AdapterContractTest(unittest.TestCase):
    def setUp(self):
        self.request = TaskRequest(
            ref=AttemptRef("project", "task", "attempt"),
            employee="worker",
            provider="Antigravity",
            capability="code",
            data_class="synthetic",
            title="Simulate implementation",
            criteria="Return mock evidence",
            checkpoint=None,
            simulation=True,
        )
        self.adapter: Adapter = FakeAdapter("Antigravity")

    def test_manifest_matches_offline_policy(self):
        manifest = self.adapter.discover()
        self.assertEqual(manifest.provider, "Antigravity")
        self.assertEqual(manifest.quota_group, FakeAdapter("Gemini").discover().quota_group)
        self.assertEqual(manifest.cost_ceiling_inr, 0)
        self.assertEqual(manifest.allowed_data_classes, {"synthetic"})
        self.assertIn("code", manifest.capabilities)
        self.assertTrue(manifest.supports_health)
        self.assertFalse(manifest.supports_usage)
        self.assertEqual(self.adapter.health(), "ready")

    def test_submit_is_idempotent_and_conflicting_payload_is_rejected(self):
        ref = self.adapter.submit(self.request)
        original = self.adapter.poll(ref)
        self.assertIsInstance(original, AdapterResult)
        self.assertEqual(original.outcome, "completed")
        self.assertEqual(self.adapter.submit(replace(self.request)), ref)
        with self.assertRaises(ValueError):
            self.adapter.submit(replace(self.request, title="Changed task"))
        self.assertEqual(self.adapter.poll(ref), original)

    def test_poll_requires_a_submitted_project_task_and_attempt(self):
        ref = self.adapter.submit(self.request)
        for field in ("project", "task", "attempt"):
            with self.subTest(field=field), self.assertRaises(KeyError):
                self.adapter.poll(replace(ref, **{field: "other"}))

    def test_scripted_results_are_project_scoped(self):
        result = AdapterResult("quota_exhausted", "Mock partial work")
        adapter = FakeAdapter("Antigravity", {("project", "task"): result})
        ref = adapter.submit(self.request)
        self.assertEqual(adapter.poll(ref), result)
        other = replace(self.request, ref=replace(ref, project="other"))
        other_ref = adapter.submit(other)
        self.assertEqual(adapter.poll(other_ref).outcome, "completed")

    def test_rejects_live_input_wrong_provider_and_disallowed_capability(self):
        qwen = FakeAdapter("Qwen")
        for adapter, request in (
            (self.adapter, replace(self.request, simulation=False)),
            (self.adapter, replace(self.request, data_class="confidential")),
            (qwen, self.request),
            (qwen, replace(self.request, provider="Qwen")),
        ):
            with self.subTest(request=request), self.assertRaises(ValueError):
                adapter.submit(request)
        with self.assertRaises(KeyError):
            self.adapter.poll(self.request.ref)

    def test_unsupported_operations_are_explicit(self):
        ref = self.adapter.submit(self.request)
        with self.assertRaisesRegex(UnsupportedOperation, "cancel"):
            self.adapter.cancel(ref)
        with self.assertRaisesRegex(UnsupportedOperation, "checkpoint"):
            self.adapter.checkpoint(ref)
        with self.assertRaisesRegex(UnsupportedOperation, "usage"):
            self.adapter.usage()
