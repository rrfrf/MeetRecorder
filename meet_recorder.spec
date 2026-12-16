# -*- mode: python ; coding: utf-8 -*-

"""
PyInstaller spec file for Meet Recorder.
Builds a standalone Windows executable with bundled ffmpeg and proper permissions.
"""

import sys
import os
from pathlib import Path

# Get the project root (spec file directory) - use current working directory
project_root = Path(os.getcwd())

# Add project root to path for imports
sys.path.insert(0, str(project_root))

# Import the main module to get version info
try:
    import meet_recorder
    version = getattr(meet_recorder, '__version__', '1.0.0')
except ImportError:
    version = '1.0.0'

# Find ffmpeg - try bundled first, then system
ffmpeg_path = None

# Check for bundled ffmpeg in assets/ffmpeg
bundled_ffmpeg = project_root / 'assets' / 'ffmpeg' / 'ffmpeg.exe'
if bundled_ffmpeg.exists():
    ffmpeg_path = str(bundled_ffmpeg)
else:
    # Check PATH
    for path in os.environ.get('PATH', '').split(os.pathsep):
        ffmpeg_exe = Path(path) / 'ffmpeg.exe'
        if ffmpeg_exe.exists():
            ffmpeg_path = str(ffmpeg_exe)
            break

    # Check common locations
    if not ffmpeg_path:
        common_paths = [
            r'C:\ffmpeg\bin\ffmpeg.exe',
            r'C:\Program Files\ffmpeg\bin\ffmpeg.exe',
            r'C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe',
        ]
        for p in common_paths:
            if Path(p).exists():
                ffmpeg_path = p
                break

# Data files to include
datas = [
    # Include config template and example
    (str(project_root / 'meet_recorder' / 'utils' / 'config.py'), 'meet_recorder/utils'),
    (str(project_root / 'meet_recorder' / 'summarizer' / 'config.example.yaml'), 'meet_recorder/summarizer'),
    # Include config.yaml if exists
    (str(project_root / 'config.yaml'), '.') if (project_root / 'config.yaml').exists() else None,
    # Include assets
    (str(project_root / 'assets' / 'icon.ico'), 'assets') if (project_root / 'assets' / 'icon.ico').exists() else None,
]

# Remove None entries
datas = [d for d in datas if d is not None]

# If ffmpeg found, bundle it as binary (not data) so it's in sys._MEIPASS
ffmpeg_binaries = []
if ffmpeg_path:
    ffmpeg_binaries.append((ffmpeg_path, '.'))

# Also include ffprobe if available
ffprobe_path = None
if ffmpeg_path:
    ffprobe_candidate = Path(ffmpeg_path).parent / 'ffprobe.exe'
    if ffprobe_candidate.exists():
        ffprobe_path = str(ffprobe_candidate)
        ffmpeg_binaries.append((ffprobe_path, '.'))

