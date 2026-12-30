#!/usr/bin/env bash
# End-to-end suite: TREK + Pocket ID + Home Assistant (see README.md).
#
#   run.sh [up]   start the stack, seed it, run the e2e tests; the stack stays
#                 up unless E2E_TEARDOWN=1
#   run.sh test   run the e2e tests against a running, seeded stack
#   run.sh reset-ha  restart Home Assistant from an empty config (new
#                 onboarding, no entries); TREK and Pocket ID keep running
#   run.sh demo   like reset-ha, then onboard HA, add the example dashboard
#                 and print logins for trying it in a browser (see README.md)
#   run.sh probe  re-record the TREK API fixtures (tests/fixtures/trek)
#   run.sh down   stop everything and delete volumes, HA state and secrets
#   run.sh cards-up    start a second Home Assistant (port 18124, own config)
#                 next to a running, seeded stack and add TREK entries and
#                 card dashboards to it; the main Home Assistant is untouched
#   run.sh cards-test  run the Playwright card tests against it (screenshots
#                 land in specs/002-trek-cards/evidence)
#   run.sh cards-down  remove only the card Home Assistant and its state
#   run.sh cards  cards-up, then cards-test
#   run.sh pull [LOG]  pull the images of both stacks in the background,
#                 output to LOG; `compose up` and `run` wait for a pull in
#                 progress (CI starts it before installing the toolchains)
#   run.sh logs   write the container logs of both stacks to
#                 .artifacts/logs
#
# Extra arguments after `up` or `test` go to pytest (e.g. `-k oauth -x`).
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${here}/../.." && pwd)"
cd "${here}"

run_tests() {
    local pytest="${repo_root}/.venv/bin/pytest"
    if [[ ! -x "${pytest}" ]]; then
        echo "missing ${pytest}; run 'mise run install' first" >&2
        return 1
    fi
    # The offline suite's addopts deselect e2e and block sockets, and its
    # conftest/plugin start an in-process HA; none of that applies here.
    (cd "${repo_root}" && "${pytest}" tests/e2e \
        -o addopts= \
        -m e2e \
        -p no:cacheprovider \
        -p no:homeassistant \
        --confcutdir=tests/e2e \
        --force-enable-socket \
        --no-cov \
        -v "$@")
}

ha_image() {
    docker compose config --format json |
        python3 -c 'import json, sys; print(json.load(sys.stdin)["services"]["homeassistant"]["image"])'
}

# Home Assistant runs as root, so with rootful Docker what it writes in config/
# (and the custom_components mount point) is root-owned and the host user
# cannot delete it. Delete it as root from a throwaway container instead.
clear_ha_config() {
    local leftover
    leftover="$(find config -mindepth 1 -maxdepth 1 ! -name configuration.yaml -print -quit)"
    [[ -z "${leftover}" ]] && return 0
    docker run --rm --network=none --security-opt=no-new-privileges:true \
        --volume="${here}/config:/config" --entrypoint=find "$(ha_image)" \
        /config -mindepth 1 -maxdepth 1 ! -name configuration.yaml -exec rm -rf {} +
}

# configuration.yaml includes automations.yaml, which the automation editor
# writes; Home Assistant refuses to load the config while it is missing.
ensure_automations_file() {
    local dir="${1:-config}"
    [[ -e "${dir}/automations.yaml" ]] || echo "[]" >"${dir}/automations.yaml"
}

teardown() {
    docker compose down -v --remove-orphans
    clear_ha_config
    rm -rf .state.json .artifacts
}

cards_compose() {
    docker compose -f compose.cards.yaml "$@"
}

cards_up() {
    mkdir -p config-cards
    sed 's/18123/18124/g' config/configuration.yaml >config-cards/configuration.yaml
    ensure_automations_file config-cards
    cards_compose up -d --wait homeassistant-cards
    cards_compose run --rm setup
}

cards_teardown() {
    cards_compose --profile tools down -v --remove-orphans
    rm -rf config-cards .cards-state.json
}

command="${1:-up}"
[[ $# -gt 0 ]] && shift

case "${command}" in
up)
    ./gen-certs.sh
    ensure_automations_file
    docker compose up -d --wait
    python3 seed.py
    status=0
    run_tests "$@" || status=$?
    if [[ "${E2E_TEARDOWN:-0}" == "1" ]]; then
        teardown
    fi
    exit "${status}"
    ;;
test)
    # Each run registers several OAuth clients and TREK allows 20 client
    # registrations per hour per IP, kept in memory: restarting TREK
    # resets that limit so repeated runs don't fail on it. Pocket ID and
    # Home Assistant share TREK's network namespace, so they restart too.
    ensure_automations_file
    docker compose restart trek
    docker compose restart pocket-id homeassistant
    docker compose up -d --wait
    run_tests "$@"
    ;;
reset-ha)
    docker compose stop homeassistant
    clear_ha_config
    ensure_automations_file
    docker compose up -d --wait homeassistant
    ;;
demo)
    docker compose stop homeassistant
    clear_ha_config
    ensure_automations_file
    docker compose up -d --wait homeassistant
    "${repo_root}/.venv/bin/python" demo.py "$@"
    ;;
probe)
    python3 probe.py "$@"
    ;;
down)
    cards_teardown
    teardown
    ;;
cards-up)
    cards_up
    ;;
cards-test)
    cards_compose run --rm playwright "$@"
    ;;
cards-down)
    cards_teardown
    ;;
cards)
    cards_up
    cards_compose run --rm playwright "$@"
    ;;
pull)
    log="${1:-${here}/.artifacts/pull.log}"
    mkdir -p "$(dirname "${log}")"
    (
        docker compose pull --quiet
        cards_compose --profile tools pull --quiet
    ) >"${log}" 2>&1 &
    ;;
logs)
    # Best effort: this runs after a failure, when a stack may be half up.
    mkdir -p .artifacts/logs
    docker compose logs --no-color >.artifacts/logs/stack.log 2>&1 || true
    cards_compose logs --no-color >.artifacts/logs/cards.log 2>&1 || true
    ;;
*)
    echo "usage: ${0} [up|test|reset-ha|demo|probe|down|cards-up|cards-test|cards-down|cards|pull|logs] [args]" >&2
    exit 2
    ;;
esac
