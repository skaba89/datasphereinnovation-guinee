# Premium login and MFA acceptance

This is a release checklist, not evidence of a completed exercise or authorization to deploy.

Use an isolated candidate at the exact reviewed revision and synthetic accounts. Keep the existing REC access restrictions, proxy, live database and other services unchanged.

## Visual acceptance
Capture the signed-out login at 360, 768, 1280 and 1440 pixels. Verify layout, labels, focus, password visibility, activation, contrast, keyboard navigation, error notices and no horizontal overflow. Record revision, browser and viewport. Use only synthetic credentials; do not capture recovery codes or an actual provisioning secret.

## Authenticator acceptance
On the candidate containing the QR implementation, enroll separate synthetic accounts with Microsoft Authenticator and Google Authenticator. Verify that each code scans, the issuer and account label are correct, the six-digit code confirms enrollment, manual entry works, and fresh login requires a valid code. Verify old session rejection and existing recovery-code behavior. Confirm QR and secret removal on reset, logout and navigation, and no secret in HTTP URLs or browser storage. Record PASS/FAIL without saving the QR image or secret.

## Release gate
Require successful mandatory CI on the exact candidate, documented visual review, real device acceptance and explicit REC deployment approval. Capture only non-sensitive UI states. A successful CI run is not proof of physical authenticator compatibility. External REC access remains a separate operational issue.
