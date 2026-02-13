# Rumor Subsystem

This module is a self-contained social system for faction-scoped rumors.

## Rules
- One active rumor per `(faction_id, player_id)` at a time.
- Starter rumor is created on first contact.
- Refresh opportunities happen when trust crosses 20% boundaries.
- Rumors expire when trust moves `>= 0.12` away from the rumor anchor.
- Every share/update twists text slightly.
- About 1 in 5 generations references another known player (if available).

## Core API
- `ensure_rumor_for_player(...)`
- `maybe_update_rumor(...)`
- `twist_rumor_on_share(...)`
- `get_active_rumor(...)`
- `process_rumor_state(...)` (single thin engine hook)

## Persistence
- `persistence.py` includes:
  - `load_rumor_state_from_mind(...)`
  - `save_rumor_state_to_mind(...)`
  - optional file-based `load_rumor_state(...)` / `save_rumor_state(...)`

The subsystem is engine-agnostic and uses plain data structures and pure functions.
