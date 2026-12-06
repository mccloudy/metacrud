# PowerShell completion for imprint.
#
# To load it for one session:
#     imprint completion powershell | Out-String | Invoke-Expression
# To load it every time, add that line to your profile (see: $PROFILE).

Register-ArgumentCompleter -Native -CommandName imprint, imprint.cmd -ScriptBlock {
    param($wordToComplete, $commandAst, $cursorPosition)
    $words = @($commandAst.CommandElements | Select-Object -Skip 1 |
        Where-Object { $_.Extent.StartOffset -lt $cursorPosition } |
        ForEach-Object { $_.Extent.Text.Trim('"', "'") })
    if ($wordToComplete -eq '') { $words += '""' }
    $replies = @(imprint complete -- @words 2>$null)
    foreach ($reply in $replies) {
        if ($reply) {
            [System.Management.Automation.CompletionResult]::new(
                $reply, $reply, 'ParameterValue', $reply)
        }
    }
}
