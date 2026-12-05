# Network isolation acceptance — A10.6

Planning document only. No live network changes or scanning are authorized by this document.

## Baseline
Inventory DSIG container network membership, expected proxy routes, published ports and dependencies using read-only Docker metadata. Record identifiers and route ownership without secrets. Shared edge membership is a potential lateral exposure, not proof of an exploitable vulnerability.

## Target
Evaluate dedicated proxy-facing networks for DSIG public and REC, with private application dependencies restricted to their required networks. The shared reverse proxy must retain only its approved routes. Preserve other applications and the existing REC access restrictions.

## Qualification
Use disposable synthetic services and isolated networks first. Verify expected proxy-to-service connectivity, rejection of unintended cross-network connections, public/REC route separation, DNS aliases, health checks and absence of unintended published ports. Record actual test outcomes, not assumed isolation.

## Change control
A separate approved infrastructure change must include dependency inventory, impact assessment for every affected application, configuration review, rollback plan and maintenance window. Do not detach existing containers, change shared proxy configuration, or remove networks during planning or isolated qualification.

Current disposition: design and qualification pending. Existing shared edge membership remains unchanged.
