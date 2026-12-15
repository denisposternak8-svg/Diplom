$ErrorActionPreference='Stop'
$os=Get-CimInstance Win32_OperatingSystem
$cpu=Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors
$gpu=Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion
$disk=Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | Select-Object DeviceID,@{n='FreeGiB';e={[math]::Round($_.FreeSpace/1GB,1)}}
$nv='nvidia-smi unavailable'
$cuda='unknown'
if(Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue){
 $nv=(& nvidia-smi.exe --query-gpu=name,memory.total,memory.free,driver_version --format=csv | Out-String).Trim()
 $header=(& nvidia-smi.exe | Out-String)
 if($header -match 'CUDA Version:\s*([0-9.]+)'){$cuda=$Matches[1]}
}
$r=[ordered]@{
 Date=(Get-Date -Format s)
 Windows=$os.Caption
 CPU=@($cpu)
 RAM_GiB=[math]::Round($os.TotalVisibleMemorySize/1MB,1)
 RAM_free_GiB=[math]::Round($os.FreePhysicalMemory/1MB,1)
 GPU=@($gpu)
 Nvidia=$nv
 Driver_CUDA_max=$cuda
 Disks=@($disk)
}
$file=Join-Path $PSScriptRoot 'hardware.json'
$r | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $file -Encoding UTF8
Get-Content -LiteralPath $file
Write-Host 'Saved hardware.json'
