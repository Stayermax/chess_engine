#!/bin/sh
cd "$(dirname "$0")/.."
exec .venv/bin/python main.py opponents.random_mover
