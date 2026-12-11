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
