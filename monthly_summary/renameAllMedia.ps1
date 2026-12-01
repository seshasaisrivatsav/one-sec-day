param([Parameter(Mandatory=$true)][string]$Folder,[string]$Month='',[string]$Timezone='',[switch]$Recurse,[switch]$ModifiedFallback,[switch]$Apply)
$ErrorActionPreference='Stop'
$python=Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'
$arguments=@((Join-Path $PSScriptRoot 'core.py'),'--folder',$Folder,'--source','auto','--kind','auto')
if($Month){$arguments+=@('--month',$Month)}
if($Timezone){$arguments+=@('--timezone',$Timezone)}
if($Recurse){$arguments+='--recursive'}
if($ModifiedFallback){$arguments+='--modified-fallback'}
if($Apply){$arguments+='--apply'}
& $python @arguments
if($LASTEXITCODE -ne 0){throw 'Rename operation failed'}
