param([string]$CsvFile, [string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
$culture = [Globalization.CultureInfo]::InvariantCulture
$root = (Resolve-Path $OutputDirectory).Path
$rows = @(Import-Csv -LiteralPath $CsvFile)
$excel = New-Object -ComObject Excel.Application
$excel.Visible = $false
$excel.DisplayAlerts = $false
try {
    $book = $excel.Workbooks.Add()
    $sheet = $book.Worksheets(1)
    $sheet.Name = 'Измерения'
    $sheet.Cells.Item(1,1) = 'Серия'
    $sheet.Cells.Item(1,2) = 'Исходный шаг, м'
    $sheet.Cells.Item(1,3) = 'QR в FP64, м'
    $i = 2
    foreach ($row in $rows) {
        $sheet.Cells.Item($i,1) = $row.flight
        $sheet.Cells.Item($i,2) = [double]::Parse($row.off_max_pose_step_m,$culture)
        $sheet.Cells.Item($i,3) = [double]::Parse($row.qr_max_pose_step_m,$culture)
        $i++
    }
    $sheet.Columns.AutoFit() | Out-Null
    $chartContainer = $sheet.ChartObjects().Add(320,0,390,282)
    $chart = $chartContainer.Chart
    $chart.ChartType = -4169
    $chart.HasLegend = $false
    $chart.HasTitle = $false
    while ($chart.SeriesCollection().Count -gt 0) { $chart.SeriesCollection(1).Delete() }
    $sheet.Range('E2').Formula = '=0.1'
    $sheet.Range('E3').Formula = '=10000'
    $line = $chart.SeriesCollection().NewSeries()
    $line.Name = 'Равенство максимумов'
    $line.XValues = $sheet.Range('E2:E3')
    $line.Values = $sheet.Range('E2:E3')
    $line.ChartType = 75
    $line.Format.Line.ForeColor.RGB = 8355711
    $line.Format.Line.DashStyle = 4
    $line.Format.Line.Weight = 1
    $s = $chart.SeriesCollection().NewSeries()
    $s.Name = '14 записей'
    $s.XValues = $sheet.Range('B2:B15')
    $s.Values = $sheet.Range('C2:C15')
    $s.MarkerStyle = 8
    $s.MarkerSize = 5
    $s.MarkerBackgroundColor = 16777215
    $s.MarkerForegroundColor = 0
    $s.Format.Line.Visible = 0
    foreach ($j in 1,2) {
        $axis = $chart.Axes($j)
        $axis.ScaleType = -4133
        $axis.MinimumScale = 0.1
        $axis.MaximumScale = 10000
        $axis.CrossesAt = 0.1
        $axis.HasMajorGridlines = $false
        $axis.HasTitle = $true
        if ($j -eq 1) { $axis.AxisTitle.Text = 'Исходный шаг, м' }
        else { $axis.AxisTitle.Text = 'QR в FP64, м' }
        $axis.AxisTitle.Font.Name = 'Times New Roman'
        $axis.AxisTitle.Font.Size = 14
        $axis.AxisTitle.Font.Color = 0
        $axis.TickLabels.Font.Name = 'Times New Roman'
        $axis.TickLabels.Font.Size = 12
        $axis.TickLabels.Font.Color = 0
        $axis.TickLabels.NumberFormat = '0.###'
    }
    foreach ($annot in @(@(9,'X10'),@(11,'Free2'))) {
        $p = $s.Points([int]$annot[0])
        $p.HasDataLabel = $true
        $p.DataLabel.Text = $annot[1]
        $p.DataLabel.Position = -4152
        $p.DataLabel.Font.Name = 'Times New Roman'
        $p.DataLabel.Font.Size = 12
        $p.DataLabel.Font.Color = 0
    }
    $chart.ChartArea.Format.Line.Visible = 0
    $chart.Export((Join-Path $root 'paired.png'),'PNG') | Out-Null
    $chart = $chart.Location(1,'Диаграмма')
    $chart.Activate()
    $book.SaveAs((Join-Path $root 'paired.xlsx'),51)
    $book.Close($false)
} finally { $excel.Quit() }

