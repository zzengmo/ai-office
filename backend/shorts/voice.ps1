$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
$lines = [Console]::In.ReadToEnd() | ConvertFrom-Json
$speaker = New-Object -ComObject SAPI.SpVoice
$voices = $speaker.GetVoices("Language=412")
if ($voices.Count -eq 0) { throw "Korean voice is required" }
$speaker.Voice = $voices.Item(0)
for ($i=0; $i -lt $lines.Count; $i++) {
    $stream = New-Object -ComObject SAPI.SpFileStream
    $stream.Open([IO.Path]::Combine((Get-Location).Path,"$i.wav"),3,$false)
    try {
        $speaker.AudioOutputStream = $stream
        [void]$speaker.Speak($lines[$i],16)
    } finally {
        $stream.Close()
    }
}
