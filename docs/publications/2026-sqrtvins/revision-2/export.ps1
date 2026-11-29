$ErrorActionPreference = 'Stop'
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
$w.AutomationSecurity = 3
try {
    foreach ($n in @('mnn','it-standard')) {
        $d = $w.Documents.Open((Join-Path $PSScriptRoot ($n+'-sqrtvins.docx')),$false,$true)
        try {
            $d.Repaginate()
            Write-Output ($n+' pages='+$d.ComputeStatistics(2))
            foreach ($shape in $d.InlineShapes) {
                if ($shape.Type -eq 1) { Write-Output $shape.OLEFormat.ProgID }
            }
            $d.ExportAsFixedFormat((Join-Path $PSScriptRoot ($n+'-sqrtvins.pdf')),17)
        } finally { $d.Close(0) }
    }
} finally { $w.Quit() }

