$ErrorActionPreference='Stop'
$dir='C:\MboxDFU\winusb'
$inf=Join-Path $dir 'mbox_winusb.inf'
$cat=Join-Path $dir 'mbox_winusb.cat'
$subject='CN=Mbox DFU Driver Signing'
$cert=Get-ChildItem Cert:\LocalMachine\My | Where-Object Subject -eq $subject | Select-Object -First 1
if(-not $cert){
  $cert=New-SelfSignedCertificate -Subject $subject -Type CodeSigningCert -CertStoreLocation Cert:\LocalMachine\My -KeyExportPolicy NonExportable -NotAfter (Get-Date).AddYears(5)
}
foreach($store in 'Root','TrustedPublisher'){
  $existing=Get-ChildItem "Cert:\LocalMachine\$store" | Where-Object Thumbprint -eq $cert.Thumbprint
  if(-not $existing){
    $s=New-Object System.Security.Cryptography.X509Certificates.X509Store($store,'LocalMachine')
    $s.Open('ReadWrite'); $s.Add($cert); $s.Close()
  }
}
if(Test-Path $cat){Remove-Item $cat -Force}
New-FileCatalog -Path $inf -CatalogFilePath $cat -CatalogVersion 2.0 | Out-Null
$sig=Set-AuthenticodeSignature -FilePath $cat -Certificate $cert -HashAlgorithm SHA256
Write-Output "catalog signature: $($sig.Status)"
pnputil /add-driver $inf /install
Write-Output "pnputil exit: $LASTEXITCODE"
Start-Sleep 3
Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_0DBA|VID_FFFF' } | Format-List FriendlyName,InstanceId,Status,Class,Problem
