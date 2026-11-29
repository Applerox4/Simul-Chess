# Simultaneous Chess (3D)

A two-player 3D chess game where **both players move at the same time**.
Each player chooses a move without if being visible to the other player. Once both players have moved, the two moves
happen simultaneously.

\---

## Download and play

### Windows

1. Download **`Chess.exe`**.
2. Double-click it to play. Nothing else needs to be installed.

Requirements: 64-bit Windows 10 or 11.

> \*\*"Windows protected your PC"?\*\* Windows warns about programs it doesn't
> recognise yet. Click \*\*More info → Run anyway\*\*. Some antivirus programs
> also wrongly flag games packaged this way; the game is safe to allow.

### Linux

1. Download **`Chess-linux-x86\_64.tar.gz`**.
2. Open a terminal in the folder where you saved it and run:

```
   tar -xzf Chess-linux-x86\_64.tar.gz
   ./Chess
   ```

Requirements: a 64-bit Intel/AMD Linux desktop with working graphics drivers.

The game takes a few seconds to start because it unpacks itself first.
Settings (your controls) and any error log (`crash\_log.txt`) are saved next to the program.

\---

## How a turn works

1. **Both players choose a move at the same time.**
2. Your planned move appears as a **blue "ghost" piece**, visible only to you, so your opponent can't see it. You can change your mind until
your opponent has also chosen.
3. The screen shows whether the other player is **still choosing** or **ready**.
4. When both have chosen, **both moves happen at once**.

\---

## The rules

The pieces move exactly as in normal chess. What's different:

### Winning

* **There is no check or checkmate.** A king may move onto a square where it
can be captured. A red square warns you that a king could be taken this turn.
* **You win by capturing the enemy king.**

### Moving at the same time

* Both moves are chosen from the position at the **start** of the turn. A piece
only needs a clear path at that moment.
* **Dodging:** if you move onto an enemy piece but that enemy piece moves away in the
same turn, it escapes. Your piece simply lands on the empty square.
* **Swapping:** if two pieces move onto each other's starting squares, both
survive and trade places.

### Capturing your own pieces

* You may capture **your own pieces** too, using the normal moves (for example,
a rook may take its own pawn). Pieces still block, so you can't jump over them (except for the Knight).
* You can never capture your own king.
* Possible captures of your own pieces show a **purple** ring; enemy captures
show a **red** ring.

### Collisions: when a white and a black piece land on the same square

Checked in this order:

1. **The square already had a piece on it that stayed put.** That piece is
captured, and the moving piece of the **same color as that piece** survives,
even if the other moving piece is a king.
*Example: a white pawn stands on a square. A white rook and a black rook
both move there. The pawn is gone, the black rook is gone, and the white rook
remains.*
2. **The square was empty and both kings land there.** The game is a **draw**.
3. **The square was empty and a king lands there with another piece.** The
**king survives** and the other piece is lost.
4. **The square was empty and two other pieces land there.** **Both are lost.**

Squares where a collision happened are shown in orange.

### Special moves

* **Castling:** allowed if the king and that rook have never moved and the
squares between them are empty. Being attacked doesn't matter. If an enemy
piece lands on the king's or rook's new square, the collision rules apply.
* **En passant:** works as normal against a pawn that moved two squares last
turn, unless that pawn moves away this turn.
* **Promotion:** a pawn reaching the last row becomes a queen, rook, bishop or
knight; a menu lets you choose.

### How the game ends

* **Win:** capture the enemy king.
* **Draw** if:

  * both kings are lost in the same turn, or the kings collide on an empty square,
  * only the two kings are left, or
  * 50 turns go by without any capture or pawn move.

\---

## Controls

|Action|Default|
|-|-|
|Select / move a piece|Left mouse: click a piece, then a square, **or** drag it|
|Rotate the view|Hold right mouse and drag (inside your half)|
|Pan the view|Hold middle mouse and drag|
|Zoom|Scroll wheel (zooms the half under the mouse)|
|Undo the last turn|U|
|Restart the game|R|
|Toggle the aim dot|D|
|Promotion choice|Q / R / B / N|
|Menu|Esc|

Every control except **Esc** can be changed in **Options → Controls** (or the
Esc menu). Your choices are saved in `controls.json`.

**Menus**

* **Title screen:** Play, Options (aim dot, controls), Exit to desktop.
* **Esc menu during a game:** Resume, Undo turn, Restart game, Aim dot,
Controls, Main menu, Exit to desktop.

\---

## Running from the source code (for developers)

Requirements: **64-bit Python 3.12–3.14** (on ARM Windows laptops, install the
regular 64-bit x64 Python, not the ARM64 one).

```
python -m venv .venv
.venv\\Scripts\\python.exe -m pip install ursina      (Windows)
.venv/bin/python -m pip install ursina              (Linux/macOS)
```

Then run `chess3d.py` with that Python.

### Files

|File|Purpose|
|-|-|
|`chess3d.py`|The game: 3D board, split screen, menus|
|`simultaneous\_rules.py`|The simultaneous-chess rules|
|`chess\_rules.py`|Standard chess movement (the rules above are built on it)|
|`Models/`|Custom `.obj` piece models (pawn, rook, knight, bishop, queen, king)|
|`build\_exe.py`, `build\_exe.bat`|Build `Chess.exe` on Windows|
|`build\_linux.sh`|Build the Linux version on a Linux computer|
|`.github/workflows/build.yml`|Builds both versions automatically on GitHub|
|`test\_rules.py`, `test\_simultaneous.py`|Optional rule tests|

### Custom piece models

Put one `.obj` file per piece in the `Models` folder (or a folder per piece).
They are sized and stood up automatically. Any missing piece uses a built-in
shape. Settings for size and rotation are near the top of `chess3d.py`
(`PIECE\_HEIGHTS`, `MAX\_PIECE\_WIDTH`, `MODEL\_ROTATION\_FIX`).

### Building the programs

* **Windows:** double-click `build\_exe.bat` → `dist\\Chess.exe`
* **Linux:** `bash build\_linux.sh` → `Chess-linux-<cpu>.tar.gz`
* **GitHub:** Actions tab → **Build Chess** → **Run workflow**, then download
`Chess-windows` and `Chess-linux` from the finished run.

