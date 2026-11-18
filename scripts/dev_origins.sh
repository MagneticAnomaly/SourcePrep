#!/bin/bash
# dev_origins.sh: the development pages that call the daemon from a browser.
#
# Sourced, not run, by the daemon's two supervisors on a development machine:
# scripts/dev.sh (its watchdog) and scripts/install_launchagent.sh (the
# launchd agent, which bakes the value into its plist). Both take the list
# from here so that whichever of them owns :8400, the same pages work.
#
# The daemon refuses writes from browser origins it does not know and gives
# them no CORS read access (src/prep/api/security.py), so these origins go
# into PREP_DEV_ORIGINS:
#   - the dashboard dev server: its proxy keeps the page's Origin, and its
#     /events stream and pipeline queue call the daemon directly;
#   - Storybook (private and public preview): stories such as
#     SidebarPipelineQueue pass a live daemon URL.
# Each port is listed in both loopback spellings, because the pages build
# daemon URLs from window.location.hostname.

PREP_DEV_DASHBOARD_PORT=5274
PREP_DEV_STORYBOOK_PORT=6006
PREP_DEV_STORYBOOK_PUBLIC_PORT=6007

# Print the comma-separated origins for the dev page ports above.
prep_dev_origins() {
    local origins="" port
    for port in "$PREP_DEV_DASHBOARD_PORT" "$PREP_DEV_STORYBOOK_PORT" "$PREP_DEV_STORYBOOK_PUBLIC_PORT"; do
        origins="${origins:+$origins,}http://localhost:$port,http://127.0.0.1:$port"
    done
    printf '%s\n' "$origins"
}
