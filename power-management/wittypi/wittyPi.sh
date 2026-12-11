#!/usr/bin/env bash
# ==============================================================================
# Wrapper script for wittyPi.sh
# Changes directory to /opt/wittypi before running the script,
# ensuring relative paths inside wittyPi work correctly without affecting
# the caller's current working directory.
# ==============================================================================

# Change to script directory and execute wittyPi with all passed parameters
cd /opt/wittypi && ./wittyPi.sh "$@"
