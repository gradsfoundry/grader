#!/usr/bin/env bash
# Makes the folders and files for a new project: bash scripts/new-project.sh NAME

name="$1"

if [ -z "$name" ]; then
  echo "Usage: bash scripts/new-project.sh NAME"
  exit 1
fi

mkdir -p "$name/src"
echo "# $name" > "$name/README.md"
echo "Created $name/ with README.md and src/"
