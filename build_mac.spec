# -*- mode: python ; coding: utf-8 -*-
# PyInstaller-Spec für macOS .app-Bundle
# Data/ und Models/ werden direkt ins Bundle eingebettet

block_cipher = None

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('Data', 'Data'),        # Konfig, Bilder, Logs
        ('Models', 'Models'),    # YOLO-Modelle (.pt)
    ],
    hiddenimports=[
        'torch',
        'torchvision',
        'cv2',
        'numpy',
        'yaml',
        'ultralytics',
        'PIL',
        'PIL.Image',
        'PIL.ImageTk',
        'tkinter',
        'tkinter.ttk',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'torch_directml',   # Windows-only, nicht auf macOS
        'matplotlib',
        'IPython',
        'jupyter',
    ],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='AI-Regie',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon='Data/AI-Regie.icns',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    name='AI-Regie',
)

app = BUNDLE(
    coll,
    name='AI-Regie.app',
    icon='Data/AI-Regie.icns',
    bundle_identifier='de.ai-regie.app',
    info_plist={
        'CFBundleDisplayName': 'AI-Regie',
        'CFBundleShortVersionString': '1.0.0',
        'CFBundleVersion': '1.0.0',
        'NSHighResolutionCapable': True,
        'NSCameraUsageDescription': 'AI-Regie benötigt Kamerazugriff für die Spielfeld-Erkennung.',
        'NSMicrophoneUsageDescription': 'AI-Regie benötigt keinen Mikrofonzugriff.',
        'LSApplicationCategoryType': 'public.app-category.sports',
        'NSRequiresAquaSystemAppearance': False,
    },
)
