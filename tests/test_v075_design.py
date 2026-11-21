"""The matched design uses conversations as units and retains failed seeds."""
import pytest

from scripts.v075_design import assign, improvement, paired_effect, score


def test_pairs_use_only_pretreatment_and_are_reproducible():
    rows = [{'trial_id': f'T{i:02d}', 'initial_mean_target_error': i / 1000 if i < 10 else None,
             'feasible': 3 if i != 11 else 0, 'mechanically_accepted': 3 if i < 10 else 0,
             'post_revision_error': 1 - i / 100} for i in range(12)]
    pairs = assign(rows, 75016)
    assert [[r['trial_id'] for r in pair['pretreatment_members']] for pair in pairs] == [
        [f'T{i:02d}', f'T{i+1:02d}'] for i in range(0, 12, 2)]
    for row in rows:
        row['post_revision_error'] = -row['post_revision_error']
    assert assign(list(reversed(rows)), 75016) == pairs
    assert {p[a] for p in pairs for a in ('IF', 'NF')} == {r['trial_id'] for r in rows}


def test_failure_penalty_preserves_attempt_denominator():
    assert score([1640, None, 1968], .10) == pytest.approx(.20 / 3)
    assert score([1640, None, 1968], None) == pytest.approx(.10)
    assert score([None, None], None) is None
    assert improvement([1640, None], [1640, 1640], .10) == pytest.approx(.05)


def test_randomization_uses_pair_sign_flips():
    pairs = [{'pair_id': i, 'IF': f'A{i}', 'NF': f'B{i}'} for i in range(6)]
    rows = [{'trial_id': p[a], 'improvement': .01 if a == 'IF' else 0}
            for p in pairs for a in ('IF', 'NF')]
    result = paired_effect(pairs, rows)
    assert result['favor_IF'] == 6
    assert result['mean'] == pytest.approx(.01)
    assert result['exploratory_exact_two_sided_p'] == 2 / 64


def test_control_and_feedback_share_structure_but_only_feedback_contains_measurements():
    from scripts.v075_packets import MEASURED_MARKER, compose
    geometry = {'development_structures': [{'seed': 6100, 'status': 'GENERATED'}]}
    control = compose('Same task', geometry)
    feedback = compose('Same task', geometry, {'own_initial': [{'apparent_modulus_MPa': 1623.456}]})
    assert control.startswith(feedback.split(MEASURED_MARKER)[0])
    assert '1623.456' not in control and MEASURED_MARKER not in control
    assert '1623.456' in feedback


def test_chronology_preserves_extra_turns_and_rejects_a_different_chat():
    from scripts.v075_trials import capture_identity
    url = 'https://chatgpt.com/c/6b0079c1-ae18-83e9-87f0-b8440e82d82a'
    sub = {'chat_url': url, 'observed_chat_url': url, 'ordinary_ChatGPT': True,
           'Work_or_Codex': False, 'model_calls': 1}
    turn = 'text (heading) You said:\ntext (heading) ChatGPT said:\n'
    assert capture_identity(sub, turn * 2, 1, url)['strict_turn_count']
    assert not capture_identity(sub, turn * 3, 1, url)['strict_turn_count']
    with pytest.raises(ValueError, match='differs from the original'):
        capture_identity(sub, turn * 2, 1, url[:-1] + 'b')


def test_invalid_categorical_array_is_preserved_as_failed_attempt(tmp_path):
    import numpy as np
    from scripts.v070_protocol import read, sha
    from scripts.v075_trials import worker

    source = tmp_path / 'invalid.py'
    source.write_text('import numpy as np\ndef generate_microstructure(seed, parameters):\n    return np.array([1, 7])\n')
    dest = tmp_path / 'attempt'
    worker(source, dest, 6100)
    result = read(dest / 'seed_6100.json')
    assert result['status'] == 'OUTPUT_CONTRACT_FAILED'
    raw = dest / 'returned_seed_6100.npy'
    assert np.array_equal(np.load(raw, allow_pickle=False), [1, 7])
    assert result['returned_array']['sha256'] == sha(raw)
    assert not (dest / 'seed_6100.npy').exists()


def test_script_aggregation_uses_only_requested_mesh_and_seed_subset():
    from scripts.v075_analysis import analyses
    from scripts.v075_protocol import TRIALS

    a, b = TRIALS[:2]
    assignment = {'arms': {a: 'IF', b: 'NF'}, 'pairs': [{'pair_id': 'P1', 'IF': a, 'NF': b}]}
    records = []
    for trial in (a, b):
        for revision in (0, 1):
            for level, seed, modulus in ((1, 7100, 1640), (1, 7103, 1700), (2, 7100, 1640)):
                failed = trial == a and revision == 0 and level == 1 and seed == 7100
                records.append({'trial_id': trial, 'revision': revision, 'seed': seed,
                    'mesh_level': level, 'apparent_modulus_MPa': None if failed else modulus,
                    'structural_feasible': not failed})
    initial = analyses(assignment, records, .10, 1, seeds=[7100], eligible={a, b})
    refined = analyses(assignment, records, .10, 2, seeds=[7100], eligible={a, b})
    assert initial['matched_pairs']['mean'] == pytest.approx(.10)
    assert refined['matched_pairs']['mean'] == 0
    assert initial['script_rows'][0]['initial']['conditional_error'] is None
    assert initial['script_rows'][0]['initial']['unaccepted'] == 1
    assert initial['script_rows'][0]['revised']['target_hit_rate'] == 1


def test_frozen_trials_link_original_chats_packets_and_evaluator_only_seeds():
    import re

    from scripts.v070_protocol import read, sha
    from scripts.v075_packets import MEASURED_MARKER
    from scripts.v075_protocol import RUN, TRIALS
    from scripts.v075_trials import ASSIGNMENT, verify_freeze

    frozen = verify_freeze()
    assignment = read(ASSIGNMENT)
    seeds_file = RUN / 'protocol/EVALUATOR_ONLY_SEEDS.json'
    seeds = read(seeds_file)
    assert set(seeds['development']).isdisjoint(seeds['heldout'])
    assert seeds['H2'] == seeds['heldout'][:3]
    initial = read(RUN / 'feedback_packets/INITIAL_FROZEN.json')
    assert initial['evaluator_seed_sha256'] == sha(seeds_file)
    for trial in TRIALS:
        old, new = [r for r in frozen['responses'] if r['trial_id'] == trial]
        assert old['conversation_id'] == new['conversation_id']
        assert old['raw_image_sha256'] == initial['raw_image_sha256']
        assert old['strict_turn_count'] and new['strict_turn_count']
        folder = RUN / 'llm_trials' / trial
        prompt_path = folder / 'followup_prompt.txt'
        prompt = prompt_path.read_text(encoding='utf-8')
        packet = read(folder / 'FOLLOWUP_PACKET_FROZEN.json')
        measured = assignment['arms'][trial] == 'IF'
        assert (MEASURED_MARKER in prompt) is measured
        assert (packet['measured_mechanics'] is not None) is measured
        assert sha(prompt_path) == packet['prompt_sha256'] == new['prompt_sha256']
        assert not any(re.search(rf'"seed"\s*:\s*{seed}\b', prompt) for seed in seeds['heldout'])
