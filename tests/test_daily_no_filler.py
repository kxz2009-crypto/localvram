import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
spec=importlib.util.spec_from_file_location('publish_daily_test',ROOT/'scripts/publish-content-queue.py')
publish=importlib.util.module_from_spec(spec)
spec.loader.exec_module(publish)
class DailyNoFillerTests(unittest.TestCase):
    def test_empty_review_queue_does_not_manufacture_a_daily_article(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);queue=root/'queue';(queue/'2026-09-20').mkdir(parents=True);blog=root/'blog';blog.mkdir()
            with patch.multiple(publish,QUEUE_ROOT=queue,BLOG_DIR=blog,LOG_FILE=root/'log.json',UPDATES_FILE=root/'updates.json'), patch.object(sys,'argv',['publish-content-queue.py','--queue-date','2026-09-20']), patch.dict(os.environ,{},clear=True), patch.object(publish,'build_daily_fallback_content') as fallback:
                publish.main()
                fallback.assert_not_called()
            self.assertEqual(list(blog.glob('*.md')),[])
            log_data = json.loads((root/'log.json').read_text())
            self.assertEqual(log_data['last_run']['published_count'],0)
            self.assertEqual(log_data['last_run']['status'],'skipped_no_candidates')
            self.assertFalse((root/'updates.json').exists())

    def test_zero_publish_preserves_previous_real_publish_timestamps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / 'queue'
            (queue / '2026-11-13').mkdir(parents=True)
            blog = root / 'blog'
            blog.mkdir()
            log_file = root / 'log.json'
            updates_file = root / 'updates.json'
            log_file.write_text(json.dumps({
                'version': '2026.02.26',
                'updated_at': '2026-11-12T07:33:51Z',
                'last_run': {'queue_date': '2026-11-12', 'published_count': 2, 'published': []},
                'history': [],
            }), encoding='utf-8')
            updates_file.write_text(json.dumps({
                'items': [{'date': '2026-11-12', 'published_posts': [{'slug': 'real-post', 'title': 'Real'}]}]
            }), encoding='utf-8')
            with patch.multiple(publish, QUEUE_ROOT=queue, BLOG_DIR=blog, LOG_FILE=log_file, UPDATES_FILE=updates_file), \
                 patch.object(sys, 'argv', ['publish-content-queue.py', '--queue-date', '2026-11-13', '--min-publish', '0']), \
                 patch.dict(os.environ, {}, clear=True):
                publish.main()
            log_data = json.loads(log_file.read_text(encoding='utf-8'))
            updates_data = json.loads(updates_file.read_text(encoding='utf-8'))
            self.assertEqual(log_data['updated_at'], '2026-11-12T07:33:51Z')
            self.assertEqual(log_data['last_run']['status'], 'skipped_no_candidates')
            self.assertEqual(updates_data['items'][0]['date'], '2026-11-12')
