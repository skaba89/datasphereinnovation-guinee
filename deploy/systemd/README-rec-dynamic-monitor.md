# REC dynamic monitor V3.16 — review-only unit templates

These templates are not installed or enabled by repository CI. They are additive:
retain the existing 25-check drift monitor and Telegram alert services unchanged.
The new timer targets its own unit only. Its default cycle does not send Telegram
notifications or mutate the alert state. Do not enable it until host validation.

The intended code directory is /etc/dsig-rec/dynamic-monitor, owned by root,
with the exact reviewed module set and dependencies. Python isolated mode ignores environment-controlled import paths; the service
explicitly inserts only the reviewed root-owned code directory. Validate the
imports and dependencies on the host before installation.

The global deployment lock must already exist; never recreate or reset it.
The monitor uses the local Docker socket for inspection and requires root.
Systemd restrictions do not make the Docker socket read-only at the API level:
a compromised root process can still issue Docker mutations.

Review gate: verify unit syntax on the target Ubuntu host, module imports under
the exact interpreter invocation, permissions, Docker inspection, lock handling,
resource checks, and side-by-side parity with the 25 historical controls.
No notification enablement or changes to existing timers are authorized here.

The timer waits 60 seconds after completion, not a fixed wall-clock interval.
A missing prerequisite skips execution and must be covered by the existing monitor.
