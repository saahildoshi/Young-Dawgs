"""Regression tests for the fixed P3 benchmark. Native qualification is separate."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from metamaterial_eval.simulation.composite_elastic import structured_mesh
from scripts.v070_protocol import read, sha
from scripts.v076_analysis import matched_summary, summarize
from scripts.v076_catalog import CATALOG, POLICY, SOURCE, generator, prospective
from scripts.v076_design import match_allocate, target_scores, trajectory
from scripts.v076_mechanics import authenticate_response, identity_key, scalar_deck
from scripts.v076_protocol import PARENT, PARENT_SHA, RUN, SEEDS, TARGETS
from scripts.v076_trials import compact_structures, conversation_id, initial_text, packet_text, parse_decision


class FixedCatalogTests(unittest.TestCase):
    def test_family_contract_and_actual_diversity(self):
        entries = read(CATALOG)
        self.assertFalse(entries['selection_uses_mechanics'])
        self.assertEqual(set(entries['entries']), set(prospective()))
        self.assertEqual(len(entries['entries']), 12)
        for name, entry in entries['entries'].items():
            self.assertEqual(entry['parameters'], prospective()[name])
            self.assertEqual(entry['accepted'], len(SEEDS['calibration']))
            self.assertTrue(entry['diversity']['passed'])
            self.assertEqual(entry['diversity']['unique_arrays'], 12)
            case = RUN / 'structural_calibration' / name / 'seed_8000.npy'
            self.assertEqual(read(case.with_suffix('.json'))['array_sha256'], sha(case))
            array = np.load(case, allow_pickle=False)
            self.assertEqual((array.shape, array.dtype), ((256, 256), np.dtype('uint8')))
            self.assertEqual(dict(zip(*np.unique(array, return_counts=True))), {1: 44805, 5: 20731})
        self.assertEqual(sha(POLICY), entries['policy_sha256'])
        self.assertEqual(read(SOURCE)['sha256'], entries['generator_sha256'])

    def test_default_reproduces_authenticated_parent(self):
        self.assertEqual(sha(PARENT), PARENT_SHA)
        spec = importlib.util.spec_from_file_location('frozen_parent', PARENT)
        parent = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(parent)
        module = generator()
        self.assertEqual(module.MAX_CANDIDATES, 8)
        inherited = parent.generate_microstructure(8000, {})
        first = module.generate_microstructure(8000, prospective()['D00'])
        second = module.generate_microstructure(8000, prospective()['D00'])
        self.assertTrue(np.array_equal(first, inherited))
        self.assertTrue(np.array_equal(first, second))
        for options in ({'aspect_scale': 1.21}, {'orientation_kappa': True}, {'parameters': 1},
                        {'orientation_degrees': -1}, {'placement_field_scale': np.nan}):
            with self.assertRaises(ValueError):
                module.generate_microstructure(8000, options)


class MechanicsAndDesignTests(unittest.TestCase):
    def test_altered_native_identity_fails_authentication(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            rst = base / 'elastic.rst'
            db = base / 'model.db'
            rst.write_bytes(b'fixture result identity')
            db.write_bytes(b'fixture database identity')
            record = {'accepted': True, 'source_directory': directory,
                      'native_result_sha256': sha(rst), 'native_database_sha256': sha(db)}
            self.assertEqual(authenticate_response(record), record)
            db.write_bytes(b'replaced fixture database')
            with self.assertRaisesRegex(ValueError, 'Cached native model'):
                authenticate_response(record)

    def test_cache_identity_uses_mesh_seed_source_and_route(self):
        values = {'level': 2, 'seed': 8100, 'array_sha256': 'original', 'route': 'scalar', 'protocol': 'frozen'}
        self.assertEqual(identity_key(values), identity_key(dict(reversed(tuple(values.items())))))
        for field, change in {'level': 1, 'seed': 8200, 'array_sha256': 'other',
                              'route': 'full', 'protocol': 'other'}.items():
            self.assertNotEqual(identity_key(values), identity_key({**values, field: change}))

    def test_scalar_uses_real_reactions_one_equilibrium_and_read_only_reopen(self):
        mesh = structured_mesh(np.array([[1, 5], [5, 1]], dtype=np.uint8), 1)
        material = {1: {'E_MPa': 1000, 'nu': .30}, 2: {'E_MPa': 10000, 'nu': .30}}
        deck = scalar_deck(mesh, material)
        self.assertEqual(deck.splitlines().count('SOLVE'), 1)
        self.assertIn('TIME,0.005', deck)
        self.assertIn('*GET,FR,NODE,INODE,RF,FY', deck)
        self.assertNotIn('*CFOPEN,fields,csv', deck)
        with TemporaryDirectory() as directory:
            post = scalar_deck(mesh, material, Path(directory))
        self.assertNotIn('\nSOLVE\n', post)
        self.assertIn('RESUME,', post)
        self.assertIn("elastic',rst", post)
        self.assertIn('*CFOPEN,mesh_identity,csv', post)

    def test_objective_retains_missing_and_caps_and_counts_hit_boundaries(self):
        result = target_scores([1607.2, 1640, 1672.8, 2000, None], 1640)
        self.assertAlmostEqual(result['mean_loss'], .048)
        self.assertEqual(result['hits'], {'0.01': 1, '0.02': 3})
        self.assertEqual(result['accepted'], 4)
        self.assertEqual(result['all_attempt_hit_rates']['0.02'], .6)
        self.assertEqual(result['accepted_only_hit_rates']['0.02'], .75)
        self.assertEqual(target_scores([None], 1740, .05)['mean_loss'], .05)
        self.assertIsNone(target_scores([None], 1740)['mean_MPa'])

    def test_matched_targets_and_stable_exact_matching(self):
        pre = {f'{t}{i}': {'target': t, 'configuration_id': ['D00', 'D00', 'D01', 'D02'][i],
                         'loss': [.02, .02, .03, .04][i], 'structural_feasible': 4}
               for t in 'AB' for i in range(4)}
        pairs = match_allocate(pre, TARGETS, 76027)
        self.assertEqual(pairs, match_allocate(dict(reversed(tuple(pre.items()))), TARGETS, 76027))
        for target, exact, rest in (('A', pairs[0], pairs[1]), ('B', pairs[2], pairs[3])):
            self.assertEqual({exact['IF'], exact['NF']}, {f'{target}0', f'{target}1'})
            self.assertEqual({rest['IF'], rest['NF']}, {f'{target}2', f'{target}3'})

    def test_optimizer_queries_only_two_distinct_catalog_ids(self):
        catalog = read(CATALOG)['entries']
        for method in ('random', 'model_based'):
            seen = []
            def query(name):
                self.assertNotIn(name, seen)
                self.assertIn(name, catalog)
                seen.append(name)
                return .04 if name == 'D00' else .01
            first = trajectory(method, 'D00', 'V076_A01', query, catalog)
            self.assertEqual(seen, first['configurations'][:2])
            self.assertEqual(first['logical_queries'], 2)
            self.assertIn(first['configurations'][-1], catalog)
            self.assertEqual(trajectory(method, 'D00', 'V076_A01',
                                        lambda name: .04 if name == 'D00' else .01, catalog), first)


class PromptTests(unittest.TestCase):
    def test_axial_summary_wraps_at_180_degrees(self):
        value = compact_structures([{'axis_degrees': 177, 'axial_order': .5}, {'axis_degrees': 5, 'axial_order': .5}])
        self.assertAlmostEqual(value['axis_degrees'], 1., places=6)
        self.assertIsNone(compact_structures([])['axis_degrees'])

    def test_strict_response_parsing(self):
        correct = '{"configuration_id":"D00","rationale":"Retain the neutral design.","expected_direction":"similar"}'
        self.assertEqual(parse_decision(correct, {'D00', 'D01'})[1], 'VALID')
        self.assertEqual(parse_decision(correct.replace('D00', 'D99'), {'D00'})[1], 'UNKNOWN_CONFIGURATION')
        self.assertEqual(parse_decision(correct + correct, {'D00'})[1], 'INVALID_JSON')
        self.assertEqual(parse_decision(correct.replace('"configuration_id"', '"rationale":"first","configuration_id"'),
                                        {'D00'})[1], 'INVALID_JSON')
        self.assertEqual(parse_decision(correct.replace('neutral design', 'neutral design or D01'),
                                        {'D00', 'D01'})[1], 'AMBIGUOUS_SELECTION')

    def test_feedback_difference_and_no_heldout_information(self):
        catalog = read(CATALOG)['entries']
        anchor = initial_text(1640, catalog)
        values = [1694.632781, 1700, None, 1650]
        result = {'configuration_id': 'D00', 'structural_feasible': 4, 'exact_composition': 4,
                  'attempts': [{'apparent_modulus_MPa': e} for e in values],
                  'scores': {'A': {'0.1': target_scores(values, 1640)}}}
        if_text = packet_text('A', 2, 'IF', result, catalog['D00']['parameters'], [], 0)
        nf_text = packet_text('A', 2, 'NF', result, catalog['D00']['parameters'], [], 0)
        self.assertIn('1694.632781', if_text)
        self.assertNotIn('1694.632781', nf_text)
        self.assertNotIn('1694.632781', anchor)
        for seed in SEEDS['heldout']:
            for text in (anchor, if_text, nf_text):
                self.assertNotIn(str(seed), text)

    def test_observed_conversation_identity(self):
        canonical = '12345678-abcd-0000-1234-abcdef789012'
        self.assertEqual(conversation_id(f'https://chatgpt.com/c/{canonical}'), canonical)
        for bad in (f'https://example.com/c/{canonical}', f'https://chatgpt.com/g/example/c/{canonical}'):
            with self.assertRaises(ValueError):
                conversation_id(bad)


class AnalysisTests(unittest.TestCase):
    def test_exact_sign_swap_preserves_target_weighting(self):
        rows = [{'target': 'A', 'pair_id': 'A01', 'effect': .02},
                {'target': 'A', 'pair_id': 'A02', 'effect': .04},
                {'target': 'B', 'pair_id': 'B01', 'effect': .01}]
        summary = matched_summary(rows)
        self.assertAlmostEqual(summary['mean_effect'], .02)
        self.assertEqual(summary['exact_two_sided_p'], .25)
        self.assertEqual(summary['IF_favoring'], 3)

    def test_shared_outcomes_catalog_regret_and_failure_scoring(self):
        cohorts = {name: {'attempts': [{'seed': 8200, 'apparent_modulus_MPa': value,
                     'exact_composition': name != 'INVALID_DECISION', 'structural_feasible': name != 'INVALID_DECISION'}]}
                   for name, value in {'D00': 1710, 'D01': 1640, 'INVALID_DECISION': None}.items()}
        trajectories = [
            {'trial_id': 'a', 'target': 'A', 'method': 'IF', 'configurations': ['D00', 'D00', 'D01'], 'strict': True},
            {'trial_id': 'b', 'target': 'A', 'method': 'NF', 'configurations': ['D00', 'D00', None], 'strict': False},
        ]
        pairs = [{'target': 'A', 'pair_id': 'A01', 'IF': 'a', 'NF': 'b'}]
        result = summarize(trajectories, pairs, cohorts, .1, [8200])
        self.assertAlmostEqual(result['overall']['mean_effect'], .1)
        self.assertEqual(result['trajectories'][0]['observed_catalog_regret'], 0)
        self.assertEqual(result['trajectories'][1]['observed_catalog_regret'], .1)
        self.assertAlmostEqual(summarize(trajectories, pairs, cohorts, .05, [8200])['overall']['mean_effect'], .05)
        self.assertEqual(summarize(trajectories, pairs, cohorts, .1, [8200], strict=True)['overall']['pairs'], 0)


if __name__ == '__main__':
    unittest.main()
