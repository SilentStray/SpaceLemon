# Builds "SpaceLemon Studio.exe" from app\ui. Only needed after changing those files.
# Needs a .NET SDK to build. The result runs on the .NET Framework that is part of Windows.
param([string]$Out = (Join-Path (Split-Path $PSScriptRoot) 'SpaceLemon Studio.exe'), [string[]]$Extra = @(), [string]$Define = '')
$ui = Join-Path (Split-Path $PSScriptRoot) 'app\ui'
$fw = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$csc = Get-ChildItem "$env:ProgramFiles\dotnet\sdk\*\Roslyn\bincore\csc.dll" | Sort-Object { [version]($_.FullName -replace '.*\\sdk\\([\d.]+).*', '$1') } | Select-Object -Last 1
if (-not $csc) { throw 'No .NET SDK found.' }
$refs = 'mscorlib','System','System.Core','System.Xml','System.Xaml','System.Net.Http','System.Web.Extensions','System.Drawing','System.Windows.Forms','System.IO.Compression' | ForEach-Object { "-r:$fw\$_.dll" }
$refs += 'WindowsBase','PresentationCore','PresentationFramework','UIAutomationTypes','UIAutomationProvider','ReachFramework','System.Printing' | ForEach-Object { "-r:$fw\WPF\$_.dll" }
$a = @('-nologo','-noconfig','-nostdlib','-target:winexe','-platform:x64','-optimize','-langversion:latest','-nowarn:1701,1702', "-out:$Out", "-win32icon:$ui\..\icon.ico", "-win32manifest:$ui\app.manifest", "-resource:$ui\theme.xaml,theme.xaml") + $refs
if ($Define) { $a += "-define:$Define" }
& dotnet exec $csc.FullName @a (Get-ChildItem "$ui\*.cs").FullName @Extra
if ($LASTEXITCODE) { throw 'The window was not built.' }
"Built $Out"
