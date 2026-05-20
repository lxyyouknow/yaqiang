# Keyboard Counter (Python)

This tool listens for global keyboard key-down events on Windows, counts them per minute, and writes the result to `key_count_log.csv`.

## Run

```powershell
python .\key_counter.py
```

## Output

- One summary line is printed every minute
- `key_count_log.csv` is created in the same directory

CSV columns:

- `minute_start`: start time of the minute
- `minute_end`: end time of the minute
- `key_count`: key presses counted in that minute
- `total_count`: total key presses since the script started

## Stop

Press `Ctrl+C` to stop the script.

## Notes

- Counts global key presses, not just the active window
- Counts key-down events, so key repeat while holding a key is included
- If the hook cannot be installed, try running the terminal as Administrator
