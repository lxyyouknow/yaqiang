# APM Monitor (Python)

This tool runs on Windows and shows a live APM-style counter for your global keyboard and mouse button actions.

## Run

Double-click `run_apm_monitor.bat`, or run:

```powershell
python .\apm_monitor.py
```

## What It Shows

- `Current APM`: actions recorded in the last 60 seconds
- `10s Pace`: the last 10 seconds scaled to actions per minute
- `Peak APM`: highest rolling 60-second APM seen since the last reset
- `Total Actions`: all counted actions since launch or reset

Counted actions:

- Keyboard key-down events
- Left, right, middle, and X mouse button down events

## Build EXE

```powershell
python -m PyInstaller --onefile --windowed --name APMMonitor apm_monitor.py
```

The built file will be in `dist\APMMonitor.exe`.

## Notes

- Counts global input, not only the active game window
- The monitor window can stay open while you play
- If hooks fail to install, try running as Administrator
