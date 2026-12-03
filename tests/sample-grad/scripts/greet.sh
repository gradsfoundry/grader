#!/usr/bin/env bash
# Greets whoever you name: bash scripts/greet.sh NAME

name="$1"

if [ -z "$name" ]; then
  echo "Usage: bash scripts/greet.sh NAME"
  exit 1
fi

echo "Hello, $name!"
