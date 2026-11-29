import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class DailyPipelineResilienceTests(unittest.TestCase):
    def test_daily_workflow_keeps_zh_stub_fallback_non_blocking(self):
        workflow = (ROOT / ".github" / "workflows" / "daily-content.yml").read_text(encoding="utf-8")

        self.assertIn("--fallback-mode stub", workflow)
        self.assertIn("scripts/check-cn-blog-sync.py --allow-stub", workflow)

    def test_quality_gate_does_not_hard_block_daily_on_dependent_pipeline_freshness(self):
        quality_gate = (ROOT / "scripts" / "quality-gate.py").read_text(encoding="utf-8")

        self.assertIn("--skip-home-sync-staleness", quality_gate)
        self.assertIn("--skip-daily-publish-staleness", quality_gate)
        self.assertIn("--allow-zero-published", quality_gate)
        self.assertIn("check-cn-blog-sync.py", quality_gate)
        self.assertIn("--allow-stub", quality_gate)

    def test_com_deploy_is_manual_only_until_production_cutover_approval(self):
        workflow = (ROOT / ".github" / "workflows" / "deploy-com-site.yml").read_text(encoding="utf-8")

        self.assertIn("workflow_dispatch:", workflow)
        self.assertNotIn("workflow_run:", workflow)

    def test_cn_deploy_is_manual_only_so_zero_publish_skip_never_auto_deploys(self):
        workflow = (ROOT / ".github" / "workflows" / "deploy-cn-site.yml").read_text(encoding="utf-8")

        self.assertIn("workflow_dispatch:", workflow)
        self.assertNotIn("workflow_run:", workflow)
        self.assertNotIn("github.event.workflow_run", workflow)

    def test_cloudflare_worker_assets_directory_is_declared(self):
        config = json.loads((ROOT / "wrangler.jsonc").read_text(encoding="utf-8"))

        self.assertEqual(config.get("name"), "localvram-site")
        self.assertEqual(config.get("assets", {}).get("directory"), "./dist")


if __name__ == "__main__":
    unittest.main()
