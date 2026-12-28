# Read text from page images with the OCR engine built into Windows (offline, English).
# -Dir: folder with 000.png, 001.png, ...
# Prints per image:  P<TAB>index   then per line:  L<TAB>x<TAB>y<TAB>text   (x, y: 0..1 of the page)
# Prints nothing when this computer has no OCR language.
param([Parameter(Mandatory = $true)][string]$Dir)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation.UniversalApiContract, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, $type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
    $null = $task.Wait()
    $task.Result
}
$lang = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | Where-Object { $_.LanguageTag -like 'en*' } | Select-Object -First 1
if (-not $lang) { exit 0 }
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
$inv = [Globalization.CultureInfo]::InvariantCulture

foreach ($file in (Get-ChildItem -LiteralPath $Dir -Filter *.png | Sort-Object Name)) {
    $stream = $null
    try {
        $sf = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($file.FullName)) ([Windows.Storage.StorageFile])
        $stream = Wait-Op ($sf.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        $dec = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bmp = Wait-Op ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $res = Wait-Op ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
        "P`t" + [int]$file.BaseName
        foreach ($line in $res.Lines) {
            $x = ($line.Words | ForEach-Object { $_.BoundingRect.X } | Measure-Object -Minimum).Minimum / $bmp.PixelWidth
            $y = ($line.Words | ForEach-Object { $_.BoundingRect.Y } | Measure-Object -Minimum).Minimum / $bmp.PixelHeight
            "L`t" + $x.ToString('0.####', $inv) + "`t" + $y.ToString('0.####', $inv) + "`t" + ($line.Text -replace '\s+', ' ')
        }
    }
    catch { }
    finally { if ($stream) { $stream.Dispose() } }
}
