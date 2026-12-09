; Inno Setup script: builds dist\SlouchMonitor-Setup.exe from the PyInstaller output.
[Setup]
AppName=Slouch Monitor
AppVersion=1.0.0
DefaultDirName={autopf}\Slouch Monitor
DefaultGroupName=Slouch Monitor
OutputDir=..\dist
OutputBaseFilename=SlouchMonitor-Setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
SetupIconFile=app.ico

[Files]
Source: "..\dist\SlouchMonitor\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Slouch Monitor"; Filename: "{app}\SlouchMonitor.exe"
Name: "{autodesktop}\Slouch Monitor"; Filename: "{app}\SlouchMonitor.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"

[Run]
Filename: "{app}\SlouchMonitor.exe"; Description: "Launch Slouch Monitor"; Flags: nowait postinstall skipifsilent
