# -*- mode: python ; coding: utf-8 -*-
import os

block_cipher = None

# Get the absolute path to src directory
src_path = os.path.abspath('src')

a = Analysis(['tools\\main.py'],
             pathex=[src_path],
             binaries=[],
             datas=[],
             hiddenimports=['click', 'forensicsim', 'forensicsim.parser', 'forensicsim.backend', 'forensicsim.consts',
                           'ccl_chromium_reader', 'dataclasses_json', 'bs4', 'beautifulsoup4', 'soupsieve',
                           'typing_extensions', 'marshmallow', 'typing_inspect', 'mypy_extensions'],
             hookspath=[],
             runtime_hooks=[],
             excludes=[],
             win_no_prefer_redirects=False,
             win_private_assemblies=False,
             cipher=block_cipher,
             noarchive=False)
pyz = PYZ(a.pure, a.zipped_data,
             cipher=block_cipher)
exe = EXE(pyz,
          a.scripts,
          a.binaries,
          a.zipfiles,
          a.datas,
          name='ms_teams_parser',
          debug=False,
          strip=False,
          upx=True,
          runtime_tmpdir=None,
          console=True )
