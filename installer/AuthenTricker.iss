; AuthenTricker — ตัวติดตั้ง (Inno Setup 6)
; build:  ISCC.exe /DAppVersion=1.0.0 installer\AuthenTricker.iss
; ต้อง build AuthenTricker.exe ด้วย PyInstaller ไว้ที่ dist-release\AuthenTricker.exe ก่อน
; ผลลัพธ์: dist-release\AuthenTricker-Setup.exe (แนบไปกับ GitHub release ทุกครั้ง)

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; ห้ามเปลี่ยน AppId: ใช้ระบุว่าเป็นโปรแกรมเดิมตอนอัปเดต/ถอนการติดตั้ง
AppId={{65C87654-4927-43DC-8624-CB75A00161C7}
AppName=AuthenTricker
AppVersion={#AppVersion}
AppVerName=AuthenTricker {#AppVersion}
AppPublisher=AuthenChart
AppPublisherURL=https://github.com/arofatsabuding/authenchart-tricker-windows
AppUpdatesURL=https://github.com/arofatsabuding/authenchart-tricker-windows/releases
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\AuthenTricker
DisableDirPage=no
UsePreviousAppDir=yes
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist-release
OutputBaseFilename=AuthenTricker-Setup
SetupIconFile=..\app.ico
UninstallDisplayIcon={app}\AuthenTricker.exe
UninstallDisplayName=AuthenTricker
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "สร้าง shortcut บน Desktop"; GroupDescription: "ตัวเลือกเพิ่มเติม:"
Name: "startup"; Description: "เปิด AuthenTricker อัตโนมัติเมื่อเปิดเครื่อง"; GroupDescription: "ตัวเลือกเพิ่มเติม:"

[Files]
Source: "..\dist-release\AuthenTricker.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\app.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\AuthenTricker"; Filename: "{app}\AuthenTricker.exe"; IconFilename: "{app}\app.ico"
Name: "{autodesktop}\AuthenTricker"; Filename: "{app}\AuthenTricker.exe"; IconFilename: "{app}\app.ico"; Tasks: desktopicon
; เปิดอัตโนมัติเมื่อเปิดเครื่อง (แบบเดียวกับ AuthenAPI): admin install → {autostartup} = Startup ของทุก user
Name: "{autostartup}\AuthenTricker"; Filename: "{app}\AuthenTricker.exe"; IconFilename: "{app}\app.ico"; Tasks: startup

[InstallDelete]
; ลบ shortcut Startup เดิมก่อน (ติดตั้งใหม่แล้วไม่ติ๊ก = ไม่เปิดอัตโนมัติ) และของ user คนเดียวที่อาจค้างไว้
Type: files; Name: "{autostartup}\AuthenTricker.lnk"
Type: files; Name: "{userstartup}\AuthenTricker.lnk"

[Registry]
; รายการ Run ใน registry ที่ v1.0.0 สร้างไว้: ถอนการติดตั้ง → ลบ (โปรแกรมก็ลบเองตอนเปิด)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "AuthenTricker"; Flags: uninsdeletevalue dontcreatekey

[Run]
; ไม่มี skipifsilent: ตอนอัปเดตอัตโนมัติ (/SILENT) จะเปิดโปรแกรมกลับขึ้นมาเอง
; runasoriginaluser: เปิดด้วยสิทธิ์ผู้ใช้ปกติ config จะได้อยู่ใน %APPDATA% ของผู้ใช้คนนั้น
Filename: "{app}\AuthenTricker.exe"; Description: "เปิด AuthenTricker ตอนนี้"; Flags: nowait postinstall runasoriginaluser

[Code]
procedure KillRunningApp();
var
  ResultCode: Integer;
begin
  { PyInstaller onefile มี 2 โปรเซสชื่อเดียวกัน: /T ปิดทั้งต้นไม้ }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM AuthenTricker.exe', '', SW_HIDE,
       ewWaitUntilTerminated, ResultCode);
  Sleep(800);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  KillRunningApp();
  Result := '';
end;

function InitializeUninstall(): Boolean;
begin
  KillRunningApp();
  Result := True;
end;
