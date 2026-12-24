; The Windows installer (Inno Setup).
;   iscc /DVersion=0.3.0 packaging\desktop\midi-bridge.iss
; expects dist\MIDI Bridge (from PyInstaller)

[Setup]
AppId={{4D0A7F63-52B9-4E0D-8B1F-93C7A6E5D214}
AppName=MIDI Bridge
AppVersion={#Version}
AppVerName=MIDI Bridge {#Version}
AppPublisher=William Maitland
AppPublisherURL=https://williammaitland.net/apps.html#midi-bridge
AppSupportURL=https://github.com/anotherwildo/midi-bridge/issues
SourceDir=..\..
OutputDir=dist
OutputBaseFilename=MIDI-Bridge-{#Version}-Windows-Setup
DefaultDirName={autopf}\MIDI Bridge
DefaultGroupName=MIDI Bridge
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\MIDI Bridge.exe
SetupIconFile=build\midi-bridge.ico
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
MinVersion=10.0.17763
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UsedUserAreasWarning=no
CloseApplications=force

[Tasks]
Name: "desktopicon"; Description: "Add a desktop shortcut"; Flags: unchecked

[InstallDelete]
; an update replaces the app's own files, so none are left over from the old version
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\MIDI Bridge\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Registry]
; "Start at login" goes with the app when it's uninstalled
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "MIDI Bridge"; ValueType: none; Flags: uninsdeletevalue dontcreatekey

[Icons]
Name: "{autoprograms}\MIDI Bridge"; Filename: "{app}\MIDI Bridge.exe"
Name: "{autodesktop}\MIDI Bridge"; Filename: "{app}\MIDI Bridge.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MIDI Bridge.exe"; Description: "Open MIDI Bridge"; Flags: nowait postinstall skipifsilent
