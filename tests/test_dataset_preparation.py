"""Regression checks for split leakage, archive containment, and temporal labels."""

import copy
import json
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipInfo

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'datasets'))
from prepare_available import archive_target, assign_splits, audit_images, image_audit, temporal_context
from prepared_loader import load_tracknet_window, scaled_points


class DatasetPreparationTests(unittest.TestCase):
    def test_cached_decode_is_reused_only_for_unchanged_file_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / 'image.png'
            cv2.imencode('.png', np.zeros((4, 6, 3), dtype=np.uint8))[1].tofile(str(path))
            with patch('prepare_available.BACKEND', root):
                cached = dict(path='image.png', **image_audit('image.png'))
                manifest = root / 'cache.jsonl'
                manifest.write_text(json.dumps(cached) + '\n', encoding='utf-8')
                with patch('prepare_available.image_audit', wraps=image_audit) as decoder:
                    same = [{'path': 'image.png'}]
                    audit_images(same, 1, manifest)
                    decoder.assert_not_called()
                    cv2.imencode('.png', np.ones((8, 10, 3), dtype=np.uint8))[1].tofile(str(path))
                    changed = [{'path': 'image.png'}]
                    audit_images(changed, 1, manifest)
                    decoder.assert_called_once()
                    self.assertNotEqual(changed[0]['sha256'], cached['sha256'])
                    self.assertEqual((changed[0]['width'], changed[0]['height']), (10, 8))

    def test_archive_paths_cannot_escape_destination(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ('../escape', '/escape', 'C:/escape', 'a\\..\\escape'):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    archive_target(Path(folder), ZipInfo(name))
            link = ZipInfo('link')
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            with self.assertRaises(ValueError):
                archive_target(Path(folder), link)
            self.assertEqual(archive_target(Path(folder), ZipInfo('game/1.jpg')),
                             Path(folder).resolve() / 'game/1.jpg')

    def test_group_splits_are_deterministic_and_keep_duplicates_together(self):
        rows = [{'group_id': f'g{i}', 'pixel_sha256': str(i)} for i in range(10)]
        rows.append({'group_id': 'g9', 'pixel_sha256': '0'})
        reversed_rows = list(reversed(copy.deepcopy(rows)))
        ratios = {'train': .7, 'validation': .15, 'test': .15}
        result = assign_splits(rows, 42, ratios)
        again = assign_splits(reversed_rows, 42, ratios)
        self.assertEqual(result['group_to_split'], again['group_to_split'])
        self.assertEqual(result['group_to_split']['g0'], result['group_to_split']['g9'])
        self.assertEqual(set(result['group_to_split'].values()), {'train', 'validation', 'test'})

    def test_temporal_context_does_not_bridge_clip_boundary_or_gap(self):
        rows = [{'clip_id': 'A', 'frame_idx': i, 'path': str(i), 'eligible': True, 'split': 'train'}
                for i in range(3)]
        lookup = {(r['clip_id'], r['frame_idx']): r for r in rows}
        self.assertEqual(temporal_context(rows[2], lookup), ['2', '1', '0'])
        self.assertIsNone(temporal_context(rows[1], lookup))
        lookup.pop(('A', 1))
        lookup[('B', 1)] = dict(rows[1], clip_id='B')
        self.assertIsNone(temporal_context(rows[2], lookup))

    def test_reviewed_video_links_are_kept_together(self):
        rows = [{'group_id': f'g{i}', 'pixel_sha256': str(i)} for i in range(10)]
        result = assign_splits(rows, 42, {'train': .7, 'validation': .15, 'test': .15},
                               linked_groups=[['g0', 'g1'], ['g1', 'g2']])
        self.assertEqual(result['independent_components'], 8)
        self.assertEqual(len({result['group_to_split'][f'g{i}'] for i in range(3)}), 1)

    def test_temporal_context_rejects_ineligible_or_other_split(self):
        rows = [{'clip_id': 'A', 'frame_idx': i, 'path': str(i), 'eligible': True, 'split': 'train'}
                for i in range(3)]
        lookup = {(r['clip_id'], r['frame_idx']): r for r in rows}
        rows[0]['split'] = 'test'
        self.assertIsNone(temporal_context(rows[2], lookup))
        rows[0].update(split='train', eligible=False)
        self.assertIsNone(temporal_context(rows[2], lookup))

    def test_absent_ball_stays_none_and_temporal_channel_order_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
            paths = []
            for i, color in enumerate(colors):
                path = f'{i}.png'
                cv2.imencode('.png', np.full((4, 6, 3), color, dtype=np.uint8))[1].tofile(str(Path(folder) / path))
                paths.append(path)
            record = dict(dataset='tracknet', eligible=True, temporal_context=paths, point_px=None,
                          visibility=0, trajectory_status=None, width=6, height=4)
            inputs, target = load_tracknet_window(record, size_wh=(3, 2), root=folder)
            self.assertEqual(inputs.shape, (9, 2, 3))
            self.assertEqual(inputs.dtype, np.float32)
            np.testing.assert_array_equal(inputs[:, 0, 0], [1, 0, 0, 0, 1, 0, 0, 0, 1])
            self.assertIsNone(target['point_px'])

    def test_resize_preserves_out_of_frame_keypoints_without_clamping(self):
        self.assertEqual(scaled_points([[100, 50], [-10, 120]], (200, 100), (100, 50)),
                         [[50, 25], [-5, 60]])


if __name__ == '__main__':
    unittest.main()
