; LiCeR-720+ v1.1.06 self-contained installer - Inno Setup 6
; Output: C:\Users\Bag-5\Downloads\LiCeR-720-Plus-Setup-1.1.06.exe
; Installs: frozen PySide6 desktop app (PyInstaller onedir) - no Python needed.
; v1.1: real club crests + country flags seeded, .env seeded (keys), trimmed
; Qt bundle (no WebEngine/QML), in-app data refresh + AI prediction panel.
; Persistent user data lives in C:\ProgramData\LiCeR-720+ (never in the install
; dir, never deleted on install/uninstall/upgrade). Data/crest templates are
; seeded onlyifdoesntexist, so upgrades keep the user's newer files.
; Same AppId for every version -> in-place upgrade.

#define MyAppName "LiCeR-720+"
#define MyAppVersion "1.1.06"
#define MyAppPublisher "LiCeR-720+"
#define MyAppId "{{C9FC059F-C0E5-4958-AA62-1DF4C4B73FF8}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\LiCeR-720+
DefaultGroupName=LiCeR-720+
DisableProgramGroupPage=yes
OutputDir=C:\Users\Bag-5\Downloads
OutputBaseFilename=LiCeR-720-Plus-Setup-1.1.06
SetupIconFile=C:\Users\Bag-5\Desktop\LiCeR-720-Plus_10\packaging\licer_app.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\LiCeR-720-Plus.exe
VersionInfoVersion=1.1.6
VersionInfoDescription=LiCeR-720+ self-contained desktop installer
AppComments=Football analysis and record-keeping. Bundled PySide6 runtime, no Python install required.
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Dirs]
Name: "{commonappdata}\LiCeR-720+\data"; Permissions: users-modify
Name: "{commonappdata}\LiCeR-720+\crests"; Permissions: users-modify
Name: "{commonappdata}\LiCeR-720+\Logs"; Permissions: users-modify

[Files]
Source: "C:\Users\Bag-5\Desktop\LiCeR-720-Plus_10\packaging\dist\stage\LiCeR-720+\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Seed data/crests into ProgramData only where the user has no file yet.
Source: "C:\Users\Bag-5\Desktop\LiCeR-720-Plus_10\data\*.csv"; DestDir: "{commonappdata}\LiCeR-720+\data"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "C:\Users\Bag-5\Desktop\LiCeR-720-Plus_10\crests\*"; DestDir: "{commonappdata}\LiCeR-720+\crests"; Flags: onlyifdoesntexist uninsneveruninstall recursesubdirs createallsubdirs
; .env template for API keys (OpenRouter / API-Football / Odds API) - user's file wins.
Source: "C:\Users\Bag-5\Desktop\LiCeR-720-Plus_10\.env.example"; DestDir: "{commonappdata}\LiCeR-720+"; DestName: ".env"; Flags: onlyifdoesntexist uninsneveruninstall

[Icons]
Name: "{group}\LiCeR-720+"; Filename: "{app}\LiCeR-720-Plus.exe"
Name: "{autodesktop}\LiCeR-720+"; Filename: "{app}\LiCeR-720-Plus.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LiCeR-720-Plus.exe"; Description: "Launch LiCeR-720+"; Flags: nowait postinstall shellexec skipifsilent

; NOTE: no [UninstallRun] - uninstaller never deletes C:\ProgramData\LiCeR-720+ (user data preserved).

[Code]
function IsVCRedistInstalled: Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Version', Version);
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpWelcome then
  begin
    if not IsVCRedistInstalled then
      MsgBox('Microsoft Visual C++ Redistributable (x64) was not detected.' + #13#10 +
             'The bundled Qt/PySide6 runtime needs it.' + #13#10 +
             'Please install it from https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist and re-run if the app fails to start.',
             mbInformation, MB_OK);
  end;
end;





