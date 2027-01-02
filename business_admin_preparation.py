"""Aggregate named-administrator preparation checks on an explicitly supplied test database.

No provisioning, authentication, key handling, network or production readiness claim.
The caller owns the database connection; only aggregate counts are read.
"""
from __future__ import annotations

import sqlite3

MIN_ADMINS = 2


def inspect(db: sqlite3.Connection) -> dict:
    report = {
        'scope': 'named_admin_preparation_only',
        'status': 'BLOCKED',
        'minimum_distinct_admins': MIN_ADMINS,
        'counts': None,
        'human_login_verified': False,
        'production_authorized': False,
    }
    try:
        # Match the existing account model without selecting identities, verifiers,
        # MFA secrets, activation keys, recovery codes or session tokens.
        enabled, activated, mfa = db.execute("""
            SELECT count(*),
                   coalesce(sum(has_credentials),0),
                   coalesce(sum(has_credentials AND has_mfa),0)
            FROM (
                SELECT EXISTS(SELECT 1 FROM credentials c WHERE c.account_id=a.id) AS has_credentials,
                       EXISTS(SELECT 1 FROM mfa m WHERE m.account_id=a.id AND m.enabled=1) AS has_mfa
                FROM accounts a
                WHERE a.role='ADMIN' AND a.enabled=1
                  AND NOT EXISTS(SELECT 1 FROM archived_accounts x WHERE x.account_id=a.id)
            )
        """).fetchone()
    except sqlite3.Error:
        report['reason'] = 'account_schema_unavailable'
        return report
    report['counts'] = {'enabled_admins': enabled, 'activated_admins': activated,
                        'activated_mfa_admins': mfa}
    if mfa < MIN_ADMINS:
        report['reason'] = 'independent_admin_preparation_incomplete'
    else:
        report['status'] = 'READY_FOR_HUMAN_REVIEW'
        report['reason'] = 'independent_login_and_recovery_still_required'
    return report
