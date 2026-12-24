# Bob the Cursor

Bob's simulation and brain run in a local Python process. The browser is only the visual interface.

## Run on macOS

Open Terminal and run:

```bash
git clone https://github.com/How2FixBug/BobTheCursor.git
cd BobTheCursor
python3 server.py
```

Bob will start his local backend and open the interface at http://127.0.0.1:8765.

To stop Bob, focus the Terminal window and press `Control + C`.

## Requirements

- Python 3.9 or newer
- Git
- A modern browser

No pip packages, virtual environment, API keys, or cloud account are needed. The backend uses Python's standard library and listens only on 127.0.0.1 (this computer).

## What runs where?

- Python: simulation loop, Bob's position, delayed player observation, feedback updates, and brain save/load.
- Browser: draws the world, displays Bob, and sends your mouse position to Python.
- Brain save: `data/bob_brain.json`, created when you press **Save brain**.

The player position is buffered by the Python backend and Bob follows the position from exactly one second earlier. The initial brain parameters and Bob's starting position are randomized.

## Important

GitHub Pages cannot run the Python backend. To use Bob, clone the repository and run the local server using the commands above. The browser interface is served by that local server.
