# Обновляет содержание и поля в курсовой и сохраняет PDF (Word COM)
$docx = (Resolve-Path ".\Курсовая работа. Симонов К. В.docx").Path
$pdf = [IO.Path]::ChangeExtension($docx, ".pdf")
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open($docx)
    $doc.Fields.Update() | Out-Null
    foreach ($toc in $doc.TablesOfContents) { $toc.Update() }
    $doc.Save()
    $doc.SaveAs([ref]$pdf, [ref]17)
    $doc.Close()
    "ok: $pdf"
} finally {
    $word.Quit()
    [Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
