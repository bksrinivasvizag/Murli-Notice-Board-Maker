; Inno Setup recipe. build.ps1 runs it and gives the version.
#define AppName "Murli Notice Board Maker"
#define Page "https://github.com/bksrinivasvizag/Murli-Notice-Board-Maker"
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{1F1DF163-6F82-436B-ABBD-8EFA6346FD48}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppName}
AppPublisherURL={#Page}
AppSupportURL={#Page}/issues
AppUpdatesURL={#Page}/releases
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Asks "only for me" or "for all users"; only the second one needs an administrator.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
UsedUserAreasWarning=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\Installer
OutputBaseFilename={#AppName} Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#AppName}.exe
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4

[Tasks]
Name: "desktopicon"; Description: "Put an icon on the &desktop"

[InstallDelete]
; An update must not leave old library files beside the new ones.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "build\dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppName}.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; Tasks: desktopicon

[UninstallDelete]
; The options and the last text are remembered here. PDF and Word files are never touched.
Type: files; Name: "{userappdata}\Murli Notice Board\saved.json"
Type: dirifempty; Name: "{userappdata}\Murli Notice Board"
Type: filesandordirs; Name: "{localappdata}\Murli Notice Board"

[Run]
Filename: "{app}\{#AppName}.exe"; Description: "Open {#AppName}"; Flags: nowait postinstall skipifsilent
; “Update now” in the app: it opens again by itself.
Filename: "{app}\{#AppName}.exe"; Flags: nowait runasoriginaluser; Check: HasParam('/RESTART')

[Code]
{ True when Setup was started with this word. The app gives /UPDATE, and /RESTART for “Update now”. }
function HasParam(const Name: String): Boolean;
var
  Number: Integer;
begin
  Result := False;
  for Number := 1 to ParamCount do
    if CompareText(ParamStr(Number), Name) = 0 then
      Result := True;
end;

{ Setup removes the old library files before it copies the new ones. If the app is open, the copying
  fails and leaves it broken, so find that out while nothing has been changed yet. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Tries, Most: Integer;
  AppFile: String;
begin
  Result := '';
  AppFile := ExpandConstant('{app}\{#AppName}.exe');
  if not FileExists(AppFile) then
    exit;
  Most := 10;
  if HasParam('/UPDATE') then
    Most := 240;          { the app starts Setup while it closes, and may still be saving: wait two minutes }
  for Tries := 1 to Most do
  begin
    try
      TFileStream.Create(AppFile, fmOpenReadWrite).Free;
      exit;
    except
      Sleep(500);       { a virus scanner lets go of the file after a moment }
    end;
  end;
  Result := '{#AppName} is open. Close it, then run Setup again. Nothing has been changed.';
end;
