#!/usr/bin/env bash
# On explicit user request: generate a categorized offline HTML catalog and open
# it with macOS open. Usage: catalog-browser.sh [--catalog PATH] [--out PATH]
# [--source SOURCE]. Uses python3 and the saved snapshot; fetches no network data.
# Default output lives in an owned temporary directory and can be deleted after use.
set -euo pipefail
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
catalog_path="$script_dir/../assets/catalog/catalog.json"
source_id=""
output_path=""
while (( $# )); do
  case "$1" in
    --catalog|--out|--source)
      if (( $# < 2 )); then printf '%s\n' '{"schema_version":1,"error":"option needs a value"}'; exit 2; fi
      case "$1" in
        --catalog) catalog_path="$2";;
        --out) output_path="$2";;
        --source) source_id="$2";;
      esac
      shift 2;;
    *) printf '%s\n' '{"schema_version":1,"error":"unknown option"}'; exit 2;;
  esac
done
if [[ -z "$output_path" ]]; then
  output_dir="$(mktemp -d "${TMPDIR:-/tmp}/screencast-catalog.XXXXXX")"
  output_path="$output_dir/catalog.html"
fi
# Resolve before calling open so relative paths, spaces and shell metacharacters
# remain one absolute filename. Python receives arguments, never executable text.
output_path="$(python3 -c 'import pathlib,sys; print(pathlib.Path(sys.argv[1]).resolve())' "$output_path")"
command_args=(python3 "$script_dir/catalog.py" --catalog "$catalog_path" html --out "$output_path")
if [[ -n "$source_id" ]]; then command_args+=(--source "$source_id"); fi
"${command_args[@]}"
open "$output_path"
