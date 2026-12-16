param([string]$Pptx = "AI-Risk-Radar.pptx", [string]$OutDir = "render", [string]$Slides = "", [int]$Width = 1600)
# QA only: renders the deck to per-slide PNGs with PowerPoint. If .fonts/ holds the Host Grotesk and
# JetBrains Mono TTF files, they are loaded for this session so the render matches Google Slides.
$ErrorActionPreference = "Stop"
$fonts = Join-Path $PSScriptRoot ".fonts"
if (Test-Path $fonts) {
  Add-Type -Namespace Win32 -Name Gdi -MemberDefinition '[DllImport("gdi32.dll", CharSet = CharSet.Unicode)] public static extern int AddFontResourceW(string path);'
  Get-ChildItem $fonts -Filter *.ttf | ForEach-Object { [void][Win32.Gdi]::AddFontResourceW($_.FullName) }
}
$src = (Resolve-Path (Join-Path $PSScriptRoot $Pptx)).Path
$out = Join-Path $PSScriptRoot $OutDir
New-Item -ItemType Directory -Force -Path $out | Out-Null
$pp = New-Object -ComObject PowerPoint.Application
try {
  $pres = $pp.Presentations.Open($src, $true, $false, $false)
  $h = [int]($Width * $pres.PageSetup.SlideHeight / $pres.PageSetup.SlideWidth)
  $n = $pres.Slides.Count
  $list = if ($Slides) { $Slides.Split(",") | ForEach-Object { [int]$_ } } else { 1..$n }
  foreach ($i in $list) { $pres.Slides.Item($i).Export((Join-Path $out ("slide-{0:d2}.png" -f $i)), "PNG", $Width, $h) }
  $pres.Close()
} finally { $pp.Quit() }
"rendered $($list.Count) of $n slide(s) to $out"
