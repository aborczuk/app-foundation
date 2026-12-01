Use native Semble to locate relevant code in the task checkout. Request file locations with `max_snippet_lines=0`.

Open the relevant lines with `uv run --project <foundation-root> --no-sync python <foundation-root>/scripts/read_code.py window <absolute-task-file> <start> <end>`. Each window covers at most 80 lines. Use the task checkout as the working directory. The Foundation root defaults to that directory when no separate root is provided.
