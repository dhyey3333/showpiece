# Opens a .pptx in PowerPoint (hidden), reports each slide's transition and builds, exports PNGs and optionally
# an MP4. PowerPoint is quit, and its process stopped, only when this script started it.
param([string]$Pptx, [string]$OutDir, [switch]$Video, [int]$WaitSeconds = 0, [int]$Width = 1600)
$ErrorActionPreference = 'Stop'
$before = @(Get-Process POWERPNT -ErrorAction SilentlyContinue | ForEach-Object Id)
New-Item -ItemType Directory -Force $OutDir | Out-Null
$app = New-Object -ComObject PowerPoint.Application
$mine = @(Get-Process POWERPNT -ErrorAction SilentlyContinue | Where-Object { $before -notcontains $_.Id } | ForEach-Object Id)
try {
    # Open(FileName, ReadOnly, Untitled, WithWindow): read-only, no window
    $pres = $app.Presentations.Open((Resolve-Path $Pptx).Path, -1, 0, 0)
    $h = [int]($Width * $pres.PageSetup.SlideHeight / $pres.PageSetup.SlideWidth)
    if ($WaitSeconds -gt 0) {
        # Cloud fonts download only when a slide first needs them; until then PowerPoint draws a fallback (bold
        # becomes a faux bold of the regular face). Draw every slide once, small, then wait for the downloads.
        $warm = Join-Path $env:TEMP ("sp-warm-" + [guid]::NewGuid().ToString('N') + ".png")
        foreach ($s in $pres.Slides) { $s.Export($warm, 'PNG', 320, 180) }
        Remove-Item $warm -ErrorAction SilentlyContinue
        Start-Sleep -Seconds $WaitSeconds
    }
    foreach ($s in $pres.Slides) {
        $t = $s.SlideShowTransition
        "slide {0}: entryEffect={1} duration={2}s builds={3} shapes={4}" -f $s.SlideIndex, $t.EntryEffect, $t.Duration, $s.TimeLine.MainSequence.Count, $s.Shapes.Count
        # level: 8 by category, 10 by series (charts); dir: PowerPoint's MsoAnimDirection
        foreach ($e in $s.TimeLine.MainSequence) { "    build: shape='{0}' effectType={1} trigger={2} delay={3}s dur={4}s level={5} dir={6}" -f $e.Shape.Name, $e.EffectType, $e.Timing.TriggerType, $e.Timing.TriggerDelayTime, $e.Timing.Duration, $e.EffectInformation.BuildByLevelEffect, $e.EffectParameters.Direction }
        $s.Export((Join-Path $OutDir ("slide-{0:D2}.png" -f $s.SlideIndex)), 'PNG', $Width, $h)
    }
    if ($Video) {
        $mp4 = Join-Path $OutDir 'preview.mp4'
        # CreateVideo(FileName, UseTimingsAndNarrations, DefaultSlideDuration, VertResolution, FramesPerSecond, Quality)
        $pres.CreateVideo($mp4, $false, 2, 720, 30, 85)
        $deadline = (Get-Date).AddMinutes(4)
        while ($pres.CreateVideoStatus -eq 1 -or $pres.CreateVideoStatus -eq 2) {  # 1 queued, 2 in progress
            if ((Get-Date) -gt $deadline) { throw 'video export timed out' }
            Start-Sleep -Milliseconds 500
        }
        "video status={0} (3 = done) size={1} KB" -f $pres.CreateVideoStatus, [int]((Get-Item $mp4).Length / 1KB)
    }
    $pres.Close()
} finally {
    if ($mine.Count -gt 0) {
        $app.Quit()
        [System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) | Out-Null
        Start-Sleep -Seconds 3
        foreach ($id in $mine) { Stop-Process -Id $id -Force -ErrorAction SilentlyContinue }
    } else {
        [System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) | Out-Null
    }
}
