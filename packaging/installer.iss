; Instalador de Separa Studio (Inno Setup 6).
; Compilar:  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" packaging\installer.iss
; Por defecto instala por usuario (sin pedir administrador) en
; %LOCALAPPDATA%\Programs\Separa Studio. Los modelos, cachés y registros viven en
; %LOCALAPPDATA%\SeparaStudio y NO se borran al desinstalar salvo que el usuario lo pida.

#define AppName "Separa Studio"
#define AppVersion "0.1.0"
#define AppPublisher "CAMBIAR: nombre del editor"
#define AppExe "SeparaStudio.exe"

[Setup]
AppId={{7C1E4A5B-2F6D-4E8A-9B3C-5D1F0A2E6B71}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist\release
OutputBaseFilename=SeparaStudio-Setup-{#AppVersion}-x64
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ChangesAssociations=yes
DisableProgramGroupPage=yes
; Firma (opcional): configura SignTool en Inno Setup y descomenta.
; SignTool=signtool $f

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; Flags: unchecked

[Files]
Source: "..\dist\SeparaStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Asociación de proyectos .separa (doble clic abre la app).
Root: HKA; Subkey: "Software\Classes\.separa"; ValueType: string; ValueName: ""; ValueData: "SeparaStudio.Project"; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\SeparaStudio.Project"; ValueType: string; ValueName: ""; ValueData: "Proyecto de Separa Studio"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\SeparaStudio.Project\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExe},0"
Root: HKA; Subkey: "Software\Classes\SeparaStudio.Project\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""

[Run]
Filename: "{app}\{#AppExe}"; Description: "Abrir {#AppName}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: string;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{localappdata}\SeparaStudio');
    if DirExists(DataDir) then
      if MsgBox('¿Borrar también los modelos descargados, cachés y registros (' + DataDir + ')?' + #13#10 +
                'Tus canciones, pistas y proyectos NO se borran.', mbConfirmation, MB_YESNO) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
