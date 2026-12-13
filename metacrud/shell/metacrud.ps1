# Copyright 2026 John A. McCloud
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# PowerShell completion for metacrud and its short name, mcrud.
#
# To load it for one session:
#     metacrud completion powershell | Out-String | Invoke-Expression
# To load it every time, add that line to your profile (see: $PROFILE).

Register-ArgumentCompleter -Native -CommandName metacrud, metacrud.cmd, mcrud, mcrud.cmd -ScriptBlock {
    param($wordToComplete, $commandAst, $cursorPosition)
    $words = @($commandAst.CommandElements | Select-Object -Skip 1 |
        Where-Object { $_.Extent.StartOffset -lt $cursorPosition } |
        ForEach-Object { $_.Extent.Text.Trim('"', "'") })
    # An empty argument does not reach metacrud the same way in every
    # PowerShell, so a word not yet begun is asked for by --new-word.
    $new = @()
    if ($wordToComplete -eq '') { $new = @('--new-word') }
    $replies = @(metacrud complete @new -- @words 2>$null)
    foreach ($reply in $replies) {
        if ($reply) {
            [System.Management.Automation.CompletionResult]::new(
                $reply, $reply, 'ParameterValue', $reply)
        }
    }
}
