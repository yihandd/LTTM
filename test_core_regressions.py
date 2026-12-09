"""CPU-only synthetic regressions. Run: python -B -m unittest test_core_regressions -v."""
import unittest

import numpy as np

from core.thickness import compute_thickness, compute_derived_metrics, validate_scale
from core.tissues import TISSUE_KEYS, TISSUE_ZH, canon_tissue, resolve_class_map


class ThicknessRegressionTests(unittest.TestCase):
    def test_calibration_rejects_invalid_values_even_without_masks(self):
        for scale in (0, -1, float('nan'), float('inf'), -float('inf'), '', 'abc', None, True):
            with self.subTest(scale=scale), self.assertRaises(ValueError):
                compute_thickness([], [], scale)
        self.assertEqual(validate_scale('0.25'), 0.25)

    def test_direction_is_explicit(self):
        mask = np.ones((2, 5), bool)
        self.assertEqual(compute_thickness([mask], [0], 0.5, 'col')['上表皮'], 1)
        self.assertEqual(compute_thickness([mask], [0], 0.5, 'row')['上表皮'], 2.5)
        with self.assertRaises(ValueError):
            compute_thickness([mask], [0], 1, 'typo')

    def test_masks_and_ids_are_validated(self):
        cases = [([np.ones((2, 2))], []),
                 ([], [0]),
                 ([np.ones((2, 2)), np.ones((1, 2))], [0, 1]),
                 ([np.ones((2, 2, 1))], [0]),
                 ([np.ones((0, 2))], [0]),
                 ([np.array([[0.5]])], [0]),
                 ([np.array([[np.nan]])], [0]),
                 ([np.array([['x']])], [0]),
                 ([np.ones((2, 2))], [4]),
                 ([np.ones((2, 2))], [0.5]),
                 ([np.ones((2, 2))], [True])]
        for masks, ids in cases:
            with self.subTest(ids=ids, shapes=[m.shape for m in masks]), self.assertRaises(ValueError):
                compute_thickness(masks, ids, 1)

    def test_invalid_explicit_class_maps_are_rejected(self):
        for mapping in ({}, {0: 'background'}, {0: TISSUE_KEYS[0], 1: TISSUE_KEYS[0]},
                        {0.5: TISSUE_KEYS[0]}, {True: TISSUE_KEYS[0]}):
            with self.subTest(mapping=mapping), self.assertRaises(ValueError):
                compute_thickness([np.ones((2, 2), bool)], [0], 1, class_map=mapping)

    def test_numeric_overflow_is_reported(self):
        with self.assertRaises(ValueError):
            compute_thickness([np.ones((2, 2), bool)], [0], 1e308)
        with self.assertRaises(ValueError):
            compute_derived_metrics(dict(zip(TISSUE_ZH.values(), [1e308] * 4)))

    def test_instance_union_and_no_premature_rounding(self):
        mask = np.ones((1, 10), bool)
        result = compute_thickness([mask, mask], [0, 0], .004)
        self.assertEqual(result['上表皮'], .004)
        self.assertIsNone(result['栅栏组织'])
        masks = [np.ones((1, 10), bool)] * 4
        result = compute_thickness(masks, [0, 1, 2, 3], .004)
        total, ratio, tight, loose = compute_derived_metrics(result)
        self.assertAlmostEqual(total, .016)
        self.assertEqual(ratio, 1)
        self.assertEqual(tight, 25)
        self.assertEqual(loose, 25)

    def test_absent_and_empty_tissues_are_unavailable(self):
        for result in (compute_thickness([], [], 1),
                       compute_thickness([np.zeros((2, 2), bool)], [0], 1)):
            self.assertTrue(all(value is None for value in result.values()))
            self.assertEqual(compute_derived_metrics(result), (None, None, None, None))
        partial = {'栅栏组织': 2., '海绵组织': 4.}
        self.assertEqual(compute_derived_metrics(partial), (None, .5, None, None))

    def test_paper_ratio_and_percentage_definitions(self):
        values = dict(zip(TISSUE_ZH.values(), [1., 2., 4., 3.]))
        self.assertEqual(compute_derived_metrics(values), (10., .5, 20., 40.))
        values['海绵组织'] = 0
        self.assertIsNone(compute_derived_metrics(values)[1])

    def test_derived_rejects_invalid_values(self):
        for value in (-1, float('nan'), float('inf'), True, '2'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                compute_derived_metrics({'上表皮': value})

    def test_semantics_follow_names_even_when_reversed(self):
        names = {0: 'lower_epidermis', 1: 'spongy_tissue',
                 2: 'palisade_tissue', 3: 'upper_epidermis'}
        mapping, source = resolve_class_map(names)
        self.assertEqual(source, 'names')
        result = compute_thickness([np.ones((3, 4), bool)], [0], 1, class_map=mapping)
        self.assertEqual(result['下表皮'], 3)
        self.assertIsNone(result['上表皮'])

    def test_unknown_or_duplicate_metadata_never_silently_falls_back(self):
        cases = [None, {}, {0: 'class_0'}, {0: 'upper', 1: 'upper'},
                 {0: 'lower_epidermis', 1: 'spongy', 2: 'palisade', 3: 'upper', 4: 'background'},
                 {0.5: 'upper'}, {True: 'upper'}, {0: 'upper', '0': 'lower'}]
        for names in cases:
            with self.subTest(names=names), self.assertRaises(ValueError):
                resolve_class_map(names)
        mapping, source = resolve_class_map(None, allow_order_fallback=True)
        self.assertEqual(source, 'order')
        self.assertEqual(tuple(mapping.values()), TISSUE_KEYS)

    def test_known_subset_json_ids_and_prefix_boundary(self):
        self.assertEqual(resolve_class_map({'2': 'Spongy Tissue'})[0], {2: 'spongy_tissue'})
        self.assertEqual(canon_tissue('upper_epi_v2'), 'upper_epidermis')
        self.assertIsNone(canon_tissue('uppermost_unknown'))
        self.assertIsNone(canon_tissue('lowercase'))


if __name__ == '__main__':
    unittest.main()
