"""Packs the game into a single program: dist/Chess.exe

Run it with build_exe.bat (double-click), or:
    .venv\\Scripts\\python.exe build_exe.py
Add --console to get a version that shows a terminal window with error messages.

Everything needed is packed into the .exe: the game, the rules, Ursina, the Panda3D
engine and your .obj piece models. The person you send it to doesn't need Python.
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STAGING = os.path.join(HERE, 'build', 'piece_models')
SKIP_DIRS = {'.venv', 'venv', 'build', 'dist', '__pycache__'}
GAME_FILES = ['chess3d.py', 'chess_rules.py', 'simultaneous_rules.py']


def collect_models():
    """Copy every .obj (and .mtl) file into build/piece_models, keeping their folders."""
    if os.path.isdir(STAGING):
        shutil.rmtree(STAGING)
    os.makedirs(STAGING)
    count = 0
    for folder, dirs, files in os.walk(HERE):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith('.')]
        for f in files:
            if f.lower().endswith(('.obj', '.mtl')):
                rel = os.path.relpath(os.path.join(folder, f), HERE)
                dest = os.path.join(STAGING, rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.copy2(os.path.join(HERE, rel), dest)
                if f.lower().endswith('.obj'):
                    print('  model:', rel)
                    count += 1
    return count


def main():
    os.chdir(HERE)
    missing = [f for f in GAME_FILES if not os.path.isfile(f)]
    if missing:
        sys.exit(f'Missing game files: {", ".join(missing)}. Run this from the chess folder.')

    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print('Installing PyInstaller...')
        subprocess.check_call([sys.executable, '-m', 'pip', 'install', 'pyinstaller'])

    print('Collecting piece models:')
    if collect_models() == 0:
        print('  (none found - the built-in shapes will be used)')

    args = [
        'chess3d.py',
        '--name', 'Chess',
        '--onefile',                       # one single .exe
        '--noconfirm', '--clean',
        # Ursina and Panda3D load parts of themselves while running, which PyInstaller
        # can't see on its own - include them completely:
        '--collect-all', 'ursina',
        '--collect-all', 'panda3d',
        '--collect-all', 'direct',
        '--add-data', f'{STAGING}{os.pathsep}piece_models',
    ]
    args.append('--console' if '--console' in sys.argv else '--windowed')
    if os.path.isfile('icon.ico'):         # optional: put an icon.ico in the folder
        args += ['--icon', 'icon.ico']

    print('\nBuilding... (this takes a few minutes)')
    import PyInstaller.__main__
    PyInstaller.__main__.run(args)

    exe = os.path.join(HERE, 'dist', 'Chess.exe' if os.name == 'nt' else 'Chess')
    if os.path.isfile(exe):
        size = os.path.getsize(exe) / 1e6
        print(f'\nDone! Your game is here:\n  {exe}  ({size:.0f} MB)')
        print('Send that one file - nothing else is needed.')
    else:
        print('\nThe build did not produce Chess.exe - see the messages above.')


if __name__ == '__main__':
    main()
