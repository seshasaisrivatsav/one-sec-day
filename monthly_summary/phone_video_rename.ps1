# Adapted entry point; original Desktop script is unchanged.
param([Parameter(Mandatory=$true)][string]$Folder,[string]$Month='', [switch]$Recurse,[switch]$Apply)
$ErrorActionPreference='Stop'
$python=Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'
$script=Join-Path $PSScriptRoot 'core.py'
$arguments=@($script,'--folder',$Folder,'--source','mobile','--kind','video')
if($Month){$arguments+=@('--month',$Month)}
if($Recurse){$arguments+='--recursive'}
if($Apply){$arguments+='--apply'}
& $python @arguments
if($LASTEXITCODE -ne 0){throw 'Rename operation failed'}
