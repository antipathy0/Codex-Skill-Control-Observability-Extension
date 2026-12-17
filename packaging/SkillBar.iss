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
VersionInfoProductName={#ProductName}
VersionInfoTextVersion={#ProductVersion}.0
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
english.Settings=Startup and updates
chinesesimp.Settings=启动与更新
english.Login=Watch for Codex launches when I sign in to Windows
chinesesimp.Login=登录 Windows 后监听 Codex 启动
english.NoAudit=Start without usage recording
chinesesimp.NoAudit=启动且不采集调用记录
english.LaunchBar=Launch Codex Skill Bar (exit Codex first)
chinesesimp.LaunchBar=启动 Codex Skill Bar（请先完全退出 Codex）

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "loginwatch"; Description: "{cm:Login}"; Flags: unchecked; Check: IsFreshInstall

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{group}\{cm:Settings}"; Filename: "{app}\{#Launcher}"; WorkingDir: "{app}"; Parameters: "-Settings"
Name: "{group}\{#ProductName}"; Filename: "{app}\{#Launcher}"; WorkingDir: "{app}"
Name: "{group}\{cm:Diagnostics}"; Filename: "{app}\{#Launcher}"; Parameters: "-CheckCompatibility"; WorkingDir: "{app}"
Name: "{group}\{cm:NoAudit}"; Filename: "{app}\{#Launcher}"; Parameters: "-NoSkillAudit"; WorkingDir: "{app}"
Name: "{userdesktop}\{#ProductName}"; Filename: "{app}\{#Launcher}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#Launcher}"; Parameters: "-WatchOnLogin"; Flags: nowait runhidden; Check: LoginEnabled
Filename: "{app}\{#Launcher}"; Description: "{cm:LaunchBar}"; Flags: postinstall nowait skipifsilent unchecked

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "CodexSkillBar"; ValueData: """{app}\{#Launcher}"" -WatchOnLogin"; Tasks: loginwatch; Flags: createvalueifdoesntexist

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';

function IsFreshInstall: Boolean;
begin
  Result := not RegKeyExists(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{DBA94401-7C32-442A-9600-AB27BF46DE0F}_is1')
    and not RegValueExists(HKCU, RunKey, 'CodexSkillBar');
end;

function LoginEnabled: Boolean;
var
  Command: String;
begin
  Result := RegQueryStringValue(HKCU, RunKey, 'CodexSkillBar', Command) and
    (CompareText(Command, ExpandConstant('"{app}\{#Launcher}" -WatchOnLogin')) = 0);
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if Step = usUninstall then begin
    if LoginEnabled then
      RegDeleteValue(HKCU, RunKey, 'CodexSkillBar');
    RegDeleteValue(HKCU, 'Software\CodexSkillBar', 'AutoUpdate');
    RegDeleteValue(HKCU, 'Software\CodexSkillBar', 'LastChecked');
    RegDeleteValue(HKCU, 'Software\CodexSkillBar', 'UpdateStatus');
  end;
end;
