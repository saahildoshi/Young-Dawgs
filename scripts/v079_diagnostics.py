"""Compact discovery diagnostics from release-authenticated candidate and model tables."""
from statistics import mean

from scripts.v078_calibration import EXTENDED, MATCHED
from scripts.v078_heldout import RESULTS
from scripts.v078_sources import read, write
from scripts.v079_discovery import PRIMARY, ROOT, csv_write
from scripts.v079_model import RESULT as MODEL


def execute():
    cases = [case for case in read(RESULTS)['outcomes'] if case['field'] == PRIMARY]
    distribution = []
    for c in cases:
        distributions = [o.get('distribution_errors', {}) for o in c['outcome']['rows'] if o['status'] == 'ELIGIBLE']
        for key in sorted(set().union(*(r.keys() for r in distributions))):
            values = [r[key] for r in distributions if r.get(key) is not None]
            distribution.append({'pathway': c['case_id'], 'observable': key, 'eligible_seed_count': len(distributions),
                                 'defined_seed_count': len(values),
                                 'mean_normalized_wasserstein': mean(values) if values else None})
    csv_write(ROOT / 'HISTORICAL_DISTRIBUTION_RESIDUALS.csv', distribution)
    tables = []
    for arm, path in (('matched', MATCHED), ('extended', EXTENDED)):
        data = read(path)['trajectories'][PRIMARY]
        for row in data['evaluations']:
            params = {k: value for k, value in row['parameters'].items() if k != 'phase_counts'}
            tables.append({'historical_search': arm, 'candidate': row['candidate'], 'eligible': row['eligible'],
                           'visible_development_loss': row['visible_loss'], 'selected': row['candidate'] == data['selected']['representation'],
                           **params})
    csv_write(ROOT / 'HISTORICAL_CANDIDATE_COVERAGE.csv', tables)
    scores = read(MODEL)['scores']
    summary = []
    for end in ('absolute', 'relative'):
        for omit in (False, True):
            cohort = [row for row in scores if row['endpoint'] == end and row['omit_F1_EXT_02'] == omit]
            methods = sorted({r['model'] for r in cohort})
            for name in methods:
                rows = [r for r in cohort if r['model'] == name]
                summary.append({'endpoint': end, 'omit_F1_EXT_02': omit, 'model': name, 'archive_groups': len(rows),
                                'group_equal_mean_joint_MAE': mean(r['mean_joint_MAE'] for r in rows),
                                'min_fold_joint_MAE': min(r['mean_joint_MAE'] for r in rows),
                                'max_fold_joint_MAE': max(r['mean_joint_MAE'] for r in rows),
                                'out_of_training_box': sum(r['outside_training_box'] for r in rows)})
    csv_write(MODEL.parent / 'GROUP_EQUAL_SUMMARY.csv', summary)
    write(ROOT / 'DIAGNOSTIC_STATUS.json', {'missing_historical_term_policy': 'Explicit undefined values retained.',
                                           'calibration_coverage': 'Read-only exact historical catalog.',
                                           'external_validation': 'Discovery only.'})


if __name__ == '__main__':
    execute()
