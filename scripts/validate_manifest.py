#!/usr/bin/env python3
import sys
import json
import re
from pathlib import Path

ID_PATTERN = re.compile(r"^[a-z]+-[a-z]+-\d{4}$")
ALLOWED_LANGUAGES = {"hi", "en", "bn", "ta", "te", "mr", "gu", "kn", "ml", "pa", "or", "as"}
ALLOWED_ENTITY_TYPES = {"money_amount", "digit_string", "date", "phone_number", "account_number", "yes_no", "quantity"}
ALLOWED_SPLITS = {"calibrate", "test"}
REQUIRED_KEYS = {"id", "language", "text", "entity_type", "entity_value", "voice", "speed", "split"}

def validate_manifest(file_path: str) -> None:
    path = Path(file_path)
    if not path.is_file():
        print(f"Error: File not found at '{file_path}'", file=sys.stderr)
        sys.exit(1)

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print(f"Error: Failed to parse JSON: {e}", file=sys.stderr)
        sys.exit(1)

    if not isinstance(data, list):
        print("Error: Root element of manifest must be a JSON array (list).", file=sys.stderr)
        sys.exit(1)

    if len(data) == 0:
        print("Error: Manifest is empty; must be a non-empty list.", file=sys.stderr)
        sys.exit(1)

    errors = []
    seen_ids = set()

    for idx, row in enumerate(data):
        row_id_label = f"Row {idx}"
        if not isinstance(row, dict):
            errors.append(f"{row_id_label}: Row is not an object/dictionary.")
            continue

        item_id = row.get("id")
        if item_id:
            row_id_label = f"Row {idx} (id='{item_id}')"

        missing_keys = REQUIRED_KEYS - set(row.keys())
        if missing_keys:
            errors.append(f"{row_id_label}: Missing required keys: {sorted(missing_keys)}")

        # Validate id
        if "id" in row:
            if not isinstance(item_id, str) or not ID_PATTERN.match(item_id):
                errors.append(f"{row_id_label}: 'id' must match pattern [letters]-[letters]-[4 digits] (e.g. 'hi-amt-0001'). Got: {repr(item_id)}")
            elif item_id in seen_ids:
                errors.append(f"{row_id_label}: Duplicate 'id' found: '{item_id}'")
            else:
                seen_ids.add(item_id)

        # Validate language
        if "language" in row:
            lang = row.get("language")
            if lang not in ALLOWED_LANGUAGES:
                errors.append(f"{row_id_label}: 'language' must be one of {sorted(ALLOWED_LANGUAGES)}. Got: {repr(lang)}")

        # Validate entity_type
        if "entity_type" in row:
            etype = row.get("entity_type")
            if etype not in ALLOWED_ENTITY_TYPES:
                errors.append(f"{row_id_label}: 'entity_type' must be one of {sorted(ALLOWED_ENTITY_TYPES)}. Got: {repr(etype)}")

        # Validate split
        if "split" in row:
            split_val = row.get("split")
            if split_val not in ALLOWED_SPLITS:
                errors.append(f"{row_id_label}: 'split' must be one of {sorted(ALLOWED_SPLITS)}. Got: {repr(split_val)}")

        # Validate speed
        if "speed" in row:
            speed_val = row.get("speed")
            if not isinstance(speed_val, (int, float)) or isinstance(speed_val, bool):
                errors.append(f"{row_id_label}: 'speed' must be a numeric value between 0.5 and 2.0. Got: {repr(speed_val)}")
            elif not (0.5 <= speed_val <= 2.0):
                errors.append(f"{row_id_label}: 'speed' must be between 0.5 and 2.0. Got: {speed_val}")

    if errors:
        for err in errors:
            print(f"Validation Error: {err}", file=sys.stderr)
        sys.exit(1)

    print(f"OK: Validated {len(data)} rows successfully.")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 validate_manifest.py <path_to_manifest.json>", file=sys.stderr)
        sys.exit(1)

    validate_manifest(sys.argv[1])