# Hidden imports - modules that PyInstaller might miss
hiddenimports = [
    # Core application modules
    'meet_recorder',
    'meet_recorder.recorder',
    'meet_recorder.recorder.meet_recorder',
    'meet_recorder.recorder.ffmpeg_wrapper',
    'meet_recorder.recorder.window_finder',
    'meet_recorder.summarizer',
    'meet_recorder.summarizer.transcriber',
    'meet_recorder.summarizer.frame_extractor',
    'meet_recorder.summarizer.llm_summarizer',
    'meet_recorder.summarizer.report_generator',
    'meet_recorder.summarizer.pipeline',
    'meet_recorder.summarizer.config',
    'meet_recorder.gui',
    'meet_recorder.gui.app',
    'meet_recorder.gui.record_tab',
    'meet_recorder.gui.recordings_tab',
    'meet_recorder.gui.settings_tab',
    'meet_recorder.utils',
    'meet_recorder.utils.config',
    'meet_recorder.utils.logging',
    'meet_recorder.utils.helpers',
    'meet_recorder.main',

    # Third-party - Core GUI
    'customtkinter',
    'tkinter',
    'tkinter.ttk',
    'tkinter.filedialog',
    'tkinter.messagebox',
    'tkinter.colorchooser',
    'tkinter.font',

    # Third-party - Audio/Transcription
    'faster_whisper',
    'faster_whisper.transcribe',
    'faster_whisper.vad',
    'faster_whisper.audio',
    'faster_whisper.utils',
    'faster_whisper.tokenizer',
    'ctranslate2',
    'ctranslate2.converters',
    'ctranslate2.specs',
    'ctranslate2.specs.model_spec',
    'tokenizers',
    'huggingface_hub',
    'huggingface_hub.utils',
    'huggingface_hub.hf_api',
    'huggingface_hub.file_download',
    'huggingface_hub._snapshot_download',
    'huggingface_hub._tree_cache',
    'huggingface_hub._commit',
    'av',
    'av.codec',
    'av.format',
    'av.utils',
    'av.audio',
    'av.video',
    'av.container',
    'av.frame',
    'av.packet',

    # Third-party - AI/LLM
    'ollama',
    'ollama._client',
    'ollama._types',

    # Third-party - Config & Logging
    'yaml',
    'loguru',

    # Third-party - Image Processing
    'PIL',
    'PIL.Image',
    'PIL.ImageDraw',
    'PIL.ImageFont',
    'PIL.ImageTk',
    'PIL._tkinter_finder',

    # Third-party - System
    'psutil',
    'pystray',
    'pystray._win32',
    'keyboard',
    'keyboard._winkeyboard',

    # Third-party - Utilities
    'numpy',
    'numpy.core',
    'numpy.core._exceptions',
    'numpy.core._multiarray_umath',
    'numpy.core._dtype',
    'numpy.core.numeric',
    'numpy.core.umath',
    'numpy.core.multiarray',
    'numpy.core.fromnumeric',
    'numpy.core.function_base',
    'numpy.core.arrayprint',
    'numpy.core.overrides',
    'numpy.core._asarray',
    'numpy.core._add_newdoc',
    'numpy.core._methods',
    'numpy.core._exceptions',
    'numpy.lib',
    'numpy.linalg',
    'numpy.fft',
    'numpy.random',
    'numpy.polynomial',
    'packaging',
    'packaging.version',
    'packaging.specifiers',
    'packaging.requirements',
    'tqdm',
    'requests',
    'requests.sessions',
    'requests.adapters',
    'requests.auth',
    'requests.cookies',
    'requests.models',
    'requests.structures',
    'requests.utils',
    'requests.exceptions',
    'requests.status_codes',
    'urllib3',
    'urllib3.connectionpool',
    'urllib3.util',
    'urllib3.util.retry',
    'urllib3.util.timeout',
    'certifi',
    'charset_normalizer',
    'idna',
    'filelock',
    'regex',
    'xxhash',
    'typing_extensions',

    # Standard library modules that might be missed
    'json',
    'csv',
    'sqlite3',
    'hashlib',
    'hmac',
    'secrets',
    'uuid',
    'datetime',
    'time',
    'threading',
    'multiprocessing',
    'multiprocessing.connection',
    'multiprocessing.reduction',
    'multiprocessing.spawn',
    'concurrent.futures',
    'asyncio',
    'asyncio.windows_events',
    'subprocess',
    'signal',
    'pathlib',
    'collections',
    'collections.abc',
    'functools',
    'itertools',
    'operator',
    'copy',
    'pickle',
    'shelve',
    'tempfile',
    'shutil',
    'glob',
    'fnmatch',
    're',
    'string',
    'textwrap',
    'unicodedata',
    'html',
    'html.parser',
    'urllib.parse',
    'urllib.request',
    'urllib.error',
    'http.client',
    'http.server',
    'email',
    'email.message',
    'email.mime',
    'email.mime.text',
    'email.mime.multipart',
    'email.mime.application',
    'base64',
    'binascii',
    'codecs',
    'locale',
    'calendar',
    'zoneinfo',
]

# Exclude unnecessary modules to reduce size
excludes = [
    'matplotlib',
    'pandas',
    'scipy',
    'sklearn',
    'jupyter',
    'notebook',
    'IPython',
    'pytest',
    'setuptools',
    'wheel',
    'pip',
    'distutils',
    'ensurepip',
    'venv',
    'virtualenv',
    'sphinx',
    'docutils',
    'pydoc',
    'pdb',
    'doctest',
    'unittest',
    'test',
    'tests',
    'torch',
    'torch.nn',
    'torch.nn.modules',
    'torch.nn.modules.conv',
    'torch.nn.modules.linear',
    'torch.nn.modules.activation',
    'torch.nn.modules.normalization',
    'torch.nn.modules.dropout',
    'torch.nn.modules.container',
    'torch.cuda',
    'torch.backends',
    'torch.distributed',
    'torchaudio',
    'torchaudio.functional',
    'torchaudio.transforms',
    'torchaudio',
    'torchaudio.functional',
    'torchaudio.transforms',
    'ctranslate2.converters.transformers',
    'ctranslate2.converters.transformers.model',
    'ctranslate2.specs.transformer_spec',
    'hf_xet',
    'networkx',
    'sympy',
    'mpmath',
    'tkinter.test',
    'tkinter.test.support',
    'ctypes.test',
    'multiprocessing.pool',
    'multiprocessing.managers',
    'distutils',
    'setuptools',
    'pkg_resources',
]

