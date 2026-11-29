$ErrorActionPreference='Stop'
$folder = $PSScriptRoot
$excel = New-Object -ComObject Excel.Application
$excel.Visible = $false
$excel.DisplayAlerts = $false
$book = $null
try {
    $book = $excel.Workbooks.Open((Join-Path $folder 'spectrum-data.xlsx'))
    $sheet = $book.Worksheets.Item('Data')
    $sheet.Activate()
    $chart = $book.Charts.Add()
    $chart.Name = 'Спектр'
    $chart.ChartType = 65  # xlLineMarkers
    $chart.SetSourceData($sheet.Range('B1:C6'), 2)
    $sheet.Range('A1:C1').Font.Name = 'Times New Roman'
    $sheet.Range('A1').EntireColumn.ColumnWidth = 20
    $sheet.Range('B1:C1').EntireColumn.ColumnWidth = 28
    for ($i = 1; $i -le 2; $i++) {
        $series = $chart.SeriesCollection().Item($i)
        $series.XValues = $sheet.Range('A2:A6')
        $series.Name = $sheet.Cells.Item(1, $i+1).Text
        $series.Format.Line.ForeColor.RGB = 0
        $series.Format.Line.Weight = 1.5
        $series.MarkerForegroundColor = 0
        if ($i -eq 1) {
            $series.MarkerStyle = 8
            $series.MarkerSize = 7
            $series.MarkerBackgroundColor = 0
        } else {
            $series.Format.Line.DashStyle = 4
            $series.MarkerStyle = 1
            $series.MarkerSize = 10
            $series.MarkerBackgroundColor = 16777215
            $series.PlotOrder = 1  # under the smaller filled circles
        }
    }
    $chart.HasTitle = $false
    $chart.ChartArea.Font.Name = 'Times New Roman'
    $chart.ChartArea.Font.Size = 16
    $chart.ChartArea.Format.Fill.ForeColor.RGB = 16777215
    $chart.ChartArea.Format.Line.Visible = 0
    $chart.PlotArea.Format.Fill.ForeColor.RGB = 16777215
    $chart.HasLegend = $true
    $chart.Legend.Position = -4160
    $chart.Legend.Font.Size = 18
    $chart.Legend.Font.Color = 0
    $x = $chart.Axes(1); $y = $chart.Axes(2)
    $x.HasTitle = $true
    $x.AxisTitle.Text = 'Номер собственного значения, i'
    $x.AxisTitle.Font.Size = 18
    $x.TickLabelPosition = -4134
    $x.TickLabels.Font.Size = 17
    $y.HasTitle = $true
    $y.AxisTitle.Text = 'Собственное значение, λᵢ'
    $y.AxisTitle.Font.Size = 18
    $y.MinimumScale = -0.5
    $y.MaximumScale = 1.5
    $y.MajorUnit = 0.5
    $y.CrossesAt = -0.5
    $y.TickLabels.Font.Size = 17
    $y.TickLabels.NumberFormatLinked = $false
    $y.TickLabels.NumberFormat = '0.0'
    $y.HasMajorGridlines = $true
    $y.MajorGridlines.Format.Line.ForeColor.RGB = 12632256
    $y.MajorGridlines.Format.Line.Weight = 0.6
    foreach ($ax in @($x, $y)) {
        $ax.Format.Line.ForeColor.RGB = 0
        $ax.TickLabels.Font.Color = 0
        $ax.AxisTitle.Font.Color = 0
        $ax.AxisTitle.Font.Bold = $false
    }
    $chart.Activate()
    $book.SaveAs((Join-Path $folder 'spectrum.xlsx'), 51)
    Write-Output ('Active chart=' + $book.ActiveChart.Name + '; Series=' + $chart.SeriesCollection().Count + '; rows=' + $chart.SeriesCollection().Item(1).Points().Count)
} finally {
    if ($null -ne $book) { $book.Close($false) }
    $excel.Quit()
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($excel)
}
