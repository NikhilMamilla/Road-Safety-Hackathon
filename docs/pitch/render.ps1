# Export every slide to PNG with PowerPoint and report text that overflows its box.
param([string]$Out = "$PSScriptRoot\previews")
$deck = Join-Path $PSScriptRoot 'deck.pptx'
New-Item -ItemType Directory -Force $Out | Out-Null
$app = New-Object -ComObject PowerPoint.Application
$wasOpen = $app.Presentations.Count
$p = $app.Presentations.Open($deck, $true, $false, $false)  # read-only, no window
try {
    foreach ($slide in $p.Slides) {
        $slide.Export((Join-Path $Out ('slide{0:d2}.png' -f $slide.SlideIndex)), 'PNG', 1600, 900)
        foreach ($sh in $slide.Shapes) {
            if ($sh.HasTextFrame -and $sh.TextFrame.HasText) {
                $r = $sh.TextFrame.TextRange
                if ($r.BoundHeight -gt $sh.Height + 2 -or $r.BoundWidth -gt $sh.Width + 2) {
                    'overflow: slide {0} "{1}" text {2:n0}x{3:n0} box {4:n0}x{5:n0}' -f $slide.SlideIndex, $r.Text, $r.BoundWidth, $r.BoundHeight, $sh.Width, $sh.Height
                }
            }
        }
    }
} finally {
    $p.Close()
    if ($wasOpen -eq 0) { $app.Quit() }
}
'done'
