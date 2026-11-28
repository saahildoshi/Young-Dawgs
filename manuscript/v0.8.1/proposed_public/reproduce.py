"""Recheck the proposed public numeric bundle with only the standard library."""
import json
from math import isclose
from pathlib import Path
from statistics import mean


def main():
    root=Path(__file__).parent
    data=json.loads((root/'MEASUREMENT_SUMMARY.json').read_text(encoding='utf-8'))
    for field in data['mechanism_summary']:
        rows=[r for r in data['mechanism_pairs'] if r['field']==field['field']]
        effect=mean(r['mechanical_delta'] for r in rows)
        assert len(rows)==field['pairs'] and isclose(effect,field['mean_delta'],abs_tol=1e-12)
        print(field['field'],len(rows),f'{100*effect:+.3f} percentage points')
    audit=json.loads((root/'REANALYZED_STATISTICS.json').read_text(encoding='utf-8'))
    for row in audit['MATCHED_TESTS']:
        assert row['exact_weak_tail']==row['reduced_exact_weak_tail']
    print('Prospective source:',data['prospective'])


if __name__=='__main__':
    main()
