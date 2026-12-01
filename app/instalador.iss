; Instalador do GraphoriText (Inno Setup 6). Compile depois de gerar dist\GraphoriText com PyInstaller.
; O AppId é o mesmo das versões até 0.9.0: a instalação substitui o registro antigo em "Aplicativos instalados".
#define AppVersion "0.9.12"
[Setup]
AppId={{6F0B2C1E-5C3A-4E1B-9A0D-C0B9E1A5F050}
AppName=GraphoriText
AppVersion={#AppVersion}
AppPublisher=Graphori
DefaultDirName={localappdata}\Programs\GraphoriText
UsePreviousAppDir=no
DefaultGroupName=GraphoriText
UsePreviousGroup=no
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=GraphoriText-{#AppVersion}-setup
SetupIconFile=assets\logo.ico
UninstallDisplayIcon={app}\GraphoriText.exe
UninstallDisplayName=GraphoriText
Compression=lzma2
SolidCompression=yes
LicenseFile=LICENSE
WizardStyle=modern

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; Flags: unchecked

[InstallDelete]
; atalhos das versões até 0.9.0, que abririam a versão anterior
Type: files; Name: "{userdesktop}\CORPLEXA.lnk"
Type: filesandordirs; Name: "{userprograms}\CORPLEXA"

[Files]
Source: "dist\GraphoriText\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\GraphoriText"; Filename: "{app}\GraphoriText.exe"
Name: "{group}\Manual do GraphoriText"; Filename: "{app}\_internal\docs\Manual_GraphoriText.pdf"
Name: "{userdesktop}\GraphoriText"; Filename: "{app}\GraphoriText.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\GraphoriText.exe"; Description: "Abrir o GraphoriText"; Flags: nowait postinstall skipifsilent
