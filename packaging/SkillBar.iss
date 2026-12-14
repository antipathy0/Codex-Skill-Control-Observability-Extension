#define ProductName "Codex Skill Bar"
#define ProductUrl "https://github.com/antipathy0/Codex-Skill-Control-Observability-Extension"
#define Launcher "dist\CodexSkillBar.exe"

[Setup]
AppId={{DBA94401-7C32-442A-9600-AB27BF46DE0F}
AppName={#ProductName}
AppVersion={#ProductVersion}
AppPublisher=antipathy0
AppPublisherURL={#ProductUrl}
AppSupportURL={#ProductUrl}/issues
AppUpdatesURL={#ProductUrl}/releases
VersionInfoVersion={#ProductVersion}.0
DefaultDirName={localappdata}\Programs\CodexSkillBar
DefaultGroupName={#ProductName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0
DisableProgramGroupPage=yes
DisableDirPage=auto
DisableWelcomePage=no
WizardStyle=modern
WizardSizePercent=110
SetupIconFile=..\control-panel\native-prototype\SkillBar.ico
UninstallDisplayIcon={app}\{#Launcher}
LicenseFile=..\LICENSE
OutputBaseFilename=CodexSkillBar-{#ProductVersion}-windows-x64-setup
Compression=lzma2/max
SolidCompression=yes
CloseApplications=no
RestartApplications=no
AppMutex=Local\CodexSkillBar.Installed
AllowNoIcons=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Messages]
english.WelcomeLabel2=This extension adds a Skill toolbar to the Microsoft Store version of Codex. Python is included.%n%nExit Codex from the system tray before using the new shortcut. The original shortcut stays unchanged. Local usage recording is enabled after verification. The Start menu also includes an option without recording.
chinesesimp.WelcomeLabel2=在 Microsoft Store 版 Codex 中搜索和调用 Skill，查看调用记录。安装包已包含 Python。%n%n使用新快捷方式前，请从托盘退出 Codex。原有入口保持不变。验证通过后默认在本机记录调用，也可从开始菜单选择不采集的入口。

[CustomMessages]
english.Diagnostics=Compatibility check
chinesesimp.Diagnostics=兼容性诊断
english.NoAudit=Start without usage recording
chinesesimp.NoAudit=启动且不采集调用记录
english.LaunchBar=Launch Codex Skill Bar (exit Codex first)
chinesesimp.LaunchBar=启动 Codex Skill Bar（请先完全退出 Codex）

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{group}\{#ProductName}"; Filename: "{app}\{#Launcher}"; WorkingDir: "{app}"
Name: "{group}\{cm:Diagnostics}"; Filename: "{app}\{#Launcher}"; Parameters: "-CheckCompatibility"; WorkingDir: "{app}"
Name: "{group}\{cm:NoAudit}"; Filename: "{app}\{#Launcher}"; Parameters: "-NoSkillAudit"; WorkingDir: "{app}"
Name: "{userdesktop}\{#ProductName}"; Filename: "{app}\{#Launcher}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#Launcher}"; Description: "{cm:LaunchBar}"; Flags: postinstall nowait skipifsilent unchecked