# Build configuration
block_cipher = None

# Collect numpy binaries and submodules
from PyInstaller.utils.hooks import collect_submodules, collect_data_files, collect_dynamic_libs

numpy_hiddenimports = collect_submodules('numpy')
numpy_binaries = collect_dynamic_libs('numpy')
numpy_datas = collect_data_files('numpy')

# Collect faster_whisper submodules
faster_whisper_hiddenimports = collect_submodules('faster_whisper')
faster_whisper_binaries = collect_dynamic_libs('faster_whisper')
faster_whisper_datas = collect_data_files('faster_whisper')

# Collect ctranslate2 submodules
ctranslate2_hiddenimports = collect_submodules('ctranslate2')
ctranslate2_binaries = collect_dynamic_libs('ctranslate2')

# Collect tokenizers
tokenizers_hiddenimports = collect_submodules('tokenizers')
tokenizers_binaries = collect_dynamic_libs('tokenizers')

# Collect huggingface_hub
huggingface_hub_hiddenimports = collect_submodules('huggingface_hub')

# Collect av
av_hiddenimports = collect_submodules('av')
av_binaries = collect_dynamic_libs('av')

# Analysis phase
a = Analysis(
    ['main.py'],
    pathex=[str(project_root)],
    binaries=numpy_binaries + faster_whisper_binaries + ctranslate2_binaries + tokenizers_binaries + av_binaries + ffmpeg_binaries,
    datas=datas + numpy_datas + faster_whisper_datas,
    hiddenimports=hiddenimports + numpy_hiddenimports + faster_whisper_hiddenimports + ctranslate2_hiddenimports + tokenizers_hiddenimports + huggingface_hub_hiddenimports + av_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# Filter out unnecessary binaries
a.binaries = [b for b in a.binaries if not any(ex in b[0] for ex in [
    'matplotlib', 'test', 'pytest', 'setuptools', 'wheel', 'pip', 'distutils'
])]

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# EXE configuration - exclude ffmpeg from UPX to avoid decompression errors
upx_exclude_list = ['ffmpeg.exe', 'ffprobe.exe']

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='MeetRecorder',
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,
    upx=True,
    upx_exclude=upx_exclude_list,
    runtime_tmpdir=None,
    console=False,  # No console window for GUI app
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(project_root / 'assets' / 'icon.ico') if (project_root / 'assets' / 'icon.ico').exists() else None,
    version='version_info.txt' if (project_root / 'version_info.txt').exists() else None,
    # UAC manifest for audio capture permissions
    uac_admin=False,
    uac_uiaccess=False,
)

# Create version info file if it doesn't exist
version_info_path = project_root / 'version_info.txt'
if not version_info_path.exists():
    version_info_content = f"""
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({version.replace('.', ', ')}, 0),
    prodvers=({version.replace('.', ', ')}, 0),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          u'040904B0',
          [
            StringStruct(u'CompanyName', u'MeetRecorder'),
            StringStruct(u'FileDescription', u'Google Meet Recorder & Summarizer'),
            StringStruct(u'FileVersion', u'{version}'),
            StringStruct(u'InternalName', u'MeetRecorder'),
            StringStruct(u'LegalCopyright', u'Copyright (C) 2024'),
            StringStruct(u'OriginalFilename', u'MeetRecorder.exe'),
            StringStruct(u'ProductName', u'MeetRecorder'),
            StringStruct(u'ProductVersion', u'{version}'),
          ]
        )
      ]
    ),
    VarFileInfo([VarStruct(u'Translation', [1033, 1200])])
  ]
)
"""
    with open(version_info_path, 'w') as f:
        f.write(version_info_content.strip())