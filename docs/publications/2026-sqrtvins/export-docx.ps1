param([Parameter(Mandatory=$true)][string]$InputFile,[Parameter(Mandatory=$true)][string]$OutputPdf)
$ErrorActionPreference = 'Stop'
$sourcePath = (Resolve-Path -LiteralPath $InputFile).Path
$targetPath = [System.IO.Path]::GetFullPath($OutputPdf)
[System.IO.Directory]::CreateDirectory([System.IO.Path]::GetDirectoryName($targetPath)) | Out-Null
$wordApp = New-Object -ComObject Word.Application
$wordApp.Visible = $false
$wordApp.DisplayAlerts = 0
$wordApp.AutomationSecurity = 3
$document = $null
try {
    $document = $wordApp.Documents.Open($sourcePath,$false,$true)
    $document.Repaginate()
    $document.ExportAsFixedFormat($targetPath,17)
    Write-Output ('Pages=' + $document.ComputeStatistics(2))
    Write-Output ('PDF=' + $targetPath)
} finally {
    if ($null -ne $document) { $document.Close(0); [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($document) }
    $wordApp.Quit()
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($wordApp)
}
