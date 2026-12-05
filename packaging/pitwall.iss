; Instalador de pitwall (Inno Setup 6).
; Compilar: .venv/Scripts/python packaging/build_installer.py
; Manual:   ISCC /DMyAppVersion=<versión> packaging\pitwall.iss

#ifndef MyAppVersion
  #define MyAppVersion "0.0.0-dev"
#endif

[Setup]
; AppId: identifica la aplicación para actualizar/desinstalar. NO CAMBIAR NUNCA este GUID.
AppId={{1A40895D-8E8E-4229-8242-59BE97C220BF}
AppName=pitwall
AppVersion={#MyAppVersion}
AppVerName=pitwall {#MyAppVersion}
AppPublisher=Hugo Rodriguez
AppPublisherURL=https://pitwall-f1-es.vercel.app
AppSupportURL=https://github.com/Hugororo2003/pitwall/issues
AppUpdatesURL=https://github.com/Hugororo2003/pitwall/releases
VersionInfoVersion={#MyAppVersion}
PrivilegesRequired=lowest
DefaultDirName={autopf}\pitwall
DisableProgramGroupPage=yes
DisableDirPage=auto
UninstallDisplayIcon={app}\pitwall.exe
SetupIconFile=pitwall.ico
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
RestartApplications=no
; Mutex de la app (Local\pitwall-desktop): Inno busca el nombre en el espacio de sesión.
AppMutex=pitwall-desktop
OutputDir=..\build\instalador
OutputBaseFilename=pitwall-setup-{#MyAppVersion}

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Evita restos de versiones anteriores
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\build\dist\pitwall\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD-PARTY-NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\pitwall"; Filename: "{app}\pitwall.exe"
Name: "{autodesktop}\pitwall"; Filename: "{app}\pitwall.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\pitwall.exe"; Description: "Abrir pitwall"; Flags: postinstall nowait skipifsilent

[Code]
const
  WebView2Guid = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WebView2Url = 'https://go.microsoft.com/fwlink/p/?LinkId=2124703';

function WebView2Installed(): Boolean;
var
  Ver: String;
begin
  Result := False;
  if RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\' + WebView2Guid, 'pv', Ver) then
    Result := (Ver <> '') and (Ver <> '0.0.0.0');
  if (not Result) and
     RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\' + WebView2Guid, 'pv', Ver) then
    Result := (Ver <> '') and (Ver <> '0.0.0.0');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ErrorCode: Integer;
begin
  if (CurStep = ssInstall) and (not WizardSilent) and (not WebView2Installed()) then
  begin
    if MsgBox('pitwall necesita "Microsoft Edge WebView2" para mostrar su ventana y no se ha encontrado en este equipo.' + #13#10#13#10 +
              'La instalación continuará, pero pitwall no se abrirá hasta que lo instales.' + #13#10#13#10 +
              '¿Quieres abrir ahora la página de descarga?', mbInformation, MB_YESNO) = IDYES then
      ShellExec('open', WebView2Url, '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
  end;
end;
