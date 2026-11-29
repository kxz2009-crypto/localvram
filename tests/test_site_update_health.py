import importlib.util
import json
import shutil
import sys
import unittest
import uuid
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "check-site-update-health.py"
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def load_module():
    spec = importlib.util.spec_from_file_location("check_site_update_health", MODULE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load module: {MODULE_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SiteUpdateHealthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module()

    def setUp(self):
        base_tmp = ROOT / ".tmp" / "unit-tests"
        base_tmp.mkdir(parents=True, exist_ok=True)
        self.tmp_dir = base_tmp / f"site-update-health-{uuid.uuid4().hex}"
        self.tmp_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def write_json(self, name, payload):
        path = self.tmp_dir / name
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def test_passes_when_home_sync_and_daily_publish_are_fresh(self):
        status = self.write_json("status.json", {"last_hardware_sync": "2026-04-24T05:43:44Z"})
        publish_log = self.write_json(
            "content-publish-log.json",
            {
                "updated_at": "2026-04-26T04:03:11Z",
                "last_run": {
                    "queue_date": "2026-04-26",
                    "published_count": 1,
                    "published": [
                        {
                            "slug": "daily-local-llm-benchmark-snapshot-2026-04-26",
                            "out_file": str(self.tmp_dir / "daily-local-llm-benchmark-snapshot-2026-04-26.md"),
                        }
                    ],
                },
            },
        )
        updates = self.write_json(
            "daily-updates.json",
            {"items": [{"date": "2026-04-26", "published_posts": [{"slug": "daily-local-llm-benchmark-snapshot-2026-04-26"}]}]},
        )
        (self.tmp_dir / "daily-local-llm-benchmark-snapshot-2026-04-26.md").write_text("---\ntitle: ok\n---\n", encoding="utf-8")

        report = self.mod.check_site_update_health(
            now_utc=self.mod.parse_iso_utc("2026-04-27T15:00:00Z"),
            status_file=status,
            content_publish_file=publish_log,
            daily_updates_file=updates,
            root_dir=self.tmp_dir,
        )

        self.assertEqual(report["result"], "ok")
        self.assertEqual(report["errors"], [])

    def test_fails_when_home_sync_is_stale_or_daily_publish_is_missing(self):
        status = self.write_json("status.json", {"last_hardware_sync": "2026-04-18T00:00:00Z"})
        publish_log = self.write_json(
            "content-publish-log.json",
            {
                "updated_at": "2026-04-20T00:00:00Z",
                "last_run": {
                    "queue_date": "2026-04-20",
                    "published_count": 0,
                    "published": [],
                },
            },
        )
        updates = self.write_json("daily-updates.json", {"items": [{"date": "2026-04-20", "published_posts": []}]})

        report = self.mod.check_site_update_health(
            now_utc=self.mod.parse_iso_utc("2026-04-27T15:00:00Z"),
            status_file=status,
            content_publish_file=publish_log,
            daily_updates_file=updates,
            root_dir=self.tmp_dir,
            max_home_sync_age_hours=192,
            max_daily_publish_age_hours=48,
        )

        self.assertEqual(report["result"], "failed")
        self.assertIn("home_sync_stale(age_hours=231.0, max_hours=192)", report["errors"])
        self.assertIn("daily_publish_stale(age_hours=183.0, max_hours=48)", report["errors"])
        self.assertIn("daily_publish_zero_published(queue_date=2026-04-20)", report["errors"])

    def test_can_report_stale_home_sync_without_failing_daily_publish(self):
        status = self.write_json("status.json", {"last_hardware_sync": "2026-04-18T00:00:00Z"})
        publish_log = self.write_json(
            "content-publish-log.json",
            {
                "updated_at": "2026-04-27T14:00:00Z",
                "last_run": {
                    "queue_date": "2026-04-27",
                    "published_count": 1,
                    "published": [
                        {
                            "slug": "daily-local-llm-benchmark-snapshot-2026-04-27",
                            "out_file": str(self.tmp_dir / "daily-local-llm-benchmark-snapshot-2026-04-27.md"),
                        }
                    ],
                },
            },
        )
        updates = self.write_json(
            "daily-updates.json",
            {"items": [{"date": "2026-04-27", "published_posts": [{"slug": "daily-local-llm-benchmark-snapshot-2026-04-27"}]}]},
        )
        (self.tmp_dir / "daily-local-llm-benchmark-snapshot-2026-04-27.md").write_text("---\ntitle: ok\n---\n", encoding="utf-8")

        report = self.mod.check_site_update_health(
            now_utc=self.mod.parse_iso_utc("2026-04-27T15:00:00Z"),
            status_file=status,
            content_publish_file=publish_log,
            daily_updates_file=updates,
            root_dir=self.tmp_dir,
            max_home_sync_age_hours=192,
            enforce_home_sync_staleness=False,
        )

        self.assertEqual(report["result"], "ok")
        self.assertEqual(report["home_sync"]["age_hours"], 231.0)
        self.assertFalse(report["inputs"]["enforce_home_sync_staleness"])
        self.assertEqual(report["errors"], [])

    def test_can_report_stale_daily_publish_and_zero_published_without_failing(self):
        status = self.write_json("status.json", {"last_hardware_sync": "2026-04-18T00:00:00Z"})
        publish_log = self.write_json(
            "content-publish-log.json",
            {
                "updated_at": "2026-04-20T00:00:00Z",
                "last_run": {
                    "queue_date": "2026-04-20",
                    "published_count": 0,
                    "published": [],
                },
            },
        )
        updates = self.write_json("daily-updates.json", {"items": [{"date": "2026-04-20", "published_posts": []}]})

        report = self.mod.check_site_update_health(
            now_utc=self.mod.parse_iso_utc("2026-04-27T15:00:00Z"),
            status_file=status,
            content_publish_file=publish_log,
            daily_updates_file=updates,
            root_dir=self.tmp_dir,
            enforce_home_sync_staleness=False,
            enforce_daily_publish_staleness=False,
            allow_zero_published=True,
        )

        self.assertEqual(report["result"], "ok")
        self.assertEqual(report["errors"], [])
        self.assertIn("daily_publish_stale(age_hours=183.0, max_hours=48)", report["warnings"])
        self.assertIn("daily_publish_zero_published(queue_date=2026-04-20)", report["warnings"])
        self.assertIn("daily_update_date_stale(age_days=7, max_days=2)", report["warnings"])

    def test_nov13_14_zero_publish_passes_when_zero_allowed_and_fails_in_strict_mode(self):
        status = self.write_json("status.json", {"last_hardware_sync": "2026-11-11T09:17:57Z"})
        publish_log = self.write_json(
            "content-publish-log.json",
            {
                "updated_at": "2026-11-12T07:33:51Z",
                "last_run_at": "2026-11-13T07:04:47Z",
                "last_run": {
                    "queue_date": "2026-11-13",
                    "status": "skipped_no_candidates",
                    "published_count": 0,
                    "published": [],
                },
            },
        )
        updates = self.write_json(
            "daily-updates.json",
            {"items": [{"date": "2026-11-12", "published_posts": [{"slug": "model-qwen3-vl-32b-vram-requirements-rtx-3090"}]}]},
        )

        decoupled = self.mod.check_site_update_health(
            now_utc=self.mod.parse_iso_utc("2026-11-14T07:05:00Z"),
            status_file=status,
            content_publish_file=publish_log,
            daily_updates_file=updates,
            root_dir=self.tmp_dir,
            enforce_home_sync_staleness=False,
            enforce_daily_publish_staleness=False,
            allow_zero_published=True,
        )
        self.assertEqual(decoupled["result"], "ok")
        self.assertEqual(decoupled["errors"], [])
        self.assertIn("daily_publish_zero_published(queue_date=2026-11-13)", decoupled["warnings"])

        strict = self.mod.check_site_update_health(
            now_utc=self.mod.parse_iso_utc("2026-11-14T07:05:00Z"),
            status_file=status,
            content_publish_file=publish_log,
            daily_updates_file=updates,
            root_dir=self.tmp_dir,
        )
        self.assertEqual(strict["result"], "failed")
        self.assertIn("daily_publish_zero_published(queue_date=2026-11-13)", strict["errors"])

    def test_nov18_and_nov25_benchmark_publish_unblocked_while_preserving_freshness_warnings(self):
        blog_file = self.tmp_dir / "model-qwen3-vl-32b-vram-requirements-rtx-3090.md"
        blog_file.write_text("---\ntitle: real post\n---\n", encoding="utf-8")
        publish_log = self.write_json(
            "content-publish-log.json",
            {
                "updated_at": "2026-11-12T07:33:51Z",
                "last_run": {
                    "queue_date": "2026-11-12",
                    "published_count": 2,
                    "published": [
                        {
                            "slug": "model-qwen3-vl-32b-vram-requirements-rtx-3090",
                            "out_file": str(blog_file),
                        }
                    ],
                },
            },
        )
        updates = self.write_json(
            "daily-updates.json",
            {"items": [{"date": "2026-11-12", "published_posts": [{"slug": "model-qwen3-vl-32b-vram-requirements-rtx-3090"}]}]},
        )

        for sync_iso, check_iso, expected_age_days in [
            ("2026-11-18T10:00:00Z", "2026-11-18T10:17:44Z", 6),
            ("2026-11-25T11:13:28Z", "2026-11-25T12:07:28Z", 13),
        ]:
            status = self.write_json("status.json", {"last_hardware_sync": sync_iso})
            report = self.mod.check_site_update_health(
                now_utc=self.mod.parse_iso_utc(check_iso),
                status_file=status,
                content_publish_file=publish_log,
                daily_updates_file=updates,
                root_dir=self.tmp_dir,
                enforce_home_sync_staleness=False,
                enforce_daily_publish_staleness=False,
                allow_zero_published=True,
            )
            self.assertEqual(report["result"], "ok")
            self.assertEqual(report["errors"], [])
            self.assertEqual(report["daily_updates"]["latest_date"], "2026-11-12")
            self.assertEqual(report["daily_updates"]["latest_date_age_days"], expected_age_days)
            self.assertTrue(any(w.startswith("daily_publish_stale(") for w in report["warnings"]))
            self.assertTrue(any(w.startswith("daily_update_date_stale(") for w in report["warnings"]))

    def test_structural_truthfulness_errors_still_block_even_when_staleness_is_decoupled(self):
        status = self.write_json("status.json", {"last_hardware_sync": "2026-11-25T11:13:28Z"})
        publish_log = self.write_json(
            "content-publish-log.json",
            {
                "updated_at": "2026-11-12T07:33:51Z",
                "last_run": {
                    "queue_date": "2026-11-12",
                    "published_count": 1,
                    "published": [
                        {
                            "slug": "missing-post",
                            "out_file": str(self.tmp_dir / "does-not-exist.md"),
                        }
                    ],
                },
            },
        )
        updates = self.write_json(
            "daily-updates.json",
            {"items": [{"date": "2026-11-12", "published_posts": [{"slug": "other-slug"}]}]},
        )

        report = self.mod.check_site_update_health(
            now_utc=self.mod.parse_iso_utc("2026-11-29T12:00:00Z"),
            status_file=status,
            content_publish_file=publish_log,
            daily_updates_file=updates,
            root_dir=self.tmp_dir,
            enforce_home_sync_staleness=False,
            enforce_daily_publish_staleness=False,
            allow_zero_published=True,
        )

        self.assertEqual(report["result"], "failed")
        self.assertIn("daily_publish_missing_blog_file(slug=missing-post)", report["errors"])
        self.assertIn("daily_publish_not_in_update_feed(slug=missing-post)", report["errors"])


if __name__ == "__main__":
    unittest.main()
