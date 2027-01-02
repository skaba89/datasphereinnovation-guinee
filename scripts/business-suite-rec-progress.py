"""Summarize an existing REC gate report; never evaluates or grants authorization."""
import argparse
import hmac
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import rec_release_gate as gate  # noqa: E402

AUTHORIZATION_FLAGS = ('operational_permit', 'production_authorized',
                       'startup_authorized', 'activation_executed')


def summarize(report, expected_commit, expected_image):
    """Check structure/identity of private unsigned report; reuse existing gate verdict."""
    if not gate.match(gate.SHA, expected_commit) or not gate.match(gate.IMAGE, expected_image):
        raise ValueError('exact_candidate_required')
    if not isinstance(report, dict):
        raise ValueError('report_not_object')
    if (report.get('schema_version') != 1 or report.get('scope') != 'rec_release_gate'
            or report.get('git_commit') != expected_commit or report.get('image_id') != expected_image):
        raise ValueError('candidate_mismatch')
    if not all(report.get(flag) is False for flag in AUTHORIZATION_FLAGS):
        raise ValueError('authorization_flags_invalid')
    unsigned = {k: v for k, v in report.items() if k != 'report_sha256'}
    digest = report.get('report_sha256')
    if not gate.match(gate.HASH, digest) or not hmac.compare_digest(digest, gate.sha(gate.canonical(unsigned))):
        raise ValueError('report_digest_mismatch')
    controls = report.get('controls')
    if not isinstance(controls, dict) or set(controls) != set(gate.CONTROLS):
        raise ValueError('control_set_mismatch')
    for control in controls.values():
        if not isinstance(control, dict) or control.get('status') not in ('PASS', 'FAIL', 'MISSING'):
            raise ValueError('invalid_control_status')
    statuses = {status: sum(c['status'] == status for c in controls.values())
                for status in ('PASS', 'FAIL', 'MISSING')}
    if report.get('passed') != statuses['PASS'] or report.get('total') != len(gate.CONTROLS):
        raise ValueError('count_mismatch')
    if report.get('decision') != gate.decide(controls):
        raise ValueError('decision_mismatch')
    if report.get('ci_provenance') != 'github_api_live' and any(
            controls[name]['status'] == 'PASS' for name in gate.LIVE):
        raise ValueError('offline_ci_cannot_pass')
    # No reasons, facts, image IDs, personal details, paths, or raw report are emitted.
    return {'scope': 'rec_gate_tracking_only', 'reported_decision': report['decision'],
            'counts': statuses, 'total': len(gate.CONTROLS),
            'pending_controls': [name for name in gate.CONTROLS if controls[name]['status'] != 'PASS'],
            'source_authenticated': False, 'freshness_verified': False,
            'reevaluate_required': True, **dict.fromkeys(AUTHORIZATION_FLAGS, False)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--report', required=True, type=Path)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--image', required=True)
    args = parser.parse_args()
    try:
        # Official bounded, symlink-rejecting loader, no network or activation.
        report = gate.decode(gate.read_file(args.report))
        summary = summarize(report, args.commit, args.image)
    except (ValueError, gate.Missing, OSError, TypeError):
        print(json.dumps({'scope': 'rec_gate_tracking_only', 'status': 'UNVERIFIABLE',
                          'reevaluate_required': True, **dict.fromkeys(AUTHORIZATION_FLAGS, False)}))
        return 2
    print(json.dumps(summary, sort_keys=True))
    return 0  # Successful *summary*, not release gate success.


if __name__ == '__main__':
    raise SystemExit(main())
