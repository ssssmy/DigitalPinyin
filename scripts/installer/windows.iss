; ProjectRoot and ProductVersion are passed by windows.ps1.
[Setup]
AppId=io.github.ssssmy.DigitalPinyin
AppName=DigitalPinyin
AppVersion={#ProductVersion}
VersionInfoVersion={#ProductVersion}.0
AppPublisher=ssssmy
AppPublisherURL=https://github.com/ssssmy/DigitalPinyin
AppSupportURL=https://github.com/ssssmy/DigitalPinyin/issues
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DefaultDirName={localappdata}\Programs\DigitalPinyin
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\DigitalPinyin.exe
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
OutputDir={#ProjectRoot}\release
OutputBaseFilename=DigitalPinyin-{#ProductVersion}-Windows-x64-Setup

[Files]
Source: "{#ProjectRoot}\dist\DigitalPinyin\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#ProjectRoot}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#ProjectRoot}\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion recursesubdirs
Source: "{#ProjectRoot}\digitalpinyin\data\NOTICE.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\DigitalPinyin"; Filename: "{app}\DigitalPinyin.exe"; WorkingDir: "{app}"

[Run]
Filename: "{app}\DigitalPinyin.exe"; Description: "{cm:LaunchProgram,DigitalPinyin}"; Flags: nowait postinstall skipifsilent
