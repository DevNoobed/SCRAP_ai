#define MyAppName "SCRAP"
#define MyAppVersion "0.2.0"
#define MyAppPublisher "SCRAP"
#define MyAppExeName "SCRAP.exe"

[Setup]
AppId={{B1A2E3D4-2A10-4D0D-90A1-5C4F9B8D1101}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\SCRAP
DefaultGroupName=SCRAP
OutputDir=dist
OutputBaseFilename=SCRAP-Setup-{#MyAppVersion}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayIcon={app}\SCRAP.exe

[Files]
Source: "dist\SCRAP\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\SCRAP"; Filename: "{app}\SCRAP.exe"
Name: "{autodesktop}\SCRAP"; Filename: "{app}\SCRAP.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Run]
Filename: "{app}\SCRAP.exe"; Description: "Launch SCRAP"; Flags: nowait postinstall skipifsilent
